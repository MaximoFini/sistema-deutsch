"""RC-09 (DDEV-107): proveedores, comprobantes de compra, compras con productos (stock y costo) y órdenes de compra.

Los números salen de docs/contabilium/04-compras-pagos.md (§5.3 y §5.4, tickets T1, T2 y T4). El IVA con descuento
global PROPORCIONAL (decisión del usuario) difiere de Contabilium, que lo reparte en partes iguales.
"""

import re
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.accounting.models import JournalEntry, PendingAccountingEvent
from apps.accounts.roles import ADMIN, DEPOSITO, VENDEDOR, VENTAS
from apps.audit.models import AuditLog
from apps.catalog.models import Product, Variant
from apps.core import sources
from apps.core.company import get_company
from apps.core.models import DataSource
from apps.customers.models import Customer
from apps.inventory import services as inventory
from apps.inventory.models import StockLevel, StockMovement
from apps.pricing import services as pricing
from apps.pricing.models import VariantCost
from apps.purchasing import calc, orders, services, suppliers
from apps.purchasing.constants import allowed_types
from apps.purchasing.models import (
    Purchase,
    PurchaseCategory,
    PurchaseOrder,
    Supplier,
)
from apps.purchasing.services import LineInput, PurchaseError

pytestmark = pytest.mark.django_db


def make_cuit(prefix="30", body="12345678"):
    base = prefix + body
    weights = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    total = sum(int(d) * w for d, w in zip(base, weights, strict=True))
    check = 11 - total % 11
    check = {11: 0, 10: 9}.get(check, check)
    return base + str(check)


_counter = iter(range(10_000_000, 99_999_999))


def new_supplier(name="Textil Sur SA", vat="RI", **kw):
    kw.setdefault("tax_id", make_cuit("30", str(next(_counter))))
    return Supplier.objects.create(legal_name=name, vat_condition=vat, **kw)


@pytest.fixture
def supplier():
    return new_supplier()


@pytest.fixture
def mono():
    return new_supplier("Juan Pérez", vat="MONOTRIBUTO", tax_id_type="CUIT")


@pytest.fixture
def wh():
    return inventory.default_warehouse()


@pytest.fixture
def owned():
    sources.set_source("stock", DataSource.Source.SYSTEM)


@pytest.fixture
def variant():
    return Variant.objects.create(product=Product.objects.create(name="Buzo"), sku="BUZ-1")


def fields(supplier=None, **kw):
    today = timezone.localdate()
    base = {
        "doc_type": "FCA", "number": "0001-00000001", "issued_on": today, "accounting_date": today,
        "due_1": None, "due_2": None, "currency": "ARS", "exchange_rate": D(1), "rubro": "", "category": None,
        "notes": "", "warehouse": None, "discount_mode": "accumulate", "taxed_21": D(0), "taxed_10_5": D(0),
        "untaxed": D(0), "vat_amount": None,
    }  # fmt: skip
    base.update(kw)
    return base


def buy(supplier, user=None, *, lines=(), iibb=(), **kw):
    purchase, notices = services.create_purchase(
        supplier=supplier, fields=fields(**kw), lines=list(lines), iibb=list(iibb), user=user
    )
    return purchase


def line(variant, qty=10, cost=1000, **kw):
    return LineInput(variant=variant, description=variant.product.name, quantity=qty, unit_cost=cost, **kw)


def level(variant, wh):
    return StockLevel.objects.get(variant=variant, warehouse=wh)


# ── Cálculos (T1 y T2) ───────────────────────────────────────────────────────


def test_iva_con_descuento_global_proporcional_da_24500():
    taxed = {D("21"): D(100000), D("10.5"): D(50000)}
    assert calc.proposed_vat(taxed, 10000) == D("24500.00")  # Contabilium daría 24.675 (partes iguales)


def test_iva_tolerancia_de_un_peso_y_no_mas():
    assert calc.vat_is_acceptable("24501.00", "24500.00")
    assert calc.vat_is_acceptable("24499", "24500")
    assert not calc.vat_is_acceptable("24501.01", "24500")
    assert not calc.vat_is_acceptable("24498.99", "24500")
    assert calc.vat_is_acceptable(0, 0) and not calc.vat_is_acceptable(1, 0)


def test_totales_del_ejemplo_dan_172000():
    t = calc.totals(
        taxed={D("21"): D(100000), D("10.5"): D(50000)}, global_discount=10000, vat=D("24500"), iibb=3000,
        vat_perception=4500,
    )  # fmt: skip
    assert t == {"amounts": D("140000.00"), "taxes": D("32000.00"), "total": D("172000.00")}


def test_descuentos_acumulable_y_cascada():
    assert calc.discount_equivalent(10, 5, 2, "accumulate") == D("17")
    assert calc.discount_equivalent(10, 5, 2, "cascade") == D("16.21")


def test_subtotal_de_linea_con_bonificacion_y_descuentos():
    # 10 × 1000 × (1 − 10 %) × (1 − 16,21 %)
    assert calc.line_net(10, 1000, 10, 10, 5, 2, "cascade") == D("7541.10")


def test_guardar_el_ejemplo_completo(supplier, admin_user):
    p = buy(
        supplier, admin_user, taxed_21=D(100000), taxed_10_5=D(50000), global_discount=D(10000),
        vat_perception=D(4500), vat_amount=None,
        iibb=[("Buenos Aires", D(3000))],
    )  # fmt: skip
    assert (p.vat_amount, p.amounts_total, p.total) == (D("24500.00"), D("140000.00"), D("172000.00"))
    assert p.iibb_total == D("3000.00")


def test_iva_corregido_hasta_un_peso_se_acepta_y_mas_no(supplier):
    ok = buy(
        supplier, taxed_21=D(100000), taxed_10_5=D(50000), global_discount=D(10000), vat_amount=D("24501")
    )
    assert ok.vat_amount == D("24501.00")
    with pytest.raises(PurchaseError, match=r"IVA solo puede apartarse \$1"):
        buy(
            supplier, number="0001-00000002", taxed_21=D(100000), taxed_10_5=D(50000), global_discount=D(10000),
            vat_amount=D("24502"),
        )  # fmt: skip


