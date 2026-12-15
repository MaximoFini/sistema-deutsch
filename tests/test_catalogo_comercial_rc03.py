"""RC-03 (DDEV-101): costo, rentabilidad, listas automáticas, aumentos masivos, rubros y ficha del cliente.

Los números son los de docs/contabilium/02-circuito-comercial.md (5.1, 5.5, 5.6, 12.3 a 12.5).
"""

from decimal import Decimal as D

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.roles import DEPOSITO, VENDEDOR, VENTAS
from apps.audit.models import AuditLog
from apps.catalog.models import Product, Rubro, Variant
from apps.core import sources
from apps.core.models import CompanySettings, DataSource
from apps.customers import padron
from apps.customers.models import Address, Customer
from apps.inventory import services as stock
from apps.inventory.models import StockMovement
from apps.pricing import services
from apps.pricing.models import PriceList, PriceListItem, VariantCost
from apps.sales import manual
from apps.sales.models import SalesDocument, Shipment

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def system_owns_prices_and_customers():
    """Como RC-03 es el dueño de precios y clientes, los tests parten con el sistema como fuente de verdad."""
    sources.set_source("price", DataSource.Source.SYSTEM)
    sources.set_source("customer", DataSource.Source.SYSTEM)


@pytest.fixture
def variant():
    product = Product.objects.create(name="Malla")
    return Variant.objects.create(product=product, sku="MAL-1")


@pytest.fixture
def minorista():
    return PriceList.objects.get(code="MINORISTA")


@pytest.fixture
def mayorista():
    return PriceList.objects.get(code="MAYORISTA")


def set_rounding(value):
    company = CompanySettings.objects.get_or_create(pk=1)[0]
    company.price_rounding = value
    company.save()


# ── 5.1 Precio por costo y rentabilidad ──────────────────────────────────────


def test_precio_por_costo_rentabilidad_iva_y_redondeo():
    quote = services.compute_price(D("10000"), D("60"), 21, rounding=100)
    assert quote.with_vat == D("19400.00") and quote.without_vat == D("16033.06")


def test_sin_redondeo_el_precio_es_19360():
    assert services.compute_price(D("10000"), D("60"), 21).with_vat == D("19360.00")


def test_sin_costo_la_rentabilidad_se_aplica_sobre_el_precio_cargado():
    quote = services.compute_price(None, D("10"), 21, price_with_vat=D("1210"))
    assert quote.with_vat == D("1331.00")


def test_sin_rentabilidad_no_hay_precio_calculado():
    assert services.compute_price(D("100"), None) is None and services.compute_price(D("100"), D("0")) is None


def test_cargar_costo_con_rentabilidad_fija_el_precio_de_la_lista_minorista(variant, minorista, admin_user):
    set_rounding(100)
    services.save_pricing(variant, margin_pct=D("60"), vat_rate=D("21"), user=admin_user)
    services.set_cost(variant, D("10000"), user=admin_user)
    item = services.current_price(minorista, variant)
    assert item.price == D("19400.00") and item.changed_by == admin_user and "Costo" in item.reason


def test_guardar_dos_veces_la_rentabilidad_sin_costo_no_compone_el_precio(variant, minorista):
    services.set_price(minorista, variant, D("1000"))
    services.save_pricing(variant, margin_pct=D("10"), vat_rate=D("21"))
    services.save_pricing(variant, margin_pct=D("10"), vat_rate=D("21"))
    assert services.current_price(minorista, variant).price == D("1000.00")


# ── Historial: nunca se pisa una fila ────────────────────────────────────────


def test_cada_cambio_de_costo_y_de_precio_agrega_una_fila(variant, minorista, admin_user):
    services.set_cost(variant, D("100"), user=admin_user)
    assert services.set_cost(variant, D("100"), user=admin_user) is None  # sin cambio, sin fila
    services.set_cost(variant, D("120"), user=admin_user)
    assert VariantCost.objects.filter(variant=variant).count() == 2
    t = timezone.now()
    services.set_price(
        minorista, variant, D("500"), valid_from=t - timezone.timedelta(days=1), user=admin_user
    )
    services.set_price(minorista, variant, D("600"), valid_from=t, user=admin_user)
    assert PriceListItem.objects.filter(price_list=minorista, variant=variant).count() == 2
    assert services.current_price(minorista, variant).price == D("600")


