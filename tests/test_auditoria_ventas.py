"""Auditoría de ventas, depósito e inventario (2026-12-15): cada caso falla sin la corrección y pasa con ella.

Decisiones que quedan SIN cambiar a propósito (ver el informe de la auditoría):
- Stock negativo: sigue siendo una decisión de negocio (se vende y se alerta), no se bloquea.
- Política de cobros de mayorista/manual: no se toca.
"""

from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.alerts.models import Alert
from apps.catalog.models import Product, Variant
from apps.core import sources
from apps.core.models import DataSource
from apps.customers.models import Customer
from apps.integrations.models import Channel
from apps.inventory import documents, services
from apps.inventory import orders as stock_orders
from apps.inventory.documents import Line, StockError
from apps.inventory.models import StockLevel, Warehouse
from apps.sales import delivery, manual, quotes, returns, states
from apps.sales.models import (
    DeliveryNote,
    Payment,
    Quote,
    ReturnInfo,
    SalesDocument,
    SalesLine,
    Shipment,
)
from apps.sales.quotes import QuoteError, QuoteLineInput
from apps.sales.signals import payment_confirmed

pytestmark = pytest.mark.django_db


@pytest.fixture
def owned():
    sources.set_source("stock", DataSource.Source.SYSTEM)


@pytest.fixture
def wh():
    return services.default_warehouse()


@pytest.fixture
def variant(wh):
    v = Variant.objects.create(product=Product.objects.create(name="Buzo"), sku="BUZ-A1")
    services.apply_sync_level(v, wh, 50)
    return v


@pytest.fixture
def customer():
    return Customer.objects.create(legal_name="Cliente Uno", email="uno@example.com")


def make_order(customer, variant, qty=5, channel="manual", status=states.NEW, method="carrier"):
    doc = SalesDocument.objects.create(
        doc_type="order",
        channel=Channel.objects.get(code=channel),
        customer=customer,
        status=status,
        issued_at=timezone.now(),
    )
    SalesLine.objects.create(
        document=doc, variant=variant, sku_snapshot=variant.sku, description_snapshot="Buzo (M)",
        quantity=D(qty), unit_price=D(1000),
    )  # fmt: skip
    Shipment.objects.create(document=doc, method=method, status="pending")
    return doc


def manual_order(admin_user, customer, variant, **kwargs):
    kwargs.setdefault("delivery", "pickup")
    return manual.create_manual_order(
        customer=customer, lines=[manual.ManualLine(variant, D(1), D(100))], user=admin_user, **kwargs
    )


# ── 1. Pedido manual cobrado llega a tesorería ───────────────────────────


def test_manual_cobrado_emite_payment_confirmed(admin_user, customer, variant):
    seen = []

    def receiver(sender, payment, document, **kwargs):
        seen.append((payment.status, document.pk))

    payment_confirmed.connect(receiver, weak=False, dispatch_uid="test-ventas-1")
    try:
        doc = manual_order(admin_user, customer, variant, paid=True, payment_method="cash")
        manual_order(admin_user, customer, variant, paid=False)  # sin cobrar: no emite
    finally:
        payment_confirmed.disconnect(dispatch_uid="test-ventas-1")
    assert seen == [(Payment.Status.CONFIRMED, doc.pk)]


# ── 2. Reservas en el depósito donde se hicieron ─────────────────────────


def test_liberar_y_consumir_usan_el_deposito_de_la_reserva(owned, wh, variant):
    doc = make_order(Customer.objects.create(legal_name="C"), variant, qty=3, channel="tiendanube")
    assert stock_orders.reserve(doc)
    otro = Warehouse.objects.create(code="NUEVO", name="Nuevo", is_default=False)
    Warehouse.objects.filter(pk=wh.pk).update(is_default=False)
    Warehouse.objects.filter(pk=otro.pk).update(is_default=True)  # cambió el depósito por defecto
    assert stock_orders.release(doc)
    assert StockLevel.objects.get(variant=variant, warehouse=wh).reserved == 0
    assert not StockLevel.objects.filter(variant=variant, warehouse=otro).exists()