# ── Validaciones de la compra (T1) ───────────────────────────────────────────


def test_no_se_repite_tipo_y_numero_para_el_mismo_proveedor(supplier):
    buy(supplier, taxed_21=D(100))
    with pytest.raises(PurchaseError, match="no se repite"):
        buy(supplier, taxed_21=D(100))
    other = new_supplier("Otro SRL")
    buy(other, taxed_21=D(100))  # otro proveedor: puede tener el mismo número
    buy(supplier, doc_type="NCA", taxed_21=D(100))  # otro tipo: también


@pytest.mark.parametrize(
    ("kw", "message"),
    [
        ({"exchange_rate": D(0)}, "tipo de cambio"),
        ({"taxed_21": D(0)}, "mayor a 0"),
        ({"number": ""}, "número"),
        ({"number": "X" * 14, "taxed_21": D(10)}, "13 caracteres"),
        ({"issued_on": None, "taxed_21": D(10)}, "fecha de emisión"),
        ({"accounting_date": None, "taxed_21": D(10)}, "fecha contable"),
        ({"taxed_21": D(10), "due_1": timezone.localdate() - timedelta(days=3)}, "vencimiento"),
        ({"taxed_21": D(100), "global_discount": D(500)}, "descuento global"),
    ],
)
def test_validaciones_de_la_compra(supplier, kw, message):
    with pytest.raises(PurchaseError, match=message):
        buy(supplier, **kw)


def test_sin_proveedor_no_se_guarda():
    with pytest.raises(PurchaseError, match="proveedor"):
        services.create_purchase(supplier=None, fields=fields(taxed_21=D(1)))


def test_iibb_sin_repetir_jurisdiccion_e_importe_mayor_a_cero(supplier):
    with pytest.raises(PurchaseError, match="repetida"):
        buy(supplier, taxed_21=D(100), iibb=[("Córdoba", D(5)), ("Córdoba", D(6))])
    with pytest.raises(PurchaseError, match="mayor a 0"):
        buy(supplier, taxed_21=D(100), iibb=[("Córdoba", D(0))])


def test_moneda_extranjera_guarda_el_tipo_de_cambio(supplier):
    p = buy(supplier, currency="USD", exchange_rate=D("1050"), taxed_21=D(1000))
    assert p.total_ars == D("1270500.00")  # (1000 + 210 de IVA) × 1050


def test_pesos_exige_tipo_de_cambio_uno(supplier):
    with pytest.raises(PurchaseError, match="En pesos"):
        buy(supplier, exchange_rate=D(2), taxed_21=D(100))


# ── Tipos de comprobante según condición de IVA (T1) ─────────────────────────


def test_proveedor_monotributista_solo_ofrece_comprobantes_c(mono):
    assert {c for c, _ in services.offered_types(mono)} == {"FCC", "NCC", "NDC"}
    assert allowed_types("RI", "MONOTRIBUTO") == ["FCC", "NCC", "NDC"]


def test_proveedor_ri_ofrece_a_b_e_y_otro_a_una_empresa_ri(supplier):
    codes = {c for c, _ in services.offered_types(supplier)}
    assert {"FCA", "NCA", "NDA", "FCB", "FCE", "OTR"} <= codes and "FCC" not in codes


def test_empresa_monotributista_no_ofrece_e(supplier):
    company = get_company()
    company.vat_condition = "MT"
    company.save()
    codes = {c for c, _ in services.offered_types(supplier)}
    assert "FCE" not in codes and "FCA" in codes


def test_proveedor_monotributista_rechaza_factura_a_y_no_discrimina_iva(mono):
    with pytest.raises(PurchaseError, match="no corresponde"):
        buy(mono, doc_type="FCA", taxed_21=D(100))
    p = buy(mono, doc_type="FCC", undiscriminated=D(1000), taxed_21=D(500))
    assert p.vat_amount == 0 and p.taxed_21 == 0 and p.total == D("1000.00")


def test_factura_b_no_discrimina_iva_aunque_el_proveedor_sea_ri(supplier):
    p = buy(supplier, doc_type="FCB", undiscriminated=D(1210), taxed_21=D(999))
    assert (p.taxed_21, p.vat_amount, p.total) == (0, 0, D("1210.00"))


def test_empresa_que_no_es_ri_no_discrimina_iva(supplier):
    company = get_company()
    company.vat_condition = "MT"
    company.save()
    p = buy(supplier, doc_type="FCA", undiscriminated=D(500))
    assert p.vat_amount == 0 and p.total == D("500.00")


# ── Cuenta corriente: solo el saldo ──────────────────────────────────────────


def test_notas_de_credito_restan_en_el_saldo(supplier):
    supplier.opening_balance = D(1000)
    supplier.save()
    buy(supplier, taxed_21=D(10000))  # 12.100
    buy(supplier, number="0001-00000002", doc_type="NDA", taxed_21=D(1000))  # +1.210
    nc = buy(supplier, number="0001-00000003", doc_type="NCA", taxed_21=D(2000))  # −2.420
    bal = services.supplier_balance(supplier)
    assert bal == {"opening": D(1000), "debe": D("2420.00"), "haber": D("13310.00"), "balance": D("11890.00")}
    rows = services.supplier_statement(supplier)
    assert rows[0]["purchase"] == nc and rows[0]["balance"] == D("11890.00")


def test_saldo_en_dolares_usa_el_tipo_de_cambio_de_cada_compra(supplier):
    buy(supplier, currency="USD", exchange_rate=D("1000"), doc_type="FCE", undiscriminated=D(100))
    assert services.supplier_balance(supplier)["balance"] == D("100000.00")


def test_compra_anulada_sale_del_saldo(supplier, admin_user):
    p = buy(supplier, taxed_21=D(1000))
    services.void_purchase(p, reason="Error de carga", user=admin_user)
    assert services.supplier_balance(supplier)["balance"] == 0


# ── Stock y costo (T2) ───────────────────────────────────────────────────────


def test_compra_de_diez_suma_stock_y_deja_movimiento_con_saldo(owned, supplier, wh, variant, admin_user):
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    mv = StockMovement.objects.get(kind="purchase")
    assert mv.quantity == 10 and mv.on_hand_after == 10 and mv.warehouse == wh
    assert mv.reference == p.lines.get() and mv.created_by == admin_user
    assert level(variant, wh).on_hand == 10