def test_costo_negativo_no_se_guarda(variant):
    with pytest.raises(ValueError):
        services.set_cost(variant, D("-1"))


# ── 5.6 Lista automática ─────────────────────────────────────────────────────


def test_cambiar_la_lista_base_actualiza_la_automatica_en_el_mismo_momento(variant, minorista, mayorista):
    mayorista.base_list, mayorista.auto_pct = minorista, D("-30")
    mayorista.save()
    services.set_price(minorista, variant, D("10000"))
    assert services.current_price(mayorista, variant).price == D("7000.00")
    services.set_price(minorista, variant, D("12000"))
    assert services.current_price(mayorista, variant).price == D("8400.00")


def test_cambiar_el_porcentaje_recalcula_toda_la_lista(variant, minorista, mayorista):
    services.set_price(minorista, variant, D("10000"))
    mayorista.base_list, mayorista.auto_pct = minorista, D("-20")
    mayorista.save()
    assert services.recalculate_automatic_list(mayorista) == 1
    assert services.current_price(mayorista, variant).price == D("8000.00")


def test_una_lista_no_puede_ser_base_de_si_misma_ni_de_otra_automatica(minorista, mayorista):
    with pytest.raises(ValueError):
        services.validate_automatic_list(minorista, minorista, D("10"))
    mayorista.base_list, mayorista.auto_pct = minorista, D("-30")
    mayorista.save()
    otra = PriceList.objects.create(code="X", name="X")
    with pytest.raises(ValueError):
        services.validate_automatic_list(otra, mayorista, D("5"))


# ── 5.5 / 12.3 Aumento masivo ────────────────────────────────────────────────


def _catalogo(minorista):
    out = []
    for sku, price in (("A-1", "1000"), ("A-2", "2000"), ("B-1", "500")):
        v = Variant.objects.create(product=Product.objects.create(name=f"Prod {sku}"), sku=sku)
        services.set_price(minorista, v, D(price))
        out.append(v)
    return out


def test_aumento_masivo_calcula_antes_y_despues_sin_escribir(minorista):
    _catalogo(minorista)
    changes = services.mass_changes(
        Variant.objects.filter(sku__startswith="A-"),
        target="price",
        mode="percent",
        value=D("10"),
        price_list=minorista,
    )
    assert [(c.before, c.after) for c in changes] == [
        (D("1000.00"), D("1100.00")),
        (D("2000.00"), D("2200.00")),
    ]
    assert PriceListItem.objects.filter(price_list=minorista).count() == 3  # nada escrito


def test_aumento_masivo_aplica_y_deja_historial_con_usuario(minorista, admin_user):
    a1, a2, b1 = _catalogo(minorista)
    changes = services.mass_changes(
        Variant.objects.filter(sku__startswith="A-"),
        target="price",
        mode="amount",
        value=D("-100"),
        price_list=minorista,
    )
    assert services.apply_mass_changes(changes, target="price", price_list=minorista, user=admin_user) == 2
    assert services.current_price(minorista, a1).price == D("900.00")
    assert services.current_price(minorista, b1).price == D("500.00")
    assert PriceListItem.objects.filter(variant=a1).count() == 2


def test_aumento_masivo_sobre_costo_recalcula_el_precio_de_quien_tiene_rentabilidad(minorista, admin_user):
    v = Variant.objects.create(product=Product.objects.create(name="P"), sku="C-1")
    services.save_pricing(v, margin_pct=D("100"), vat_rate=D("0"))
    services.set_cost(v, D("100"))
    assert services.current_price(minorista, v).price == D("200.00")
    changes = services.mass_changes([v], target="cost", mode="percent", value=D("50"))
    services.apply_mass_changes(changes, target="cost", user=admin_user)
    assert services.current_cost(v).cost == D("150.00")
    assert services.current_price(minorista, v).price == D("300.00")


def test_aumento_masivo_no_se_permite_sobre_lista_automatica(minorista, mayorista):
    mayorista.base_list, mayorista.auto_pct = minorista, D("-30")
    mayorista.save()
    with pytest.raises(ValueError):
        services.mass_changes([], target="price", mode="percent", value=D("5"), price_list=mayorista)


def test_costo_promedio_ponderado():
    assert services.weighted_average(10, D("20000"), 10, D("25000")) == D("22500.00")
    assert services.weighted_average(0, D("999"), 4, D("100")) == D("100.00")