def test_consumir_descuenta_en_el_deposito_donde_se_reservo(owned, wh, variant):
    doc = make_order(Customer.objects.create(legal_name="C"), variant, qty=3, channel="tiendanube")
    stock_orders.reserve(doc)
    otro = Warehouse.objects.create(code="NUEVO", name="Nuevo", is_default=False)
    Warehouse.objects.filter(pk=wh.pk).update(is_default=False)
    Warehouse.objects.filter(pk=otro.pk).update(is_default=True)
    assert stock_orders.consume(doc)
    lv = StockLevel.objects.get(variant=variant, warehouse=wh)
    assert (lv.on_hand, lv.reserved) == (47, 0)
    assert not StockLevel.objects.filter(variant=variant, warehouse=otro, on_hand__lt=0).exists()


# ── 3. Devoluciones: no más que lo pedido menos lo ya recibido ───────────


def _receive_all(order, qty, user):
    ret = returns.create_expected(order, user=user)
    line = ret.lines.get()
    returns.receive(ret, [(line, D(qty), "resellable")], "", user=user)
    return ret


def test_no_se_recibe_mas_de_lo_pedido_entre_devoluciones(admin_user, customer, variant):
    order = make_order(customer, variant, qty=5)
    _receive_all(order, 3, admin_user)
    ret2 = returns.create_expected(order, user=admin_user)
    assert ret2.lines.get().quantity == 2  # solo lo que queda por devolver
    line = ret2.lines.get()
    with pytest.raises(returns.ReturnError, match="no se puede registrar más"):
        returns.validate_quantity(line, D(3))
    line.quantity = D(5)  # aunque la esperada diga más, el tope es lo que queda del pedido
    with pytest.raises(returns.ReturnError, match="solo quedan 2"):
        returns.receive(ret2, [(line, D(4), "resellable")], "", user=admin_user)


def test_pedido_ya_devuelto_completo_no_espera_otra_devolucion(admin_user, customer, variant):
    order = make_order(customer, variant, qty=2)
    _receive_all(order, 2, admin_user)
    with pytest.raises(returns.ReturnError, match="todas sus unidades"):
        returns.create_expected(order, user=admin_user)


# ── 4. Doble clic ────────────────────────────────────────────────────────


def test_formularios_deshabilitan_el_boton_al_enviar(admin_client):
    for name in ("sales:manual_create", "inventory:adjust", "inventory:transfer"):
        html = admin_client.get(reverse(name)).content.decode()
        assert "onsubmit=" in html and "disabled=true" in html, name


def test_pedido_manual_con_token_no_se_crea_dos_veces(admin_client, admin_user, customer, variant):
    html = admin_client.get(reverse("sales:manual_create")).content.decode()
    token = html.split('name="order_token" value="')[1].split('"')[0]
    data = {
        "customer_id": customer.pk, "variant_id": [variant.pk], "quantity": ["1"], "price": ["100"],
        "delivery": "pickup", "payment_method": "cash", "order_token": token,
    }  # fmt: skip
    before = SalesDocument.objects.count()
    first = admin_client.post(reverse("sales:manual_create"), data)
    assert first.status_code == 302 and SalesDocument.objects.count() == before + 1
    second = admin_client.post(reverse("sales:manual_create"), data)
    assert second.status_code == 302 and SalesDocument.objects.count() == before + 1


# ── 5. Medio de cobro válido ─────────────────────────────────────────────


def test_medio_de_cobro_invalido_da_error_claro(admin_client, admin_user, customer, variant):
    with pytest.raises(manual.ManualOrderError, match="medio de cobro"):
        manual_order(admin_user, customer, variant, payment_method="bitcoin")
    doc = manual_order(admin_user, customer, variant)
    with pytest.raises(manual.ManualOrderError, match="medio de cobro"):
        manual.update_payment(doc, paid=True, method="x" * 50, user=admin_user)
    resp = admin_client.post(reverse("sales:manual_edit", args=[doc.pk, "cobro"]), {"paid": "1", "payment_method": "zzz"})
    assert resp.status_code == 302
    assert not doc.payments.filter(status="confirmed").exists()


