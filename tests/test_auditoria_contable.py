"""Auditoría: robustez de precios, contabilidad, compras, tesorería, reportes, avisos y catálogo."""

from datetime import date, timedelta
from decimal import Decimal as D
from io import BytesIO

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounting import services as acc
from apps.accounting.forms import ManualEntryForm
from apps.accounting.models import Account, JournalEntry
from apps.catalog.models import Product, Variant
from apps.core import sources
from apps.core.models import DataSource
from apps.pricing import services
from apps.pricing.forms import MassUpdateForm, VariantPricingForm, parse_decimal
from apps.pricing.models import PriceList, PriceListItem, VariantPricing
from apps.purchasing import suppliers
from apps.purchasing.numbers import csv_cell, parse_ar
from apps.treasury import statements
from apps.treasury.models import StatementLine, TreasuryAccount

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def system_owns_prices():
    sources.set_source("price", DataSource.Source.SYSTEM)


@pytest.fixture
def minorista():
    return PriceList.objects.get(code="MINORISTA")


@pytest.fixture
def variant():
    return Variant.objects.create(product=Product.objects.create(name="Malla"), sku="MAL-1")


# ── 2. El precio promocional no se pierde ────────────────────────────────────


def test_cambiar_el_precio_conserva_la_promocion_vigente(minorista, variant):
    services.set_price(minorista, variant, D("1000"), promotional_price=D("800"))
    services.set_price(minorista, variant, D("1200"))
    assert services.current_price(minorista, variant).promotional_price == D("800.00")
    # pedir explícitamente None sí la quita (lo usa la sincronización con Tiendanube)
    services.set_price(minorista, variant, D("1200"), promotional_price=None)
    assert services.current_price(minorista, variant).promotional_price is None


def test_aumento_masivo_y_recalculo_por_costo_no_borran_la_promocion(minorista, variant):
    services.set_price(minorista, variant, D("1000"), promotional_price=D("700"))
    changes = services.mass_changes([variant], target="price", mode="percent", value=D("10"), price_list=minorista)
    services.apply_mass_changes(changes, target="price", price_list=minorista)
    assert services.current_price(minorista, variant).promotional_price == D("700.00")
    VariantPricing.objects.create(variant=variant, margin_pct=D("50"))
    services.set_cost(variant, D("100"))
    now = services.current_price(minorista, variant)
    assert now.price == D("181.50") and now.promotional_price == D("700.00")


# ── 3. Decimales argentinos ──────────────────────────────────────────────────


def test_mil_quinientos_es_1500_en_todos_los_formularios():
    assert parse_decimal("1.500") == D("1500")
    assert parse_decimal("1.234,56") == D("1234.56") and parse_decimal("12.5") == D("12.5")
    assert parse_ar("1.500") == D("1500")
    assert suppliers._decimal("1.500") == D("1500")
    form = VariantPricingForm({"cost": "1.500", "vat_rate": "21"})
    assert form.is_valid() and form.cleaned_data["cost"] == D("1500")


def test_asiento_manual_lee_1500_como_mil_quinientos(minorista):
    sales = Account.objects.get(code="4.1")
    cash = Account.objects.filter(is_active=True, allows_manual=True).exclude(pk=sales.pk).order_by("code")
    first = next(a for a in cash if a.is_postable and not a.is_result)
    second = next(a for a in cash if a.is_postable and not a.is_result and a.pk != first.pk)
    form = ManualEntryForm(
        {
            "date": "2026-01-10", "description": "x",
            "account_0": first.pk, "debit_0": "1.500",
            "account_1": second.pk, "credit_1": "1500",
        }
    )
    assert form.is_valid(), form.errors
    assert [(ln[1], ln[2]) for ln in form.cleaned_data["lines"]] == [(D("1500"), D("0")), (D("0"), D("1500"))]


# ── 4. Inyección de fórmulas en CSV y Excel ──────────────────────────────────


def test_csv_cell_neutraliza_formulas_pero_deja_pasar_numeros():
    assert csv_cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert csv_cell("@SUM(1)") == "'@SUM(1)"
    assert csv_cell("-1.234,50") == "-1.234,50"
    assert csv_cell("Hola") == "Hola"