def test_la_compra_actualiza_el_costo_con_el_promedio(variant):
    services.set_cost(variant, D("20000"))
    services.register_purchase_cost(variant, on_hand_before=10, qty_in=10, unit_cost=D("25000"))
    assert services.current_cost(variant).cost == D("22500.00")
    assert services.current_cost(variant) and VariantCost.objects.filter(variant=variant).count() == 2


# ── Pantallas ────────────────────────────────────────────────────────────────


def test_el_costo_solo_lo_ve_quien_tiene_el_permiso(client, users_by_role, variant):
    for role in (DEPOSITO, VENTAS, VENDEDOR):
        client.force_login(users_by_role[role])
        assert client.get(reverse("pricing:costs")).status_code == 403
        assert client.get(reverse("pricing:variant", args=[variant.pk])).status_code == 403
        assert client.get(reverse("pricing:mass_update")).status_code == 403


def test_pantalla_de_costo_guarda_y_muestra_historial(admin_client, variant, minorista):
    url = reverse("pricing:variant", args=[variant.pk])
    response = admin_client.post(url, {"cost": "10.000,00", "margin_pct": "60", "vat_rate": "21"})
    assert response.status_code == 302
    assert services.current_cost(variant).cost == D("10000.00")
    assert services.current_price(minorista, variant).price == D("19360.00")
    assert AuditLog.objects.filter(action="pricing.variant_changed").exists()
    page = admin_client.get(url)
    assert b"19360" in page.content or b"19.360" in page.content
    assert admin_client.get(reverse("pricing:costs")).status_code == 200


def test_pantalla_de_listas_guarda_la_lista_automatica(admin_client, variant, minorista, mayorista):
    services.set_price(minorista, variant, D("10000"))
    admin_client.post(
        reverse("pricing:lists"), {"price_list": mayorista.pk, "base_list": minorista.pk, "auto_pct": "-30"}
    )
    mayorista.refresh_from_db()
    assert mayorista.is_automatic and services.current_price(mayorista, variant).price == D("7000.00")
    bad = admin_client.post(
        reverse("pricing:lists"),
        {"price_list": minorista.pk, "base_list": mayorista.pk, "auto_pct": "5"},
        follow=True,
    )
    minorista.refresh_from_db()
    assert not minorista.is_automatic and b"autom" in bad.content


def test_aumento_masivo_por_pantalla_pide_confirmar(admin_client, minorista):
    a1, _, _ = _catalogo(minorista)
    data = {"target": "price", "price_list": minorista.pk, "mode": "percent", "value": "10", "sku": "A-"}
    preview = admin_client.post(reverse("pricing:mass_update"), data)
    assert preview.status_code == 200 and preview.context["total"] == 2
    assert services.current_price(minorista, a1).price == D("1000.00")  # sin confirmar no escribe
    done = admin_client.post(
        reverse("pricing:mass_update"), {**data, "confirm": "1", "change_hash": preview.context["change_hash"]}
    )
    assert done.status_code == 302
    assert services.current_price(minorista, a1).price == D("1100.00")
    assert AuditLog.objects.filter(action="pricing.mass_update").exists()


def test_aumento_masivo_exige_algun_filtro(admin_client, minorista):
    response = admin_client.post(
        reverse("pricing:mass_update"),
        {"target": "price", "price_list": minorista.pk, "mode": "percent", "value": "10"},
    )
    assert response.status_code == 200 and b"al menos un filtro" in response.content


def test_nada_de_esto_escribe_en_los_canales(variant, minorista, mayorista, in_memory_queue):
    mayorista.base_list, mayorista.auto_pct = minorista, D("-30")
    mayorista.save()
    services.set_price(minorista, variant, D("10"))
    services.set_cost(variant, D("5"))
    assert not in_memory_queue.jobs  # ningún trabajo hacia Tiendanube ni Mercado Libre


# ── 12.4 Ficha del cliente ───────────────────────────────────────────────────


def ficha(**over):
    data = {
        "legal_name": "Natación SRL", "tax_id_type": "CUIT", "tax_id": "30-71234567-8", "vat_condition": "RI",
        "personeria": "J", "kind": "retail", "fixed_discount_pct": "0", "is_active": "on",
    }  # fmt: skip
    data.update(over)
    return data