# ── 6. Topes ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("qty", "price"), [(1_000_000, 10), (1, 10**10), (999_999, 9_999_999_999), (10**30, 1)]
)
def test_manual_con_numeros_enormes_es_error_de_pedido(admin_user, customer, variant, qty, price):
    with pytest.raises(manual.ManualOrderError):
        manual.create_manual_order(
            customer=customer, lines=[manual.ManualLine(variant, D(qty), D(price))],
            delivery="pickup", user=admin_user,
        )  # fmt: skip
    assert not SalesDocument.objects.filter(channel__code="manual").exists()


def test_manual_numeros_enormes_por_la_pantalla_no_dan_500(admin_client, customer, variant):
    resp = admin_client.post(
        reverse("sales:manual_create"),
        {"customer_id": customer.pk, "variant_id": [variant.pk], "quantity": ["1e30"], "price": ["1"], "delivery": "pickup"},
    )
    assert resp.status_code == 400


def test_presupuesto_con_numeros_enormes_es_error_de_presupuesto(admin_user, customer):
    for qty, price in ((10**7, 5), (1, 10**10), (999_999, 9_999_999_999)):
        with pytest.raises(QuoteError):
            quotes.create_quote(
                customer=customer, user=admin_user,
                lines=[QuoteLineInput(quantity=D(qty), unit_price=D(price), description="x")],
            )  # fmt: skip


def test_remito_con_cantidad_enorme_es_error_de_remito(admin_user, customer):
    with pytest.raises(delivery.DeliveryNoteError):
        delivery.create_delivery_note(
            customer=customer, address="Calle 1", user=admin_user,
            lines=[delivery.NoteLineInput(quantity=D(10**9), description="x")],
        )  # fmt: skip


# ── 7. Presupuesto: cantidad mínima ──────────────────────────────────────


def test_presupuesto_exige_cantidad_minima(admin_user, customer):
    with pytest.raises(QuoteError, match="0,001"):
        quotes.create_quote(
            customer=customer, user=admin_user,
            lines=[QuoteLineInput(quantity=D("0.0001"), unit_price=D(1000), description="x")],
        )  # fmt: skip
    quotes.create_quote(
        customer=customer, user=admin_user,
        lines=[QuoteLineInput(quantity=D("0.001"), unit_price=D(100000), description="x")],
    )  # fmt: skip


# ── 8. Convertir presupuesto ─────────────────────────────────────────────


def _approved_quote(admin_user, customer):
    q = quotes.create_quote(
        customer=customer, user=admin_user,
        lines=[QuoteLineInput(quantity=D(2), unit_price=D(1000), description="Servicio")],
    )  # fmt: skip
    quotes.set_status(q, "approved", user=admin_user)
    return q


def test_convertir_rechaza_mayoristas(admin_user):
    mayorista = Customer.objects.create(legal_name="Mayorista SA", kind=Customer.Kind.WHOLESALE)
    q = _approved_quote(admin_user, mayorista)
    with pytest.raises(QuoteError, match="mayorista"):
        quotes.convert_to_order(q, user=admin_user)
    assert not SalesDocument.objects.filter(channel__code="manual").exists()


def test_convertir_limita_la_entrega_a_las_del_pedido_manual(admin_user, customer):
    q = _approved_quote(admin_user, customer)
    for bad in ("me_full", "envio_nube", "me_flex"):
        with pytest.raises(QuoteError, match="forma de entrega"):
            quotes.convert_to_order(q, user=admin_user, delivery=bad)
    assert quotes.convert_to_order(q, user=admin_user, delivery="carrier").pk


# ── 9. Cancelado después de despachado ───────────────────────────────────


def test_cancelado_tras_despachar_avisa_y_no_inventa_stock(owned, wh, variant):
    doc = make_order(Customer.objects.create(legal_name="C"), variant, qty=2, channel="tiendanube")
    stock_orders.reserve(doc)
    stock_orders.consume(doc)
    assert StockLevel.objects.get(variant=variant, warehouse=wh).on_hand == 48
    stock_orders.on_status_changed(SalesDocument, doc, old=states.DISPATCHED, new=states.CANCELLED)
    assert StockLevel.objects.get(variant=variant, warehouse=wh).on_hand == 48  # no se repuso solo
    alert = Alert.objects.get(dedupe_key=f"cancel-dispatched:{doc.pk}")
    assert "ya había salido" in alert.title
    stock_orders.on_status_changed(SalesDocument, doc, old=states.DISPATCHED, new=states.CANCELLED)
    assert Alert.objects.filter(dedupe_key=f"cancel-dispatched:{doc.pk}").count() == 1  # sin duplicar