def test_con_contabilium_dueno_del_stock_guarda_sin_mover_y_avisa(supplier, wh, variant):
    assert not sources.is_owned_by_system("stock")
    purchase, notices = services.create_purchase(
        supplier=supplier, fields=fields(warehouse=wh), lines=[line(variant, 10, 1000)]
    )
    assert Purchase.objects.count() == 1 and not StockMovement.objects.filter(kind="purchase").exists()
    assert any("Contabilium" in n for n in notices)
    assert pricing.current_cost(variant).cost == D("1000.00")  # el costo sí se actualiza


def test_pantalla_avisa_que_contabilium_maneja_el_stock(admin_client):
    html = admin_client.get(reverse("purchasing:purchase_create")).content.decode()
    assert "El stock lo maneja Contabilium" in html


def test_anular_crea_el_movimiento_inverso_y_no_borra_el_original(owned, supplier, wh, variant, admin_user):
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    services.void_purchase(p, reason="Se cargó dos veces", user=admin_user)
    moves = list(StockMovement.objects.filter(kind="purchase").order_by("id"))
    assert [m.quantity for m in moves] == [10, -10] and moves[1].on_hand_after == 0
    assert level(variant, wh).on_hand == 0
    p.refresh_from_db()
    assert p.is_voided and p.void_reason == "Se cargó dos veces"
    with pytest.raises(PurchaseError, match="ya está anulada"):
        services.void_purchase(p, reason="otra vez", user=admin_user)
    assert StockMovement.objects.filter(kind="purchase").count() == 2


def test_anular_pide_motivo(supplier, admin_user):
    p = buy(supplier, taxed_21=D(100))
    with pytest.raises(PurchaseError, match="motivo"):
        services.void_purchase(p, reason=" ", user=admin_user)


def test_nota_de_credito_con_lineas_resta_stock(owned, supplier, wh, variant):
    inventory.apply_sync_level(variant, wh, 15)
    buy(supplier, doc_type="NCA", warehouse=wh, lines=[line(variant, 4, 1000)])
    mv = StockMovement.objects.get(kind="purchase")
    assert mv.quantity == -4 and mv.on_hand_after == 11 and level(variant, wh).on_hand == 11
    assert pricing.current_cost(variant) is None  # una NC no cambia el costo


def test_costo_en_dolares_se_convierte_con_el_tc_de_la_compra(supplier, wh, variant):
    buy(supplier, doc_type="FCE", currency="USD", exchange_rate=D("1000"), warehouse=wh,
        lines=[line(variant, 1, 12, vat_rate=0)])  # fmt: skip
    assert pricing.current_cost(variant).cost == D("12000.00")  # USD 12 × TC 1.000


def test_costo_efectivo_incluye_bonificacion_y_descuentos(supplier, wh, variant):
    buy(supplier, warehouse=wh, lines=[line(variant, 10, 1000, bonus_pct=10, discount_1=10)])
    assert pricing.current_cost(variant).cost == D("810.00")  # 1000 × 0,9 × 0,9


def test_costo_promedio_ponderado_con_compras_reales(owned, supplier, wh, variant, admin_user):
    """Diez unidades a 800 en stock y se compran 10 a 1.000: costo 900 y stock 20 (aceptación de Plane)."""
    inventory.apply_sync_level(variant, wh, 10)
    pricing.set_cost(variant, D(800), user=admin_user)
    buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    assert pricing.current_cost(variant).cost == D("900.00")
    assert level(variant, wh).on_hand == 20
    row = VariantCost.objects.filter(variant=variant).order_by("-id").first()
    assert row.source == "purchase" and "FC A 0001-00000001" in row.note and "Textil Sur" in row.note
    # el costo anterior sigue en el historial (no se pisa)
    assert list(
        VariantCost.objects.filter(variant=variant).order_by("id").values_list("cost", flat=True)
    ) == [
        D("800.00"),
        D("900.00"),
    ]
    buy(supplier, admin_user, number="0001-00000002", warehouse=wh, lines=[line(variant, 20, 1200)])
    assert pricing.current_cost(variant).cost == D("1050.00")  # (20 × 900 + 20 × 1.200) / 40


def test_servicio_no_mueve_stock(owned, supplier, wh):
    svc = Variant.objects.create(product=Product.objects.create(name="Flete", kind="service"), sku="SRV-1")
    buy(supplier, warehouse=wh, lines=[line(svc, 1, 500)])
    assert not StockMovement.objects.filter(kind="purchase").exists()


def test_receive_purchase_respeta_el_dueno_del_stock(variant, wh):
    assert inventory.receive_purchase(variant, wh, 5) is None  # Contabilium es el dueño: no escribe
    sources.set_source("stock", DataSource.Source.SYSTEM)
    assert inventory.receive_purchase(variant, wh, 5).on_hand_after == 5


def test_compra_con_productos_exige_deposito_y_iva_cero_si_no_discrimina(supplier, wh, variant):
    with pytest.raises(PurchaseError, match="depósito"):
        buy(supplier, lines=[line(variant)])
    with pytest.raises(PurchaseError, match="no discrimina IVA"):
        buy(supplier, doc_type="FCB", warehouse=wh, lines=[line(variant)])


def test_validaciones_de_lineas(supplier, wh, variant):
    for bad, msg in (
        (line(variant, 0), "cantidad"),
        (line(variant, 1, -5), "costo"),
        (line(variant, 1, 10, bonus_pct=120), "bonificación"),
        (line(variant, 1, 10, vat_rate=12), "IVA"),
        (LineInput(description="", quantity=1, unit_cost=5), "descripción"),
    ):
        with pytest.raises(PurchaseError, match=msg):
            buy(supplier, warehouse=wh, lines=[bad])


def test_totales_de_compra_con_lineas_suman_el_iva_por_item(supplier, wh, variant):
    p = buy(
        supplier,
        warehouse=wh,
        lines=[line(variant, 10, 1000, vat_rate=21), line(variant, 2, 500, vat_rate=10.5)],
    )
    assert p.taxed_21 == D("10000.00") and p.taxed_10_5 == D("1000.00")
    assert p.vat_amount == D("2205.00") and p.total == D("13205.00")