def test_exportar_proveedores_neutraliza_formulas():
    from apps.purchasing.models import Supplier

    Supplier.objects.create(legal_name="=cmd|' /C calc'!A0", tax_id="20111111112", tax_id_type="CUIT")
    rows = list(suppliers.export_rows(Supplier.objects.all()))
    assert rows[1][0].startswith("'=")


def test_exportes_excel_de_catalogo_neutralizan_formulas():
    from openpyxl import load_workbook

    from apps.catalog import quality

    issue = quality.Issue("no_photo", "=SKU", "+Producto", "@detalle", "/u")
    wb = load_workbook(BytesIO(quality.export_xlsx([issue], "http://t")))
    cells = [c.value for c in next(wb.active.iter_rows(min_row=2))]
    assert cells[2] == "'=SKU" and cells[3] == "'+Producto" and cells[4] == "'@detalle"
    assert all(not (isinstance(c, str) and c.startswith("=")) for c in cells)


def test_exportar_movimientos_de_tesoreria_neutraliza_formulas(admin_client):
    from apps.treasury.models import Movement

    acct = TreasuryAccount.objects.create(name="Caja", kind="cash", opening_date=date(2026, 1, 1))
    Movement.objects.create(
        account=acct, date=date(2026, 1, 2), direction="in", amount=D("10"), description="=2+2", method="cash"
    )
    body = admin_client.get(reverse("treasury:movements"), {"exportar": "csv"}).content.decode("utf-8-sig")
    assert "'=2+2" in body


# ── 5. Topes y finitud ───────────────────────────────────────────────────────


def test_importe_gigante_o_no_finito_no_rompe_el_extracto():
    for raw in ("1e30", "NaN", "Infinity", "9999999999999999"):
        with pytest.raises(ValueError):
            statements.parse_amount(raw)
    assert statements.parse_amount("1.234,56") == D("1234.56")


def test_formulario_de_costos_y_aumento_masivo_acotan_valores():
    assert not VariantPricingForm({"cost": "1e30", "vat_rate": "21"}).is_valid()
    assert not VariantPricingForm({"cost": "NaN", "vat_rate": "21"}).is_valid()
    assert not VariantPricingForm({"cost": "99999999999999", "vat_rate": "21"}).is_valid()
    form = MassUpdateForm({"target": "cost", "mode": "amount", "value": "1e30", "sku": "A"})
    assert not form.is_valid() and "value" in form.errors


def test_compra_con_cantidad_o_costo_enorme_da_error_no_500(admin_client):
    sup = _supplier()
    r = admin_client.post(
        reverse("purchasing:purchase_create"),
        {
            "supplier": sup.pk, "doc_type": "FA", "number": "0001-00000001", "issued_on": "2026-01-02",
            "accounting_date": "2026-01-02", "currency": "ARS", "exchange_rate": "1", "mode": "lines",
            "variant_id": ["abc"], "description": ["algo"], "quantity": ["99999999999999"],
            "unit_cost": ["1e30"], "bonus": [""], "d1": [""], "d2": [""], "d3": [""], "vat": ["21"],
            "order_line_id": ["xyz"],
        },
    )
    assert r.status_code in (200, 400)


def _supplier():
    from apps.purchasing.models import Supplier

    return Supplier.objects.create(legal_name="Prov", tax_id="30711111119", tax_id_type="CUIT", vat_condition="RI")


# ── 6. Aumento masivo ────────────────────────────────────────────────────────


def _mass_data(minorista, **extra):
    return {"target": "price", "price_list": minorista.pk, "mode": "percent", "value": "10", "sku": "MAL", **extra}


def test_aumento_masivo_rechaza_porcentajes_absurdos(admin_client, minorista, variant):
    services.set_price(minorista, variant, D("1000"))
    for value in ("-100", "-150", "1001", "NaN", "1e30"):
        r = admin_client.post(reverse("pricing:mass_update"), _mass_data(minorista, value=value))
        assert r.status_code == 200 and r.context["form"].errors, value
    with pytest.raises(ValueError):
        services.mass_changes([variant], target="price", mode="percent", value=D("-100"), price_list=minorista)