def test_un_responsable_inscripto_no_se_guarda_con_dni(admin_client):
    response = admin_client.post(reverse("customers:create"), ficha(tax_id_type="DNI", tax_id="30111222"))
    assert response.status_code == 200 and b"solo con CUIT" in response.content
    assert not Customer.objects.exists()


def test_persona_juridica_solo_con_cuit_y_consumidor_final_admite_dni(admin_client):
    r = admin_client.post(
        reverse("customers:create"), ficha(vat_condition="CF", tax_id_type="DNI", tax_id="30111222")
    )
    assert r.status_code == 200 and b"jur" in r.content  # sigue siendo persona jurídica
    ok = admin_client.post(
        reverse("customers:create"),
        ficha(vat_condition="CF", personeria="F", tax_id_type="DNI", tax_id="30111222"),
    )
    assert ok.status_code == 302


def test_ficha_guarda_vendedor_descuento_domicilio_y_etiquetas(admin_client, admin_user):
    response = admin_client.post(
        reverse("customers:create"),
        ficha(seller=admin_user.pk, fixed_discount_pct="10", street="San Martín", number="12", city="Rosario",
              province="Santa Fe", tags_text="club, natación", billing_email="fact@x.com", internal_code="C-1"),
    )  # fmt: skip
    customer = Customer.objects.get()
    assert (
        response.status_code == 302
        and customer.seller == admin_user
        and customer.fixed_discount_pct == D("10")
    )
    assert (
        customer.tags == ["club", "natación"]
        and customer.addresses.get(kind=Address.Kind.FISCAL).province == "Santa Fe"
    )
    assert AuditLog.objects.filter(action="customer.created").exists()
    assert admin_client.get(reverse("customers:edit", args=[customer.pk])).status_code == 200
    assert (
        "Natación SRL".encode()
        in admin_client.get(reverse("customers:list") + f"?vendedor={admin_user.pk}").content
    )


def test_el_descuento_va_de_0_a_100(admin_client):
    r = admin_client.post(reverse("customers:create"), ficha(fixed_discount_pct="120"))
    assert r.status_code == 200 and not Customer.objects.exists()


def test_la_ficha_exige_permisos(client, users_by_role):
    client.force_login(users_by_role[DEPOSITO])
    assert client.get(reverse("customers:list")).status_code == 403
    client.force_login(users_by_role[VENDEDOR])
    assert client.get(reverse("customers:list")).status_code == 200
    assert client.get(reverse("customers:create")).status_code == 403


def test_consulta_a_arca_sin_certificado_avisa_y_no_rompe(admin_client):
    r = admin_client.post(reverse("customers:create"), {**ficha(), "consultar_arca": "1"}, follow=True)
    assert r.status_code == 200 and b"falta el certificado" in r.content


def test_consulta_a_arca_completa_los_datos(admin_client, settings):
    settings.ARCA_PADRON_BACKEND = "tests.test_catalogo_comercial_rc03.fake_padron"
    r = admin_client.post(reverse("customers:create"), {"tax_id": "30-71234567-8", "consultar_arca": "1"})
    assert b"Club Atl" in r.content and b"Rosario" in r.content
    assert not Customer.objects.exists()  # solo completa el formulario, no guarda


def test_cuit_inexistente_muestra_no_se_encontraron_datos(admin_client, settings):
    settings.ARCA_PADRON_BACKEND = "tests.test_catalogo_comercial_rc03.fake_padron"
    r = admin_client.post(
        reverse("customers:create"), {"tax_id": "20-11111111-2", "consultar_arca": "1"}, follow=True
    )
    assert r.status_code == 200 and b"No se encontraron datos" in r.content
    assert padron.lookup("123").found is False


def fake_padron(cuit):
    if cuit == "30712345678":
        return {
            "legal_name": "Club Atlético Test",
            "vat_condition": "RI",
            "street": "Córdoba 100",
            "city": "Rosario",
            "province": "Santa Fe",
        }
    return None


# ── Descuento fijo y vendedor ────────────────────────────────────────────────


def test_descuento_fijo_en_pedido_manual_y_vendedor_propuesto(variant, minorista, users_by_role):
    services.set_price(minorista, variant, D("1000"))
    seller = users_by_role[VENDEDOR]
    customer = Customer.objects.create(
        legal_name="Ana", tax_id_type="DNI", tax_id="30111222", fixed_discount_pct=D("10"), seller=seller
    )
    doc = manual.create_manual_order(
        customer=customer,
        lines=[manual.ManualLine(variant, D("2"))],
        delivery=Shipment.Method.PICKUP,
        user=users_by_role[VENTAS],
    )
    assert doc.lines.get().unit_price == D("900.00") and doc.total == D("1800.00") and doc.seller == seller