def test_compra_con_efectos_no_se_edita_ni_se_borra(supplier, wh, variant, admin_user):
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 1, 100)])
    assert p.effects_applied
    with pytest.raises(PurchaseError, match="no se edita"):
        services.update_purchase(p, supplier=supplier, fields=fields(taxed_21=D(5)), user=admin_user)
    with pytest.raises(PurchaseError, match="no se borra"):
        services.delete_purchase(p, user=admin_user)
    services.update_limited(p, fields={"notes": "Llegó roto el embalaje"}, user=admin_user)
    p.refresh_from_db()
    assert p.notes == "Llegó roto el embalaje"


def test_compra_simple_se_edita_y_se_borra(supplier, admin_user):
    p = buy(supplier, admin_user, taxed_21=D(100))
    assert not p.effects_applied
    p, _ = services.update_purchase(
        p, supplier=supplier, fields=fields(taxed_21=D(200), number="0001-00000009"), user=admin_user
    )
    assert p.total == D("242.00") and p.number == "0001-00000009"
    services.delete_purchase(p, user=admin_user)
    assert not Purchase.objects.exists()
    assert AuditLog.objects.filter(action="purchasing.purchase_deleted").exists()


# ── Contabilidad (RC-02) ─────────────────────────────────────────────────────


def test_con_contabilidad_apagada_no_escribe_nada_y_no_falla(supplier, settings):
    settings.ACCOUNTING_ENABLED = False
    p = buy(supplier, taxed_21=D(1000))
    assert not JournalEntry.objects.exists() and not PendingAccountingEvent.objects.exists()
    assert not p.effects_applied


def test_con_contabilidad_encendida_publica_el_asiento_de_compra(supplier, settings):
    settings.ACCOUNTING_ENABLED = True
    p = buy(supplier, taxed_21=D(100000), taxed_10_5=D(50000), global_discount=D(10000), vat_perception=D(4500),
            iibb=[("Buenos Aires", D(3000))])  # fmt: skip
    entry = JournalEntry.objects.get(source_key=f"purchase:{p.pk}")
    assert entry.origin == "purchase_invoice" and entry.date == p.accounting_date
    debit = sum(ln.debit for ln in entry.lines.all())
    credit = sum(ln.credit for ln in entry.lines.all())
    assert debit == credit == D("172000.00")
    by_code: dict = {}
    for ln in entry.lines.select_related("account"):
        d, c = by_code.get(ln.account.code, (D(0), D(0)))
        by_code[ln.account.code] = (d + ln.debit, c + ln.credit)
    assert by_code["2.1.01.01"] == (0, D("172000.00"))  # proveedores
    assert by_code["1.1.04.01"] == (D("140000.00"), 0)  # compra
    assert by_code["1.1.03.01"][0] == D("24500.00")  # IVA crédito fiscal (21 % + 10,5 %)
    p.refresh_from_db()
    assert p.effects_applied  # con asiento ya no se edita


def test_un_error_contable_deja_la_compra_guardada_y_pendiente(supplier, settings):
    from apps.accounting.models import AccountRole

    settings.ACCOUNTING_ENABLED = True
    AccountRole.objects.filter(role="proveedores").update(account=None)
    p = buy(supplier, taxed_21=D(100))
    assert Purchase.objects.filter(pk=p.pk).exists() and not JournalEntry.objects.exists()
    pending = PendingAccountingEvent.objects.get(source_key=f"purchase:{p.pk}")
    assert "proveedores" in pending.error


def test_una_excepcion_inesperada_del_motor_no_impide_guardar(supplier, settings, monkeypatch):
    from apps.accounting import services as accounting

    settings.ACCOUNTING_ENABLED = True

    def boom(*a, **k):
        raise RuntimeError("falla rara")

    monkeypatch.setattr(accounting, "post_event", boom)
    assert buy(supplier, taxed_21=D(100)).pk


def test_anular_una_compra_con_asiento_lo_contraasienta(supplier, settings, admin_user):
    settings.ACCOUNTING_ENABLED = True
    p = buy(supplier, taxed_21=D(1000))
    services.void_purchase(p, reason="Duplicada", user=admin_user)
    assert JournalEntry.objects.filter(source_key=p.source_key, status="reversed").count() == 1
    assert JournalEntry.objects.count() == 2


def test_nota_de_credito_de_compra_no_publica_asiento_todavia(supplier, settings):
    settings.ACCOUNTING_ENABLED = (
        True  # el motor no tiene regla de NC de compra: queda documentado como pendiente
    )
    buy(supplier, doc_type="NCA", taxed_21=D(100))
    assert not JournalEntry.objects.exists() and not PendingAccountingEvent.objects.exists()


# ── Proveedores (T1) ─────────────────────────────────────────────────────────


def post_supplier(client, **kw):
    data = {
        "legal_name": "Hilados del Norte SRL", "tax_id_type": "CUIT", "tax_id": make_cuit("30", "55555555"),
        "vat_condition": "RI", "province": "Tucumán", "due_days": "30", "email": "ventas@hilados.test",
        "opening_balance": "1.500,50", "tags_text": "telas, nacional", "is_active": "on",
    }  # fmt: skip
    data.update(kw)
    return client.post(reverse("purchasing:supplier_create"), data)


def test_alta_de_proveedor_con_todos_los_datos(admin_client):
    r = post_supplier(admin_client)
    s = Supplier.objects.get()
    assert r.status_code == 302 and r["Location"] == reverse("purchasing:supplier_detail", args=[s.pk])
    assert (s.due_days, s.opening_balance, s.tags, s.province) == (
        30,
        D("1500.50"),
        ["telas", "nacional"],
        "Tucumán",
    )
    assert AuditLog.objects.filter(action="purchasing.supplier_created").exists()


def test_proveedor_no_se_mezcla_con_clientes(admin_client):
    post_supplier(admin_client)
    assert Supplier.objects.count() == 1 and Customer.objects.count() == 0