def test_aumento_masivo_exige_la_huella_de_la_vista_previa_y_no_se_repite(admin_client, minorista, variant):
    services.set_price(minorista, variant, D("1000"))
    url = reverse("pricing:mass_update")
    sin_huella = admin_client.post(url, _mass_data(minorista, confirm="1"))
    assert sin_huella.status_code == 200 and services.current_price(minorista, variant).price == D("1000.00")
    preview = admin_client.post(url, _mass_data(minorista))
    digest = preview.context["change_hash"]
    done = admin_client.post(url, _mass_data(minorista, confirm="1", change_hash=digest))
    assert done.status_code == 302 and services.current_price(minorista, variant).price == D("1100.00")
    # doble envío del mismo formulario: no se aplica de nuevo
    again = admin_client.post(url, _mass_data(minorista, confirm="1", change_hash=digest))
    assert again.status_code == 200 and services.current_price(minorista, variant).price == D("1100.00")
    assert PriceListItem.objects.filter(variant=variant, price_list=minorista).count() == 2


def test_misma_huella_ya_aplicada_hace_menos_de_10_minutos_se_rechaza(admin_client, minorista, variant, admin_user):
    services.set_price(minorista, variant, D("1000"))
    url = reverse("pricing:mass_update")
    digest = admin_client.post(url, _mass_data(minorista)).context["change_hash"]
    from apps.audit import services as audit

    audit.record(admin_user, "pricing.mass_update", None, after={"hash": digest})
    r = admin_client.post(url, _mass_data(minorista, confirm="1", change_hash=digest))
    assert r.status_code == 200 and "10 minutos" in r.content.decode()
    assert services.current_price(minorista, variant).price == D("1000.00")


def test_aumento_de_costo_avisa_que_tambien_cambia_precios(admin_client, minorista, variant):
    services.set_cost(variant, D("100"))
    VariantPricing.objects.create(variant=variant, margin_pct=D("50"))
    r = admin_client.post(
        reverse("pricing:mass_update"), {"target": "cost", "mode": "percent", "value": "10", "sku": "MAL"}
    )
    assert r.context["reprice_count"] == 1 and "rentabilidad cargada" in r.content.decode()


# ── 8. Parámetros inválidos nunca dan 500 ────────────────────────────────────


@pytest.mark.parametrize(
    "name,params",
    [
        ("catalog:list", {"rubro": "abc"}),
        ("catalog:list", {"rubro": "9" * 40}),
        ("pricing:costs", {"rubro": "abc"}),
        ("audit:list", {"user": "abc"}),
        ("audit:list", {"user": "9" * 40}),
        ("treasury:movements", {"cuenta": "²", "concepto": "x"}),
        ("treasury:reconcile", {"cuenta": "abc"}),
        ("purchasing:purchases", {"proveedor": "²", "periodo": "9" * 30}),
        ("alerts:report", {"mes": "9999-12"}),
        ("reports:summary", {"desde": "0001-01-01", "hasta": "9999-12-31", "periodo": "rango"}),
    ],
)
def test_parametros_invalidos_no_dan_500(admin_client, name, params):
    assert admin_client.get(reverse(name), params).status_code < 500


def test_marcar_leidos_con_tipo_invalido_no_da_500(admin_client):
    assert admin_client.post(reverse("alerts:mark_all_read"), {"tipo": "abc"}).status_code < 500


def test_conciliar_con_ids_invalidos_no_da_500(admin_client):
    acct = TreasuryAccount.objects.create(name="Banco", kind="bank", opening_date=date(2026, 1, 1))
    url = reverse("treasury:reconcile")
    for data in (
        {"cuenta": acct.pk, "action": "match", "line": "abc", "movement": "x"},
        {"cuenta": acct.pk, "action": "create", "line": "²", "concept": "zz"},
    ):
        assert admin_client.post(url, data).status_code in (302, 404)


def test_ficha_de_variante_sin_lista_mayorista_no_rompe(admin_client, variant):
    PriceList.objects.filter(code="MAYORISTA").update(code="OTRA")
    assert admin_client.get(reverse("catalog:detail", args=[variant.pk])).status_code == 200