# ── 10 y 11. Parámetros no numéricos ─────────────────────────────────────


@pytest.mark.parametrize("junk", ["abc", "²", "-1", "1e5", "9" * 40, " "])
def test_parametros_no_numericos_nunca_dan_500(admin_client, junk):
    for name, params in (
        ("sales:list", {"vendedor": junk}),
        ("quotes:list", {"vendedor": junk, "q": junk}),
        ("remitos:list", {"q": junk}),
        ("remitos:create", {"pedido": junk}),
        ("remitos:create", {"presupuesto": junk}),
        ("quotes:customer_search", {"q": junk}),
        ("quotes:product_search", {"q": "ab", "customer_id": junk}),
    ):
        try:
            url = reverse(name)
        except Exception:  # pragma: no cover - nombre que cambió
            continue
        assert admin_client.get(url, params).status_code in (200, 302, 404), (name, params)


@pytest.mark.parametrize("junk", ["abc", "²", "9" * 40])
def test_formularios_con_ids_basura_no_dan_500(admin_client, customer, junk):
    resp = admin_client.post(
        reverse("sales:manual_create"),
        {"customer_id": junk, "variant_id": [junk], "quantity": ["1"], "price": ["1"], "delivery": "pickup"},
    )
    assert resp.status_code == 400
    resp = admin_client.post(
        reverse("quotes:create"),
        {"customer_id": junk, "variant_id": [junk], "quantity": ["1"], "price": ["1"], "seller": junk},
    )
    assert resp.status_code == 400
    assert admin_client.post(reverse("sales:carriers"), {"op": "toggle", "id": junk}).status_code == 404
    assert admin_client.post(reverse("sales:dispatch"), {"action": "listo", "doc": [junk], "cash": [junk], f"tracking_{junk}": "x"}).status_code == 302


# ── 12. Remitos ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("packages", [0, 51, 10**6, "abc"])
def test_remito_bultos_de_1_a_50(admin_user, customer, packages):
    with pytest.raises(delivery.DeliveryNoteError):
        delivery.create_delivery_note(
            customer=customer, address="Calle 1", user=admin_user, packages=packages,
            lines=[delivery.NoteLineInput(quantity=D(1), description="x")],
        )  # fmt: skip
    assert not DeliveryNote.objects.exists()


@pytest.mark.parametrize("pos", [0, 100000, 10**9])
def test_remito_punto_de_venta_fuera_de_rango_no_da_dataerror(admin_user, customer, pos):
    with pytest.raises(delivery.DeliveryNoteError):
        delivery.create_delivery_note(
            customer=customer, address="Calle 1", user=admin_user, point_of_sale=pos,
            lines=[delivery.NoteLineInput(quantity=D(1), description="x")],
        )  # fmt: skip


def test_remito_no_se_emite_de_pedido_cancelado_ni_historico(admin_client, admin_user, customer, variant):
    cancelado = make_order(customer, variant, status=states.CANCELLED)
    historico = make_order(customer, variant)
    SalesDocument.objects.filter(pk=historico.pk).update(is_historical=True)
    for order in (cancelado, SalesDocument.objects.get(pk=historico.pk)):
        with pytest.raises(delivery.DeliveryNoteError, match="cancelado"):
            delivery.create_delivery_note(
                customer=customer, address="Calle 1", user=admin_user, order=order,
                lines=delivery.lines_from_order(order),
            )  # fmt: skip
        resp = admin_client.get(reverse("remitos:create"), {"pedido": order.pk})
        assert resp.status_code == 302