def test_cuit_invalido_y_duplicado_se_rechazan(admin_client):
    assert post_supplier(admin_client, tax_id="30-12345678-0").status_code == 400
    post_supplier(admin_client)
    r = post_supplier(admin_client, legal_name="Copia")
    assert r.status_code == 400 and Supplier.objects.count() == 1


def test_responsable_inscripto_con_dni_se_rechaza(admin_client):
    r = post_supplier(admin_client, tax_id_type="DNI", tax_id="30111222")
    assert r.status_code == 400 and not Supplier.objects.exists()


def test_boton_de_arca_avisa_que_falta_el_certificado(admin_client):
    r = admin_client.post(
        reverse("purchasing:supplier_create"),
        {"consultar_arca": "1", "tax_id": make_cuit(), "legal_name": "X"},
    )
    html = r.content.decode()
    assert r.status_code == 200 and "falta el certificado" in html and not Supplier.objects.exists()


def test_filtro_por_nombre_codigo_o_cuit(admin_client):
    a = new_supplier("Alfa SA", internal_code="AL-1")
    new_supplier("Beta SRL")
    url = reverse("purchasing:suppliers")
    assert [s.pk for s in admin_client.get(url, {"q": "alfa"}).context["items"]] == [a.pk]
    assert [s.pk for s in admin_client.get(url, {"q": "AL-1"}).context["items"]] == [a.pk]
    assert [s.pk for s in admin_client.get(url, {"q": a.tax_id}).context["items"]] == [a.pk]
    assert len(admin_client.get(url).context["items"]) == 2
    assert b"No hay proveedores con esos filtros" in admin_client.get(url, {"q": "zzzz"}).content


def test_exporte_csv_de_proveedores(admin_client):
    new_supplier("Alfa SA", province="Córdoba", tags=["a", "b"])
    r = admin_client.get(reverse("purchasing:suppliers"), {"exportar": "csv"})
    text = r.content.decode("utf-8-sig")
    assert r["Content-Type"].startswith("text/csv") and text.startswith("Razón social;")
    assert "Alfa SA" in text and "a|b" in text


def test_importacion_masiva_todo_o_nada():
    good = make_cuit("30", "11111111")
    ok = f"Razón social;Documento;Condición de IVA;Provincia;Plazo de pago;Saldo inicial\nUno SA;{good};RI;Salta;15;1.000,50\n"
    rows = suppliers.parse(ok)
    assert all(r.ok for r in rows) and rows[0].data["opening_balance"] == D("1000.50")
    bad = ok + "Dos SA;30-12345678-0;RI;Salta;15;0\nTres SA;{};RI;Narnia;7;0\n".format(
        make_cuit("30", "22222222")
    )
    rows = suppliers.parse(bad)
    assert [r.ok for r in rows] == [True, False, False]
    with pytest.raises(suppliers.SupplierImportError, match="no se importó nada"):
        suppliers.import_rows(rows, user=None)
    assert not Supplier.objects.exists()
    assert suppliers.import_rows(suppliers.parse(ok), user=None) == 1 and Supplier.objects.count() == 1


def test_importacion_rechaza_documento_que_ya_existe_y_repetidos(supplier):
    text = f"Razón social;Documento\nA;{supplier.tax_id}\nB;{make_cuit('30', '33333333')}\nC;{make_cuit('30', '33333333')}\n"
    rows = suppliers.parse(text)
    assert [r.ok for r in rows] == [False, True, False]


def test_pantalla_de_importacion_revisa_y_confirma(admin_client):
    good = make_cuit("30", "44444444")
    csv_text = f"Razón social;Documento\nCuatro SA;{good}\n"
    r = admin_client.post(
        reverse("purchasing:supplier_import"), {"file": SimpleUploadedFile("p.csv", csv_text.encode())}
    )
    assert r.status_code == 200 and b"listas para importar" in r.content and not Supplier.objects.exists()
    r = admin_client.post(reverse("purchasing:supplier_import"), {"confirm": "1", "csv_text": csv_text})
    assert r.status_code == 302 and Supplier.objects.get().legal_name == "Cuatro SA"
    assert AuditLog.objects.filter(action="purchasing.suppliers_imported").exists()


def test_proveedor_con_compras_no_se_borra(admin_client, supplier):
    buy(supplier, taxed_21=D(10))
    admin_client.post(reverse("purchasing:supplier_delete", args=[supplier.pk]))
    assert Supplier.objects.filter(pk=supplier.pk).exists()
    free = new_supplier("Sin movimientos")
    admin_client.post(reverse("purchasing:supplier_delete", args=[free.pk]))
    assert not Supplier.objects.filter(pk=free.pk).exists()


def test_ficha_muestra_el_saldo(admin_client, supplier):
    buy(supplier, taxed_21=D(1000))
    html = admin_client.get(reverse("purchasing:supplier_detail", args=[supplier.pk])).content.decode()
    assert "$1.210,00" in html and "Cuenta corriente" in html


# ── Pantallas de compras ─────────────────────────────────────────────────────


def post_purchase(client, supplier, **kw):
    today = timezone.localdate().isoformat()
    data = {
        "supplier": supplier.pk, "doc_type": "FCA", "number": "0001-00004321", "issued_on": today,
        "accounting_date": today, "currency": "ARS", "exchange_rate": "1", "taxed_21": "100.000,00",
        "taxed_10_5": "50.000", "global_discount": "10.000", "vat_perception": "4.500", "mode": "amounts",
        "accion": "guardar", "iibb_jurisdiction": ["Buenos Aires"], "iibb_amount": ["3.000"],
    }  # fmt: skip
    data.update(kw)
    return client.post(reverse("purchasing:purchase_create"), data)


def test_calcular_propone_el_iva_proporcional(admin_client, supplier):
    r = post_purchase(admin_client, supplier, accion="calcular")
    assert r.status_code == 200
    assert r.context["preview"]["proposed_vat"] == D("24500.00") and r.context["preview"]["total"] == D(
        "172000.00"
    )
    html = r.content.decode()
    assert 'value="24500"' in html and "$140.000,00" in html and "$172.000,00" in html
    assert not Purchase.objects.exists()