def test_vincular_no_redirige_a_sitios_externos(admin_client):
    from apps.catalog.models import Listing, ListingVariation
    from apps.integrations.models import Channel

    channel = Channel.objects.filter(code="mercadolibre").first() or Channel.objects.create(
        code="mercadolibre", name="Mercado Libre"
    )
    listing = Listing.objects.create(channel=channel, external_id="MLA1", title="x")
    row = ListingVariation.objects.create(listing=listing, external_id="v1")
    r = admin_client.post(reverse("catalog:link", args=[row.pk]), {"action": "unlink", "next": "https://evil.example/x"})
    assert r.status_code == 302 and "evil.example" not in r["Location"]


# ── 9. Importadores con CSV roto ─────────────────────────────────────────────


def test_csv_con_campo_gigante_da_error_de_importacion():
    big = "Fecha,Concepto,Importe\n01/01/2026,\"" + "x" * 200_000 + "\",10\n"
    with pytest.raises(statements.StatementError):
        statements.parse_statement(big)
    with pytest.raises(suppliers.SupplierImportError):
        suppliers.parse("Razón social;Documento\n\"" + "x" * 200_000 + "\";20111111112\n")


def test_extracto_de_mas_de_1mb_se_rechaza_sin_leerlo_entero():
    with pytest.raises(statements.StatementError):
        statements.parse_statement("a" * 1_100_000)


def test_importar_dos_veces_el_extracto_no_duplica(admin_user):
    acct = TreasuryAccount.objects.create(name="Banco", kind="bank", opening_date=date(2026, 1, 1))
    text = "Fecha,Concepto,Importe\n01/01/2026,Comision,-100\n"
    statements.import_statement(acct, text, file_name="a.csv", user=admin_user)
    second = statements.import_statement(acct, text, file_name="a.csv", user=admin_user)
    assert second.imported_rows == 0 and StatementLine.objects.filter(account=acct).count() == 1


# ── 10. Asientos manuales ────────────────────────────────────────────────────


def _two_accounts():
    posts = [a for a in Account.objects.filter(is_active=True, allows_manual=True).order_by("code") if a.is_postable]
    return posts[0], posts[1]


@pytest.mark.parametrize("debit,credit", [(D("-5"), D("0")), (D("NaN"), D("0")), (D("Infinity"), D("0")), (D("1e30"), D("0"))])
def test_asiento_manual_rechaza_negativos_y_no_finitos(admin_user, debit, credit):
    a, b = _two_accounts()
    with pytest.raises(acc.AccountingError):
        acc.create_manual_entry(
            on_date=timezone.localdate(), description="x",
            lines=[(a, debit, credit, None), (b, D("0"), D("5"), None)], user=admin_user,
        )
    assert not JournalEntry.objects.filter(description="x").exists()


# ── 11. Asientos pendientes ──────────────────────────────────────────────────


def test_reprocesar_sin_tildar_nada_no_reprocesa_todos(admin_client, monkeypatch):
    called = []
    monkeypatch.setattr(acc, "reprocess", lambda keys=None, user=None: called.append(keys) or acc.ReprocessReport())
    url = reverse("accounting:pending")
    admin_client.post(url)
    assert called == []
    admin_client.post(url, {"keys": ["a", "b"]})
    admin_client.post(url, {"all": "1"})
    assert called == [["a", "b"], None]


# ── 15. Reportes: rango de fechas ────────────────────────────────────────────


def test_filtros_de_reportes_acotan_fechas_extremas():
    from apps.reports import filters

    today = date(2026, 12, 15)
    f = filters.from_request({"periodo": "rango", "desde": "0001-01-01", "hasta": "9999-12-31"}, today=today)
    assert f.start >= date(2016, 12, 15) and f.end <= today + timedelta(days=366)
    assert f.warnings
    f.previous(), f.previous_year(), f.start_dt, f.end_dt  # no desbordan
    g = filters.from_request({"periodo": "rango", "desde": "0001-01-01"}, today=today)
    assert g.start >= date(2016, 12, 15)