def test_remito_bultos_por_la_pantalla(admin_client, customer, variant):
    order = make_order(customer, variant, qty=2)
    ol = order.lines.get()
    resp = admin_client.post(
        reverse("remitos:create"),
        {"pedido": order.pk, "address": "Calle 1", "line": [f"o{ol.pk}"], f"qty_o{ol.pk}": "1", "packages": "99999"},
    )
    assert resp.status_code == 400 and not DeliveryNote.objects.exists()


# ── 13. Presupuesto convertido y cobrado: un solo cobro ──────────────────


def test_presupuesto_convertido_y_cobrado_reusa_el_pago(admin_user, customer):
    q = _approved_quote(admin_user, customer)
    doc = quotes.convert_to_order(q, user=admin_user)
    assert doc.payments.count() == 1
    manual.update_payment(doc, paid=True, method="transfer", user=admin_user)
    assert doc.payments.count() == 1
    payment = doc.payments.get()
    assert payment.status == Payment.Status.CONFIRMED and payment.method == "transfer"


# ── 15. El sistema no reabre un pedido cerrado ───────────────────────────


def test_sistema_no_saca_un_pedido_de_estado_final(customer, variant):
    doc = make_order(customer, variant, status=states.DELIVERED)
    assert states.change_status(doc, states.CANCELLED, system=True, reason="canal") is False
    doc.refresh_from_db()
    assert doc.status == states.DELIVERED


# ── 17. Transferencias: orden de bloqueo ─────────────────────────────────


def test_transferencia_bloquea_en_orden_de_deposito_y_variante(owned, admin_user, wh, django_assert_max_num_queries):
    otro = Warehouse.objects.create(code="L2", name="Local 2")
    variants = []
    for sku in ("Z-1", "A-1", "M-1"):
        v = Variant.objects.create(product=Product.objects.create(name=sku), sku=sku)
        services.apply_sync_level(v, wh, 10)
        variants.append(v)
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as ctx:
        documents.transfer(
            origin=wh, destination=otro, user=admin_user,
            lines=[Line(v, D(1)) for v in reversed(variants)],
        )  # fmt: skip
    locks = [q["sql"] for q in ctx.captured_queries if "FOR UPDATE" in q["sql"] and "inventory_stocklevel" in q["sql"]]
    assert locks and "ORDER BY" in locks[0] and "warehouse_id" in locks[0].split("ORDER BY")[1]


# ── 18. Depósitos ────────────────────────────────────────────────────────


def test_no_se_puede_poner_por_defecto_un_deposito_inactivo(admin_client, wh):
    inactivo = Warehouse.objects.create(code="OFF", name="Apagado", is_active=False)
    resp = admin_client.post(
        reverse("inventory:warehouse_edit", args=[inactivo.pk]),
        {"code": "OFF", "name": "Apagado", "is_default": "on"},
    )
    assert resp.status_code == 200  # vuelve al formulario con el error
    inactivo.refresh_from_db()
    assert not inactivo.is_default and Warehouse.objects.get(is_default=True).pk == wh.pk


# ── 19. CSV de inventario ────────────────────────────────────────────────


def test_csv_con_demasiadas_filas_o_tamano_es_stockerror():
    with pytest.raises(StockError, match="demasiadas filas"):
        documents.parse_csv("\n".join(f"SKU{i};1" for i in range(documents.MAX_CSV_ROWS + 5)), kind="adjust")
    with pytest.raises(StockError, match="demasiado grande"):
        documents.parse_csv("x" * (documents.MAX_CSV_BYTES + 1), kind="adjust")
    with pytest.raises(StockError):
        documents.parse_csv("a;1\x00", kind="adjust")


def test_csv_con_cantidad_enorme_marca_la_fila(variant):
    rows = documents.parse_csv(f"{variant.sku};1e30\n", kind="adjust")
    assert rows[0].error and "demasiado grande" in rows[0].error


def test_csv_subido_muy_grande_se_rechaza_en_el_formulario(owned, admin_client, wh):
    big = SimpleUploadedFile("s.csv", b"a;1\n" * 400_000)
    resp = admin_client.post(
        reverse("inventory:adjust"), {"warehouse": wh.pk, "mode": "replace", "csv_file": big, "apply": "1"}
    )
    assert resp.status_code == 200 and "demasiado grande" in resp.content.decode()