def test_guardar_desde_la_pantalla(admin_client, supplier):
    r = post_purchase(admin_client, supplier)
    p = Purchase.objects.get()
    assert r.status_code == 302 and r["Location"] == reverse("purchasing:purchase_detail", args=[p.pk])
    assert p.total == D("172000.00") and p.iibb.get().jurisdiction == "Buenos Aires"
    html = admin_client.get(r["Location"]).content.decode()
    assert "$172.000,00" in html and "$24.500,00" in html and "Percepción IIBB Buenos Aires" in html


def test_pantalla_rechaza_duplicado_y_muestra_el_error(admin_client, supplier):
    post_purchase(admin_client, supplier)
    r = post_purchase(admin_client, supplier)
    assert r.status_code == 400 and "no se repite" in r.content.decode() and Purchase.objects.count() == 1


def test_pantalla_rechaza_iva_fuera_de_tolerancia(admin_client, supplier):
    r = post_purchase(admin_client, supplier, vat_amount="24.600")
    assert r.status_code == 400 and "El IVA solo puede apartarse $1" in r.content.decode()


def test_pantalla_compra_con_productos(owned, admin_client, supplier, variant, wh):
    r = post_purchase(
        admin_client, supplier, mode="lines", warehouse=wh.pk, taxed_21="", taxed_10_5="", global_discount="",
        vat_perception="", iibb_jurisdiction=[], iibb_amount=[], variant_id=[variant.pk], description=["Buzo"],
        quantity=["10"], unit_cost=["1.000,00"], bonus=[""], d1=["10"], d2=["5"], d3=["2"], vat=["21"],
        order_line_id=[""], discount_mode="cascade",
    )  # fmt: skip
    assert r.status_code == 302, r.content.decode()[:2000]
    p = Purchase.objects.get()
    assert p.lines.get().net == D("8379.00") and level(variant, wh).on_hand == 10  # 10 × 1.000 × 0,8379


def test_adjunto_valida_extension_y_contenido(admin_client, supplier):
    bad = SimpleUploadedFile("x.pdf", b"no soy un pdf")
    r = post_purchase(admin_client, supplier, attachment=bad)
    assert r.status_code == 400 and "no coincide" in r.content.decode()
    r = post_purchase(admin_client, supplier, attachment=SimpleUploadedFile("x.exe", b"MZ"))
    assert r.status_code == 400
    ok = SimpleUploadedFile("factura.pdf", b"%PDF-1.4 contenido")
    r = post_purchase(admin_client, supplier, attachment=ok)
    p = Purchase.objects.get()
    assert r.status_code == 302 and p.attachment_name == "factura.pdf"
    down = admin_client.get(reverse("purchasing:purchase_attachment", args=[p.pk]))
    assert down.status_code == 200 and down["Cache-Control"] == "private, no-store"


def test_listado_con_columnas_y_filtros(admin_client, supplier):
    other = new_supplier("Otro SRL")
    old = timezone.localdate() - timedelta(days=90)
    buy(supplier, taxed_21=D(1000), untaxed=D(50), global_discount=D(20))
    buy(other, number="0001-00000002", taxed_21=D(500), issued_on=old, accounting_date=old)
    url = reverse("purchasing:purchases")
    assert len(admin_client.get(url).context["items"]) == 2
    assert [p.supplier for p in admin_client.get(url, {"proveedor": other.pk}).context["items"]] == [other]
    assert len(admin_client.get(url, {"periodo": "30"}).context["items"]) == 1
    assert (
        len(
            admin_client.get(
                url, {"desde": (old - timedelta(days=1)).isoformat(), "hasta": old.isoformat()}
            ).context["items"]
        )
        == 1
    )
    assert len(admin_client.get(url, {"q": "00000002"}).context["items"]) == 1
    assert len(admin_client.get(url, {"q": "otro"}).context["items"]) == 1
    html = admin_client.get(url).content.decode()
    for col in ("Neto gravado", "IVA", "No gravado", "Percepciones", "Desc. global", "Total"):
        assert col in html


def test_exporte_de_compras(admin_client, supplier):
    buy(supplier, taxed_21=D(1000))
    r = admin_client.get(reverse("purchasing:purchases"), {"exportar": "csv"})
    text = r.content.decode("utf-8-sig")
    assert "Neto gravado;IVA;No gravado" in text and "FC A 0001-00000001" in text and "1210,00" in text


def test_listado_vacio_ofrece_cargar_la_primera(admin_client):
    html = admin_client.get(reverse("purchasing:purchases")).content.decode()
    assert "Todavía no hay compras cargadas" in html


def test_duplicar_arma_la_compra_sin_numero(admin_client, supplier):
    buy(supplier, taxed_21=D(1000))
    p = Purchase.objects.get()
    r = admin_client.get(reverse("purchasing:purchase_create"), {"copiar": p.pk})
    assert r.status_code == 200 and r.context["form"].initial["number"] == ""
    assert r.context["form"].initial["taxed_21"] == "1000"


def test_anular_desde_la_pantalla_y_borrar_sin_efectos(admin_client, supplier):
    p = buy(supplier, taxed_21=D(10))
    r = admin_client.post(
        reverse("purchasing:purchase_void", args=[p.pk]), {"accion": "anular", "reason": ""}
    )
    assert r.status_code == 302 and not Purchase.objects.get().is_voided
    admin_client.post(
        reverse("purchasing:purchase_void", args=[p.pk]), {"accion": "anular", "reason": "Error"}
    )
    assert Purchase.objects.get().is_voided
    q = buy(supplier, number="2", taxed_21=D(10))
    admin_client.post(reverse("purchasing:purchase_void", args=[q.pk]), {"accion": "borrar"})
    assert not Purchase.objects.filter(pk=q.pk).exists()


def test_historial_de_compras_por_variante(admin_client, supplier, wh, variant):
    buy(supplier, warehouse=wh, lines=[line(variant, 5, 700)])
    buy(supplier, number="0001-00000002", warehouse=wh, lines=[line(variant, 5, 800)])
    url = reverse("purchasing:history")
    assert len(admin_client.get(url).context["items"]) == 2
    assert len(admin_client.get(url, {"q": "BUZ-1"}).context["items"]) == 2
    assert len(admin_client.get(url, {"q": "inexistente"}).context["items"]) == 0
    text = admin_client.get(url, {"exportar": "csv"}).content.decode("utf-8-sig")
    assert "BUZ-1" in text and "700,00" in text and "800,00" in text