def test_el_precio_cargado_a_mano_no_recibe_otro_descuento(variant, minorista, users_by_role):
    services.set_price(minorista, variant, D("1000"))
    customer = Customer.objects.create(
        legal_name="Ana", tax_id_type="DNI", tax_id="1", fixed_discount_pct=D("10")
    )
    doc = manual.create_manual_order(
        customer=customer,
        lines=[manual.ManualLine(variant, D("1"), unit_price=D("950"))],
        delivery=Shipment.Method.PICKUP,
        user=users_by_role[VENTAS],
    )
    assert doc.lines.get().unit_price == D("950.00")


def test_pedidos_se_filtran_por_vendedor(admin_client, make_user, variant, minorista):
    services.set_price(minorista, variant, D("1000"))
    seller = make_user("vendedor@test.local", VENDEDOR)
    cashier = make_user("ventas@test.local", VENTAS)
    mine = Customer.objects.create(legal_name="Con vendedor", tax_id_type="DNI", tax_id="2", seller=seller)
    other = Customer.objects.create(legal_name="Sin vendedor", tax_id_type="DNI", tax_id="3")
    for c in (mine, other):
        manual.create_manual_order(
            customer=c,
            lines=[manual.ManualLine(variant, D("1"))],
            delivery=Shipment.Method.PICKUP,
            user=cashier,
        )
    ids = set(SalesDocument.objects.filter(seller=seller).values_list("customer__legal_name", flat=True))
    assert ids == {"Con vendedor"}
    body = admin_client.get(reverse("sales:list") + f"?vendedor={seller.pk}").content
    assert b"Con vendedor" in body and b"Sin vendedor" not in body


def test_descuento_fijo_en_la_tienda_mayorista(admin_user):
    from apps.wholesale import accounts
    from apps.wholesale import cart as cart_service
    from tests.test_mayorista import fill_cart, registration_data, set_stock, set_wholesale  # noqa: F401

    v = Variant.objects.create(product=Product.objects.create(name="Malla"), sku="M-1")
    set_wholesale(v, D("10000"))
    set_stock(v, 5)
    account = accounts.register(data=registration_data(), password="Clave-de-test-123")
    accounts.approve(account, user=admin_user)
    account.refresh_from_db()
    account.customer.fixed_discount_pct = D("10")
    account.customer.save()
    cart = fill_cart(account, {v: 2})
    summary = cart_service.summarize(cart)
    assert summary.lines[0].net == D("9000.00") and summary.subtotal == D("18000.00")


# ── 12.5 Rubros y servicios ──────────────────────────────────────────────────


def test_los_productos_importados_conservan_su_rubro():
    from importlib import import_module

    from django.apps import apps as django_apps

    product = Product.objects.create(name="Gorra", category="Accesorios")
    migration = import_module("apps.catalog.migrations.0007_rubros_desde_categoria")
    migration.crear_rubros(django_apps, None)
    product.refresh_from_db()
    assert product.rubro and product.rubro.name == "Accesorios"


def test_filtrar_el_catalogo_por_rubro_y_subrubro(admin_client):
    root = Rubro.objects.create(name="Ropa")
    sub = Rubro.objects.create(name="Mallas", parent=root)
    Variant.objects.create(product=Product.objects.create(name="Malla azul", rubro=sub), sku="R-1")
    Variant.objects.create(product=Product.objects.create(name="Gorra negra"), sku="R-2")
    body = admin_client.get(reverse("catalog:list") + f"?rubro={root.pk}").content
    assert b"R-1" in body and b"R-2" not in body


def test_solo_hay_dos_niveles_de_rubro(admin_client):
    root = Rubro.objects.create(name="Ropa")
    sub = Rubro.objects.create(name="Mallas", parent=root)
    r = admin_client.post(reverse("catalog:rubros"), {"name": "Nivel 3", "parent": sub.pk, "is_active": "on"})
    assert r.status_code == 200 and not Rubro.objects.filter(name="Nivel 3").exists()
    ok = admin_client.post(reverse("catalog:rubros"), {"name": "Calzado", "is_active": "on"})
    assert ok.status_code == 302 and Rubro.objects.filter(name="Calzado").exists()