# ── 20. CSV exportados sin fórmulas ──────────────────────────────────────


def test_exportaciones_no_ejecutan_formulas(admin_client, admin_user):
    evil = Customer.objects.create(legal_name="=HYPERLINK(\"http://x\")")
    quotes.create_quote(
        customer=evil, user=admin_user,
        lines=[QuoteLineInput(quantity=D(1), unit_price=D(10), description="x")],
    )  # fmt: skip
    body = admin_client.get(reverse("quotes:list"), {"exportar": "csv"}).content.decode()
    assert "'=HYPERLINK" in body and ";=HYPERLINK" not in body
    delivery.create_delivery_note(
        customer=evil, address="+cmd|calc", user=admin_user,
        lines=[delivery.NoteLineInput(quantity=D(1), description="x")],
    )  # fmt: skip
    body = admin_client.get(reverse("remitos:list"), {"exportar": "csv"}).content.decode()
    assert "'=HYPERLINK" in body and "'+cmd" in body


# ── 21. No reenviar presupuestos cerrados ────────────────────────────────


@pytest.mark.parametrize("status", [Quote.Status.REJECTED, Quote.Status.CONVERTED])
def test_no_se_envia_un_presupuesto_rechazado_o_convertido(admin_user, customer, status):
    q = quotes.create_quote(
        customer=customer, user=admin_user,
        lines=[QuoteLineInput(quantity=D(1), unit_price=D(10), description="x")],
    )  # fmt: skip
    Quote.objects.filter(pk=q.pk).update(status=status)
    with pytest.raises(QuoteError, match="no se envía"):
        quotes.send_by_email(Quote.objects.get(pk=q.pk), user=admin_user)


# ── 22. Seguimiento ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "ftp://x.com/a", "data:text/html,x", "https://x.com/" + "a" * 400, "//x.com"]
)
def test_enlace_de_seguimiento_solo_http_o_https(admin_user, customer, variant, url):
    doc = make_order(customer, variant, status=states.READY)
    with pytest.raises(states.TransitionNotAllowed, match="enlace de seguimiento"):
        states.change_status(doc, states.DISPATCHED, user=admin_user, tracking_url=url)
    with pytest.raises(states.TransitionNotAllowed, match="demasiado largo"):
        states.change_status(doc, states.DISPATCHED, user=admin_user, tracking_code="9" * 101)
    doc.refresh_from_db()
    assert doc.status == states.READY


def test_enlace_de_seguimiento_valido_pasa(admin_user, customer, variant):
    doc = make_order(customer, variant, status=states.READY, method="pickup")
    assert states._valid_tracking_url("https://correo.example.com/seguir?c=1")
    assert states.change_status(doc, states.READY_FOR_PICKUP, user=admin_user, tracking_url="http://a.com/x")


# ── 24. mark_adjusted sin datos de recepción ─────────────────────────────


def test_marcar_ajustada_una_devolucion_sin_datos_no_da_500(admin_client, customer, variant):
    order = make_order(customer, variant)
    huerfana = SalesDocument.objects.create(
        doc_type="return", channel=order.channel, customer=customer, status="expected",
        issued_at=timezone.now(), related_document=order,
    )  # fmt: skip
    assert not ReturnInfo.objects.filter(document=huerfana).exists()
    resp = admin_client.post(reverse("sales:return_adjusted", args=[huerfana.pk]))
    assert resp.status_code == 302


# ── 25. Permiso para cancelar ────────────────────────────────────────────


def test_mensaje_claro_si_falta_permiso_para_cancelar(make_user, customer, variant):
    from apps.accounts.roles import DEPOSITO

    user = make_user("dep@t.local", DEPOSITO)
    assert user.has_perm("sales.change_order_status") and not user.has_perm("sales.cancel_manual_order")
    doc = make_order(customer, variant)
    with pytest.raises(states.TransitionNotAllowed, match="permiso para cancelar"):
        states.change_status(doc, states.CANCELLED, user=user)
    with pytest.raises(states.TransitionNotAllowed, match="No se puede pasar"):
        states.change_status(doc, states.DELIVERED, user=user)  # otros saltos siguen con su mensaje