def test_busqueda_de_producto_propone_el_ultimo_costo(admin_client, variant, admin_user):
    pricing.set_cost(variant, D("1234.50"), user=admin_user)
    html = admin_client.get(reverse("purchasing:product_search"), {"q": "BUZ"}).content.decode()
    assert "BUZ-1" in html and "1.234,50" in html


def test_categorias_de_compra(admin_client, supplier):
    admin_client.post(reverse("purchasing:categories"), {"name": "Mercadería"})
    cat = PurchaseCategory.objects.get()
    admin_client.post(reverse("purchasing:categories"), {"toggle": cat.pk})
    assert not PurchaseCategory.objects.get().is_active
    assert b"Mercader" in admin_client.get(reverse("purchasing:categories")).content


# ── Filtro por proveedor del aumento masivo (pendiente de RC-03) ─────────────


def test_aumento_masivo_filtra_por_proveedor(admin_client, supplier, wh, variant, admin_user):
    other_variant = Variant.objects.create(product=Product.objects.create(name="Remera"), sku="REM-1")
    pricing.set_cost(variant, D(100), user=admin_user)
    pricing.set_cost(other_variant, D(100), user=admin_user)
    buy(supplier, warehouse=wh, lines=[line(variant, 1, 100)])
    r = admin_client.post(
        reverse("pricing:mass_update"),
        {"target": "cost", "mode": "percent", "value": "10", "supplier": supplier.pk},
    )
    assert r.status_code == 200 and r.context["total"] == 1
    assert [c.variant for c in r.context["changes"]] == [variant]
    sin = admin_client.post(
        reverse("pricing:mass_update"), {"target": "cost", "mode": "percent", "value": "10"}
    )
    assert b"al menos un filtro" in sin.content


# ── Órdenes de compra (T4) ───────────────────────────────────────────────────


def order_fields(**kw):
    base = {
        "area": "Compras", "requester": "María", "date": timezone.localdate(), "delivery_date": None,
        "currency": "ARS", "exchange_rate": D(1), "notes": "",
    }  # fmt: skip
    base.update(kw)
    return base


def oc_line(variant, qty=10, cost=1000, **kw):
    return {
        "variant": variant, "description": variant.product.name, "quantity": D(qty), "unit_cost": D(cost),
        "bonus_pct": D(0), "vat_rate": D(21), **kw,
    }  # fmt: skip


def test_numero_correlativo_de_ordenes(supplier, variant):
    a = orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])
    b = orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])
    assert (a.number, b.number) == (1, 2)


def test_la_orden_no_mueve_stock_ni_cuenta_corriente(owned, supplier, variant, wh):
    orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])
    assert not StockMovement.objects.exists() and services.supplier_balance(supplier)["balance"] == 0
    assert not Purchase.objects.exists()


def test_validaciones_de_la_orden(supplier, variant):
    with pytest.raises(orders.OrderError, match="área"):
        orders.create_order(supplier=supplier, fields=order_fields(area=""), lines=[oc_line(variant)])
    with pytest.raises(orders.OrderError, match="al menos una línea"):
        orders.create_order(supplier=supplier, fields=order_fields(), lines=[])
    with pytest.raises(orders.OrderError, match="tipo de cambio"):
        orders.create_order(
            supplier=supplier, fields=order_fields(exchange_rate=D(0)), lines=[oc_line(variant)]
        )
    with pytest.raises(orders.OrderError, match="mayor a 0"):
        orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant, 1, 0)])


def test_recibir_6_de_10_deja_recibida_parcial_con_4_pendientes(supplier, variant, wh):
    order = orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant, 10, 1000)])
    assert orders.status_of(order) == orders.PENDING
    oline = order.lines.get()
    buy(supplier, warehouse=wh, order=order, lines=[line(variant, 6, 1000, order_line=oline)])
    rows = orders.line_rows(order)
    assert (rows[0]["received"], rows[0]["pending"]) == (6, 4)
    assert orders.status_of(order) == orders.PARTIAL
    buy(
        supplier,
        number="0001-00000002",
        warehouse=wh,
        order=order,
        lines=[line(variant, 4, 1000, order_line=oline)],
    )
    assert orders.status_of(order) == orders.RECEIVED


def test_compra_anulada_no_cuenta_como_recibida(supplier, variant, wh, admin_user):
    order = orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant, 10)])
    p = buy(
        supplier, warehouse=wh, order=order, lines=[line(variant, 10, 1000, order_line=order.lines.get())]
    )
    assert orders.status_of(order) == orders.RECEIVED
    services.void_purchase(p, reason="Error", user=admin_user)
    assert orders.status_of(order) == orders.PENDING


def test_cancelar_orden(supplier, variant, admin_user):
    order = orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])
    orders.cancel_order(order, user=admin_user)
    order.refresh_from_db()
    assert orders.status_of(order) == orders.CANCELLED
    with pytest.raises(orders.OrderError, match="ya está cancelada"):
        orders.cancel_order(order, user=admin_user)
    with pytest.raises(orders.OrderError, match="cancelada"):
        orders.update_order(order, supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])


def test_orden_con_compras_no_se_edita(supplier, variant, wh):
    order = orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])
    buy(supplier, warehouse=wh, order=order, lines=[line(variant, 1, 1000, order_line=order.lines.get())])
    with pytest.raises(orders.OrderError, match="compras cargadas"):
        orders.update_order(order, supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])


def test_crear_compra_desde_la_orden_precarga_pendientes(admin_client, supplier, variant, wh):
    order = orders.create_order(
        supplier=supplier,
        fields=order_fields(currency="USD", exchange_rate=D("1000")),
        lines=[oc_line(variant, 10, 12)],
    )
    buy(supplier, doc_type="FCE", currency="USD", exchange_rate=D(1000), warehouse=wh, order=order,
        lines=[line(variant, 6, 12, vat_rate=0, order_line=order.lines.get())])  # fmt: skip
    r = admin_client.get(reverse("purchasing:purchase_create"), {"oc": order.pk})
    form = r.context["form"]
    assert form.initial["supplier"] == supplier.pk and form.initial["currency"] == "USD"
    assert form.initial["exchange_rate"] == "1000"
    (pre,) = r.context["lines"]
    assert (
        pre["quantity"] == "4"
        and pre["vat"] == "21"
        and pre["order_line_id"] == order.lines.get().pk
        and r.context["mode"] == "lines"
    )