def test_un_servicio_no_tiene_stock_ni_genera_movimientos(variant):
    variant.product.kind = Product.Kind.SERVICE
    variant.product.save()
    wh = stock.default_warehouse()
    assert stock.change_reserved(variant, wh, 2) is None
    assert stock.move_on_hand(variant, wh, 5, kind=StockMovement.Kind.ADJUSTMENT) is None
    assert not StockMovement.objects.filter(variant=variant).exists()


def test_rubro_y_tipo_se_cambian_desde_la_ficha_del_producto(admin_client, variant):
    rubro = Rubro.objects.create(name="Servicios")
    r = admin_client.post(
        reverse("catalog:product_kind", args=[variant.product_id]), {"rubro": rubro.pk, "kind": "service"}
    )
    variant.product.refresh_from_db()
    assert r.status_code == 302 and variant.product.kind == "service" and variant.product.rubro == rubro


def test_la_linea_de_venta_guarda_el_costo_del_momento(variant, minorista, users_by_role):
    services.set_cost(variant, D("400"))
    services.set_price(minorista, variant, D("1000"))
    customer = Customer.objects.create(legal_name="Ana", tax_id_type="DNI", tax_id="9")
    doc = manual.create_manual_order(
        customer=customer,
        lines=[manual.ManualLine(variant, D("1"))],
        delivery=Shipment.Method.PICKUP,
        user=users_by_role[VENTAS],
    )
    services.set_cost(variant, D("500"))  # un costo posterior no cambia la venta ya hecha
    assert doc.lines.get().unit_cost == D("400.00")


# ── Fuente de verdad: mientras los precios y los clientes sean de Contabilium ───────────────────────


def test_con_precios_de_contabilium_el_costo_se_guarda_pero_el_precio_no_cambia(
    variant, minorista, admin_client
):
    sources.set_source("price", DataSource.Source.CONTABILIUM)
    services.save_pricing(variant, margin_pct=D("60"), vat_rate=D("21"))
    services.set_cost(variant, D("10000"))
    assert services.current_cost(variant).cost == D("10000.00")
    assert services.current_price(minorista, variant) is None


def test_con_precios_de_contabilium_las_pantallas_no_cambian_precios(
    admin_client, variant, minorista, mayorista
):
    sources.set_source("price", DataSource.Source.CONTABILIUM)
    url = reverse("pricing:variant", args=[variant.pk])
    page = admin_client.post(url, {"cost": "100", "margin_pct": "50", "vat_rate": "21"})
    assert page.status_code == 200 and b"Contabilium" in page.content
    assert not VariantCost.objects.filter(variant=variant).exists()  # no guardó nada a medias
    ok = admin_client.post(url, {"cost": "100", "vat_rate": "21"})
    assert ok.status_code == 302 and services.current_cost(variant).cost == D("100.00")
    admin_client.post(
        reverse("pricing:lists"), {"price_list": mayorista.pk, "base_list": minorista.pk, "auto_pct": "-30"}
    )
    mayorista.refresh_from_db()
    assert not mayorista.is_automatic
    mass = admin_client.post(
        reverse("pricing:mass_update"),
        {"target": "price", "price_list": minorista.pk, "mode": "percent", "value": "10", "sku": "MAL"},
    )
    assert mass.status_code == 200 and b"Contabilium" in mass.content


def test_con_clientes_de_contabilium_solo_se_editan_los_datos_comerciales(admin_client, admin_user):
    customer = Customer.objects.create(
        legal_name="Club Rosario", tax_id_type="CUIT", tax_id="30712345678", vat_condition="RI"
    )
    sources.set_source("customer", DataSource.Source.CONTABILIUM)
    r = admin_client.post(
        reverse("customers:edit", args=[customer.pk]),
        {
            "legal_name": "Otro nombre",
            "tax_id": "1",
            "seller": admin_user.pk,
            "fixed_discount_pct": "5",
            "kind": "retail",
            "is_active": "on",
        },
    )
    customer.refresh_from_db()
    assert r.status_code == 302 and customer.legal_name == "Club Rosario" and customer.tax_id == "30712345678"
    assert customer.seller == admin_user and customer.fixed_discount_pct == D("5")
    create = admin_client.get(reverse("customers:create"))
    assert create.status_code == 302  # el alta se hace en Contabilium