def test_pantallas_de_ordenes_pdf_y_exporte(admin_client, supplier, variant):
    r = admin_client.post(
        reverse("purchasing:order_create"),
        {
            "supplier": supplier.pk, "area": "Local", "requester": "Ana", "date": timezone.localdate().isoformat(),
            "currency": "ARS", "exchange_rate": "1", "variant_id": [variant.pk], "description": ["Buzo"],
            "quantity": ["10"], "unit_cost": ["1.000"], "bonus": [""], "vat": ["21"],
        },
    )  # fmt: skip
    order = PurchaseOrder.objects.get()
    assert r.status_code == 302 and order.number == 1
    assert b"Pendiente" in admin_client.get(reverse("purchasing:orders")).content
    detail = admin_client.get(reverse("purchasing:order_detail", args=[order.pk]))
    assert b"$12.100,00" in detail.content and b"Crear compra desde la orden" in detail.content
    pdf = admin_client.get(reverse("purchasing:order_pdf", args=[order.pk]))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    csv_text = admin_client.get(reverse("purchasing:order_export", args=[order.pk])).content.decode(
        "utf-8-sig"
    )
    assert "Pendiente" in csv_text and "BUZ-1" in csv_text
    admin_client.post(reverse("purchasing:order_cancel", args=[order.pk]))
    assert orders.status_of(PurchaseOrder.objects.get()) == orders.CANCELLED


def test_listado_de_ordenes_filtra_por_estado(admin_client, supplier, variant):
    a = orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])
    orders.create_order(supplier=supplier, fields=order_fields(), lines=[oc_line(variant)])
    orders.cancel_order(a, user=None)
    rows = admin_client.get(reverse("purchasing:orders"), {"estado": "cancelled"}).context["rows"]
    assert [o.pk for o, _, _ in rows] == [a.pk]


# ── Permisos y límites entre módulos ─────────────────────────────────────────

SCREENS = (
    "suppliers", "supplier_create", "supplier_import", "categories", "purchases", "purchase_create", "history",
    "orders", "order_create",
)  # fmt: skip


@pytest.mark.parametrize("name", SCREENS)
def test_pantallas_abren_para_el_administrador(admin_client, name):
    assert admin_client.get(reverse(f"purchasing:{name}")).status_code == 200


@pytest.mark.parametrize("role", [VENDEDOR, VENTAS, DEPOSITO])
@pytest.mark.parametrize("name", SCREENS)
def test_otros_roles_reciben_403(client, users_by_role, role, name):
    client.force_login(users_by_role[role])
    assert client.get(reverse(f"purchasing:{name}")).status_code == 403


def test_vendedor_no_ve_detalles_ni_acciones(client, users_by_role, supplier):
    p = buy(supplier, users_by_role[ADMIN], taxed_21=D(10))
    order = orders.create_order(
        supplier=supplier, fields=order_fields(), lines=[{"description": "x", "quantity": D(1), "unit_cost": D(5),
                                                          "bonus_pct": D(0), "vat_rate": D(21)}],
    )  # fmt: skip
    client.force_login(users_by_role[VENDEDOR])
    urls = [
        reverse("purchasing:supplier_detail", args=[supplier.pk]), reverse("purchasing:purchase_detail", args=[p.pk]),
        reverse("purchasing:purchase_edit", args=[p.pk]), reverse("purchasing:purchase_void", args=[p.pk]),
        reverse("purchasing:purchase_attachment", args=[p.pk]), reverse("purchasing:order_detail", args=[order.pk]),
        reverse("purchasing:order_pdf", args=[order.pk]), reverse("purchasing:order_export", args=[order.pk]),
    ]  # fmt: skip
    assert [client.get(u).status_code for u in urls] == [403] * len(urls)
    assert client.post(reverse("purchasing:supplier_delete", args=[supplier.pk])).status_code == 403
    assert client.post(reverse("purchasing:order_cancel", args=[order.pk])).status_code == 403


def test_solo_el_administrador_tiene_permisos_de_compras():
    from apps.accounts.roles import ROLE_PERMISSIONS

    for role, perms in ROLE_PERMISSIONS.items():
        has = any(p.startswith("purchasing.") for p in perms)
        assert has == (role == ADMIN), role


def test_inventario_y_compras_respetan_los_limites_entre_modulos():
    root = Path(__file__).resolve().parent.parent / "apps"
    inv = re.compile(r"(from|import)\s+apps\.purchasing")
    assert not [
        p.name for p in (root / "inventory").rglob("*.py") if inv.search(p.read_text(encoding="utf-8"))
    ]
    banned = re.compile(
        r"(from|import)\s+apps\.(sales|wholesale\.(?!storage)|integrations|customers\.(?!padron))"
    )
    offenders = [
        p.name
        for p in (root / "purchasing").rglob("*.py")
        if "migrations" not in p.parts and banned.search(p.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders


def test_navegacion_muestra_compras_solo_al_administrador(client, users_by_role):
    from apps.core import navigation

    admin = users_by_role[ADMIN]
    keys = {i.key for i in navigation.all_items() if i.visible_for(admin)}
    assert {"purchasing_suppliers", "purchasing_purchases", "purchasing_orders", "purchasing_history"} <= keys
    seller = users_by_role[VENDEDOR]
    assert not {
        i.key for i in navigation.all_items() if i.visible_for(seller) and i.key.startswith("purchasing")
    }


def test_acciones_de_auditoria_de_compras_estan_catalogadas(supplier, admin_user):
    p = buy(supplier, admin_user, taxed_21=D(10))
    services.void_purchase(p, reason="Prueba", user=admin_user)
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"purchasing.purchase_created", "purchasing.purchase_voided"} <= actions
