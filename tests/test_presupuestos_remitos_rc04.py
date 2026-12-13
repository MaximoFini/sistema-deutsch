"""RC-04 (DDEV-102): presupuestos y remitos.

Los números son los de docs/contabilium/02-circuito-comercial.md (5.3, 12.1 y 12.2).
"""

import threading
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core import mail as django_mail
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.accounts.roles import DEPOSITO, VENDEDOR, VENTAS
from apps.audit.models import AuditLog
from apps.catalog.models import Product, Variant
from apps.customers.models import Address, Customer
from apps.inventory import services as stock
from apps.inventory.models import StockLevel, StockMovement
from apps.sales import delivery, quotes
from apps.sales.delivery import DeliveryNoteError, NoteLineInput
from apps.sales.models import DeliveryNote, DocumentCounter, Quote, SalesDocument, Shipment
from apps.sales.numbering import next_counter
from apps.sales.pdf import delivery_note_pdf, quote_pdf
from apps.sales.quotes import QuoteError, QuoteLineInput
from apps.wholesale import mail
from apps.wholesale.models import OutboundEmail

pytestmark = pytest.mark.django_db


@pytest.fixture
def customer():
    c = Customer.objects.create(legal_name="Club Náutico", email="club@example.com", tax_id="30711111113")
    Address.objects.create(
        customer=c,
        kind="shipping",
        street="Av. Libertador",
        number="100",
        city="CABA",
        province="Buenos Aires",
    )
    return c


@pytest.fixture
def variant():
    v = Variant.objects.create(product=Product.objects.create(name="Malla"), sku="MAL-1")
    stock.apply_sync_level(v, stock.default_warehouse(), 10)
    return v


def line(qty=3, price="10000", disc="10", vat="21", variant=None, desc="Malla entera"):
    return QuoteLineInput(
        quantity=D(qty),
        unit_price=D(price),
        discount_pct=D(disc),
        vat_rate=D(vat),
        variant=variant,
        description=desc,
    )


def make_quote(admin_user, customer, lines=None, **kwargs):
    return quotes.create_quote(
        customer=customer, lines=[line()] if lines is None else lines, user=admin_user, **kwargs
    )


# ── Totales (5.3) ───────────────────────────────────────────────────────────


def test_totales_del_ejemplo_de_la_documentacion(admin_user, customer):
    # 3 × 10.000 con 10 % de bonificación → neto 27.000, IVA 5.670, total 32.670
    q = make_quote(admin_user, customer)
    assert (q.taxed_net, q.vat_total, q.total) == (D("27000.00"), D("5670.00"), D("32670.00"))


def test_dos_lineas_con_gravado_y_exento(admin_user, customer):
    q = make_quote(
        admin_user, customer, [line(), line(qty=1, price="500", disc="0", vat="0", desc="Servicio")]
    )
    assert q.taxed_net == D("27000.00") and q.untaxed_net == D("500.00")
    assert q.vat_total == D("5670.00") and q.total == D("33170.00")


def test_el_iva_se_redondea_por_linea_al_centavo(admin_user, customer):
    q = make_quote(admin_user, customer, [line(qty=1, price="0.05", disc="0", vat="10.5")])
    assert q.vat_total == D("0.01")  # 0,00525 → 0,01


@pytest.mark.parametrize(
    "bad",
    [
        {"qty": 0},
        {"price": "0"},
        {"disc": "101"},
        {"vat": "7"},
    ],
)
def test_lineas_invalidas_no_se_guardan(admin_user, customer, bad):
    with pytest.raises(QuoteError):
        make_quote(admin_user, customer, [line(**bad)])
    assert Quote.objects.count() == 0


def test_sin_cliente_o_sin_lineas_no_se_guarda_y_dice_el_motivo(admin_user, customer):
    with pytest.raises(QuoteError, match="cliente"):
        quotes.create_quote(customer=None, lines=[line()], user=admin_user)
    with pytest.raises(QuoteError, match="al menos una"):
        make_quote(admin_user, customer, [])


def test_total_cero_no_se_guarda(admin_user, customer):
    with pytest.raises(QuoteError, match="mayor a 0"):
        make_quote(admin_user, customer, [line(price="0")])


def test_la_validez_por_defecto_es_30_dias_y_no_puede_ser_anterior(admin_user, customer):
    q = make_quote(admin_user, customer)
    assert q.valid_until == q.issued_on + timedelta(days=30)
    with pytest.raises(QuoteError, match="validez"):
        make_quote(admin_user, customer, valid_until=q.issued_on - timedelta(days=1))


def test_numeracion_correlativa(admin_user, customer):
    a, b = make_quote(admin_user, customer), make_quote(admin_user, customer)
    assert b.number == a.number + 1 and a.number == 1


# ── Estados ─────────────────────────────────────────────────────────────────


def test_transiciones_validas_e_invalidas(admin_user, customer):
    q = make_quote(admin_user, customer)
    quotes.set_status(q, "sent", user=admin_user)
    quotes.set_status(q, "approved", user=admin_user)
    q.refresh_from_db()
    assert q.status == "approved" and q.sent_at
    with pytest.raises(QuoteError):
        quotes.set_status(q, "rejected", user=admin_user)  # aprobado no pasa a rechazado


def test_un_borrador_puede_aprobarse_pero_no_rechazarse_sin_enviar(admin_user, customer):
    q = make_quote(admin_user, customer)
    with pytest.raises(QuoteError):
        quotes.set_status(q, "rejected", user=admin_user)
    quotes.set_status(q, "approved", user=admin_user)


def test_vencido_se_calcula_y_no_se_puede_aprobar_ni_convertir(admin_user, customer):
    q = make_quote(admin_user, customer)
    Quote.objects.filter(pk=q.pk).update(valid_until=timezone.localdate() - timedelta(days=1))
    q.refresh_from_db()
    assert q.is_expired() and q.display_status == "Vencido"
    with pytest.raises(QuoteError, match="vencido"):
        quotes.set_status(q, "approved", user=admin_user)
    Quote.objects.filter(pk=q.pk).update(status="approved")
    q.refresh_from_db()
    with pytest.raises(QuoteError, match="vencido"):
        quotes.convert_to_order(q, user=admin_user)


def test_solo_se_edita_un_borrador(admin_user, customer):
    q = make_quote(admin_user, customer)
    quotes.update_quote(
        q,
        customer=customer,
        lines=[line(qty=1)],
        user=admin_user,
        issued_on=q.issued_on,
        valid_until=q.valid_until,
    )
    q.refresh_from_db()
    assert q.total == D("10890.00")
    quotes.set_status(q, "sent", user=admin_user)
    with pytest.raises(QuoteError, match="borrador"):
        quotes.update_quote(
            q,
            customer=customer,
            lines=[line()],
            user=admin_user,
            issued_on=q.issued_on,
            valid_until=q.valid_until,
        )


def test_duplicar_crea_un_borrador_nuevo_con_las_mismas_lineas(admin_user, customer):
    q = make_quote(admin_user, customer)
    quotes.set_status(q, "approved", user=admin_user)
    copy = quotes.duplicate(q, user=admin_user)
    assert (
        copy.pk != q.pk and copy.status == "draft" and copy.total == q.total and copy.number == q.number + 1
    )


# ── Conversión a pedido ─────────────────────────────────────────────────────


def approved_quote(admin_user, customer, variant):
    q = make_quote(
        admin_user, customer, [line(variant=variant), line(qty=2, price="500", disc="0", desc="Flete")]
    )
    quotes.set_status(q, "approved", user=admin_user)
    return q


def test_un_presupuesto_no_reserva_ni_mueve_stock(admin_user, customer, variant):
    before = StockMovement.objects.count()
    q = approved_quote(admin_user, customer, variant)
    level = StockLevel.objects.get(variant=variant)
    assert level.reserved == 0 and StockMovement.objects.count() == before
    q.refresh_from_db()
    assert q.status == "approved"


def test_convertir_crea_el_pedido_con_las_mismas_lineas_y_totales(admin_user, customer, variant):
    q = approved_quote(admin_user, customer, variant)
    order = quotes.convert_to_order(q, user=admin_user)
    q.refresh_from_db()
    assert q.status == "converted" and q.converted_order == order and order.source_quotes.get() == q
    assert order.doc_type == "order" and order.customer == customer and order.lines.count() == 2
    assert order.total == q.total  # exacto al centavo, con IVA incluido en los precios del pedido
    assert order.shipments.get().method == Shipment.Method.PICKUP
    assert AuditLog.objects.filter(action="quote.converted").exists()


def test_convertir_el_pedido_reserva_el_stock_recien_ahora(
    admin_user, customer, variant, django_capture_on_commit_callbacks
):
    from apps.core import sources
    from apps.core.models import DataSource

    sources.set_source("stock", DataSource.Source.SYSTEM)
    q = approved_quote(admin_user, customer, variant)
    with django_capture_on_commit_callbacks(execute=True):
        quotes.convert_to_order(q, user=admin_user)
    assert StockLevel.objects.get(variant=variant).reserved == 3


def test_convertir_dos_veces_da_error_y_no_duplica_el_pedido(admin_user, customer, variant):
    q = approved_quote(admin_user, customer, variant)
    quotes.convert_to_order(q, user=admin_user)
    with pytest.raises(QuoteError, match="ya se convirtió"):
        quotes.convert_to_order(q, user=admin_user)
    assert SalesDocument.objects.filter(doc_type="order").count() == 1


def test_solo_se_convierte_un_aprobado(admin_user, customer):
    q = make_quote(admin_user, customer)
    with pytest.raises(QuoteError, match="aprobado"):
        quotes.convert_to_order(q, user=admin_user)


# ── Email con PDF ───────────────────────────────────────────────────────────


def test_enviar_deja_el_email_en_la_cola_con_el_pdf_adjunto_y_marca_enviado(admin_user, customer):
    q = make_quote(admin_user, customer)
    email = quotes.send_by_email(q, user=admin_user)
    q.refresh_from_db()
    assert q.status == "sent" and q.sent_at
    assert email.to == "club@example.com" and email.template_code == "quote_sent"
    assert email.attachment_name == f"presupuesto-{q.number:08d}.pdf"
    assert bytes(email.attachment_data).startswith(b"%PDF")
    assert f"{q.number:08d}" in email.subject


def test_el_email_sale_con_el_adjunto(admin_user, customer, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    q = make_quote(admin_user, customer)
    email = quotes.send_by_email(q, user=admin_user)
    assert mail.send(OutboundEmail.objects.get(pk=email.pk))
    sent = django_mail.outbox[0]
    assert sent.attachments[0][0].endswith(".pdf") and sent.attachments[0][2] == "application/pdf"


def test_enviar_sin_email_del_cliente_dice_el_motivo(admin_user):
    c = Customer.objects.create(legal_name="Sin mail")
    q = make_quote(admin_user, c)
    with pytest.raises(QuoteError, match="email"):
        quotes.send_by_email(q, user=admin_user)
    q.refresh_from_db()
    assert q.status == "draft"


def test_el_pdf_del_presupuesto_se_genera(admin_user, customer):
    assert quote_pdf(make_quote(admin_user, customer)).startswith(b"%PDF")


# ── Permisos ────────────────────────────────────────────────────────────────


def test_permisos_por_rol(make_user, customer):
    ventas, vendedor, deposito = (
        make_user("v@t.local", VENTAS),
        make_user("vd@t.local", VENDEDOR),
        make_user("d@t.local", DEPOSITO),
    )
    assert ventas.has_perm("sales.approve_quote") and not ventas.has_perm("sales.void_deliverynote")
    assert vendedor.has_perm("sales.add_quote") and not vendedor.has_perm("sales.approve_quote")
    assert deposito.has_perm("sales.add_deliverynote") and not deposito.has_perm("sales.view_quote")
    with pytest.raises(PermissionDenied):
        quotes.create_quote(customer=customer, lines=[line()], user=deposito)
    q = quotes.create_quote(customer=customer, lines=[line()], user=vendedor)
    with pytest.raises(PermissionDenied):
        quotes.set_status(q, "approved", user=vendedor)


# ── Remitos ─────────────────────────────────────────────────────────────────


def make_order(customer, variant, qty=5, address=None):
    doc = SalesDocument.objects.create(
        doc_type="order",
        channel=__import__("apps.integrations.models", fromlist=["Channel"]).Channel.objects.get(
            code="manual"
        ),
        customer=customer,
        status="new",
        issued_at=timezone.now(),
    )
    from apps.sales.models import SalesLine

    SalesLine.objects.create(
        document=doc, variant=variant, sku_snapshot=variant.sku, description_snapshot="Malla (M)",
        quantity=D(qty), unit_price=D(1000),
    )  # fmt: skip
    Shipment.objects.create(document=doc, method="carrier", status="pending", address=address)
    return doc


def test_remito_desde_pedido_copia_cliente_domicilio_y_lineas(admin_user, customer, variant):
    order = make_order(
        customer, variant, address={"address": "Calle Falsa", "number": "123", "city": "Rosario"}
    )
    assert "Calle Falsa" in delivery.suggested_address(customer, order)
    note = delivery.create_delivery_note(
        customer=customer, address=delivery.suggested_address(customer, order),
        lines=delivery.lines_from_order(order), user=admin_user, order=order,
    )  # fmt: skip
    assert note.customer == customer and note.order == order
    assert note.lines.get().quantity == 5 and note.lines.get().description == "Malla (M)"
    assert note.full_number == "X 0001-00000001"


def test_sin_domicilio_o_sin_lineas_no_se_guarda(admin_user, customer, variant):
    order = make_order(customer, variant)
    with pytest.raises(DeliveryNoteError, match="domicilio"):
        delivery.create_delivery_note(
            customer=customer, address=" ", lines=delivery.lines_from_order(order), user=admin_user
        )
    with pytest.raises(DeliveryNoteError, match="al menos una línea"):
        delivery.create_delivery_note(customer=customer, address="Calle 1", lines=[], user=admin_user)
    assert DeliveryNote.objects.count() == 0


def test_entregas_parciales_y_tope_de_lo_pendiente(admin_user, customer, variant):
    order = make_order(customer, variant, qty=5)
    ol = order.lines.get()
    delivery.create_delivery_note(
        customer=customer, address="Calle 1", user=admin_user, order=order,
        lines=[NoteLineInput(quantity=D(2), order_line=ol, description="Malla")],
    )  # fmt: skip
    assert [(p) for _, p in delivery.pending_lines(order)] == [D(3)]
    with pytest.raises(DeliveryNoteError, match="solo quedan 3"):
        delivery.create_delivery_note(
            customer=customer, address="Calle 1", user=admin_user, order=order,
            lines=[NoteLineInput(quantity=D(4), order_line=ol, description="Malla")],
        )  # fmt: skip
    delivery.create_delivery_note(
        customer=customer,
        address="Calle 1",
        user=admin_user,
        order=order,
        lines=delivery.lines_from_order(order),
    )
    assert delivery.pending_lines(order) == []


def test_anular_libera_lo_remitido_y_no_reutiliza_el_numero(admin_user, customer, variant):
    order = make_order(customer, variant, qty=2)
    n1 = delivery.create_delivery_note(
        customer=customer,
        address="Calle 1",
        user=admin_user,
        order=order,
        lines=delivery.lines_from_order(order),
    )
    delivery.void(n1, user=admin_user)
    assert [p for _, p in delivery.pending_lines(order)] == [D(2)]
    n2 = delivery.create_delivery_note(
        customer=customer,
        address="Calle 1",
        user=admin_user,
        order=order,
        lines=delivery.lines_from_order(order),
    )
    assert n2.number == n1.number + 1
    with pytest.raises(DeliveryNoteError, match="anulado"):
        delivery.update_header(n1, user=admin_user, address="Otra")


def test_remito_desde_presupuesto(admin_user, customer, variant):
    q = approved_quote(admin_user, customer, variant)
    note = delivery.create_delivery_note(
        customer=customer, address="Calle 1", user=admin_user, quote=q, lines=delivery.lines_from_quote(q)
    )
    assert note.quote == q and note.lines.count() == 2


def test_el_remito_no_mueve_stock(admin_user, customer, variant):
    order = make_order(customer, variant)
    before = (StockMovement.objects.count(), StockLevel.objects.get(variant=variant).on_hand)
    delivery.create_delivery_note(
        customer=customer,
        address="Calle 1",
        user=admin_user,
        order=order,
        lines=delivery.lines_from_order(order),
    )
    assert (StockMovement.objects.count(), StockLevel.objects.get(variant=variant).on_hand) == before


def test_numeracion_independiente_por_punto_de_venta(admin_user, customer, variant):
    order = make_order(customer, variant, qty=9)
    kw = dict(customer=customer, address="Calle 1", user=admin_user, order=order)
    a = delivery.create_delivery_note(
        lines=[NoteLineInput(quantity=D(1), order_line=order.lines.get())], point_of_sale=1, **kw
    )
    b = delivery.create_delivery_note(
        lines=[NoteLineInput(quantity=D(1), order_line=order.lines.get())], point_of_sale=2, **kw
    )
    c = delivery.create_delivery_note(
        lines=[NoteLineInput(quantity=D(1), order_line=order.lines.get())], point_of_sale=1, **kw
    )
    assert (a.number, b.number, c.number) == (1, 1, 2)


def test_el_numero_no_se_repite_con_pedidos_en_paralelo():
    """Ocho hilos con conexión propia piden número a la vez: salen del 1 al 8, sin repetidos.

    Los hilos confirman en la base real, por eso la clave es propia del test y se borra al final desde
    otra conexión (el test no usa `transaction=True` porque vaciaría los datos iniciales de la base).
    """
    key = "remito-test-concurrencia"
    results, errors = [], []

    def worker():
        try:
            results.append(next_counter(key))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    def cleanup():
        try:
            DocumentCounter.objects.filter(key=key).delete()
        finally:
            connection.close()

    try:
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        cleaner = threading.Thread(target=cleanup)
        cleaner.start()
        cleaner.join()
    assert not errors and sorted(results) == list(range(1, 9))


def test_el_pdf_del_remito_no_muestra_precios_y_trae_dos_hojas(admin_user, customer, variant):
    order = make_order(customer, variant)
    note = delivery.create_delivery_note(
        customer=customer,
        address="Calle 1",
        user=admin_user,
        order=order,
        lines=delivery.lines_from_order(order),
    )
    data = delivery_note_pdf(note)
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") >= 2
    import re
    import zlib

    text = b""
    for chunk in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            text += zlib.decompress(chunk)
        except zlib.error:
            text += chunk
    assert b"$" not in text and b"Precio" not in text


# ── Pantallas ───────────────────────────────────────────────────────────────


def test_las_pantallas_cargan_para_el_administrador(admin_client, admin_user, customer, variant):
    q = approved_quote(admin_user, customer, variant)
    order = make_order(customer, variant)
    note = delivery.create_delivery_note(
        customer=customer,
        address="Calle 1",
        user=admin_user,
        order=order,
        lines=delivery.lines_from_order(order),
    )
    for url in (
        reverse("quotes:list"), reverse("quotes:create"), reverse("quotes:detail", args=[q.pk]),
        reverse("quotes:pdf", args=[q.pk]), reverse("remitos:list"), reverse("remitos:detail", args=[note.pk]),
        reverse("remitos:pdf", args=[note.pk]), reverse("sales:detail", args=[order.pk]),
        f"{reverse('remitos:create')}?presupuesto={q.pk}",
        f"{reverse('quotes:product_search')}?q=MAL&customer_id={customer.pk}",
        f"{reverse('quotes:customer_search')}?q=Club",
    ):  # fmt: skip
        assert admin_client.get(url).status_code == 200, url


def test_editar_en_borrador_carga_las_lineas(admin_client, admin_user, customer):
    q = make_quote(admin_user, customer)
    response = admin_client.get(reverse("quotes:edit", args=[q.pk]))
    assert response.status_code == 200 and b"Malla entera" in response.content


def test_crear_un_presupuesto_desde_el_formulario(admin_client, customer, variant):
    response = admin_client.post(
        reverse("quotes:create"),
        {
            "customer_id": customer.pk, "title": "Equipo", "issued_on": "", "valid_until": "",
            "variant_id": [variant.pk, ""], "description": ["Malla (M)", "Flete"],
            "quantity": ["3", "1"], "price": ["10000", "500"], "discount": ["10", "0"], "vat": ["21", "21"],
        },
    )  # fmt: skip
    q = Quote.objects.get()
    assert response.status_code == 302 and q.lines.count() == 2 and q.total == D("33275.00")


def test_un_error_del_formulario_conserva_lo_cargado(admin_client, customer):
    response = admin_client.post(
        reverse("quotes:create"),
        {"customer_id": customer.pk, "description": ["Algo"], "quantity": ["1"], "price": ["0"], "discount": ["0"], "vat": ["21"], "variant_id": [""]},
    )  # fmt: skip
    assert response.status_code == 400 and b"Algo" in response.content and Quote.objects.count() == 0


def test_filtros_y_exportacion_del_listado(admin_client, admin_user, customer):
    make_quote(admin_user, customer)
    other = Customer.objects.create(legal_name="Otro SA", email="o@e.com")
    q2 = make_quote(admin_user, other)
    Quote.objects.filter(pk=q2.pk).update(valid_until=timezone.localdate() - timedelta(days=1))
    url = reverse("quotes:list")
    assert b"Otro SA" not in admin_client.get(url, {"q": "Club"}).content
    assert b"Otro SA" in admin_client.get(url, {"estado": "expired"}).content
    assert b"Club" not in admin_client.get(url, {"estado": "expired"}).content
    csv = admin_client.get(url, {"exportar": "csv"})
    assert csv["Content-Type"].startswith("text/csv") and b"Otro SA" in csv.content


def test_acciones_de_la_ficha_por_post(admin_client, admin_user, customer, variant):
    q = approved_quote(admin_user, customer, variant)
    response = admin_client.post(reverse("quotes:action", args=[q.pk, "convertir"]), {"delivery": "pickup"})
    assert response.status_code == 302 and response.url.startswith("/pedidos/")
    again = admin_client.post(reverse("quotes:action", args=[q.pk, "convertir"]), follow=True)
    assert "ya se convirtió" in again.content.decode()
    assert admin_client.post(reverse("quotes:action", args=[q.pk, "inexistente"])).status_code == 404


def test_emitir_remito_desde_el_formulario_y_anularlo(admin_client, customer, variant):
    order = make_order(customer, variant, qty=4)
    ol = order.lines.get()
    response = admin_client.post(
        reverse("remitos:create"),
        {
            "pedido": order.pk, "address": "Calle 1", "point_of_sale": "1", "packages": "2", "line": [f"o{ol.pk}"],
            f"qty_o{ol.pk}": "3",
        },
    )  # fmt: skip
    note = DeliveryNote.objects.get()
    assert response.status_code == 302 and note.lines.get().quantity == 3 and note.packages == 2
    assert b"Remito" in admin_client.get(reverse("remitos:detail", args=[note.pk])).content
    admin_client.post(reverse("remitos:void", args=[note.pk]))
    note.refresh_from_db()
    assert note.voided_at


def test_remito_sin_domicilio_muestra_el_error_y_no_se_crea(admin_client, customer, variant):
    order = make_order(customer, variant)
    ol = order.lines.get()
    response = admin_client.post(
        reverse("remitos:create"),
        {"pedido": order.pk, "address": "", "line": [f"o{ol.pk}"], f"qty_o{ol.pk}": "1"},
    )
    assert response.status_code == 400 and DeliveryNote.objects.count() == 0


def test_el_vendedor_no_puede_anular_ni_convertir(client, make_user, customer):
    vendedor = make_user("vend@t.local", VENDEDOR)
    client.force_login(vendedor)
    note_user = make_user("adm@t.local", "Administrador")
    q = make_quote(note_user, customer)
    assert client.get(reverse("quotes:list")).status_code == 200
    assert client.get(reverse("remitos:create"), {"pedido": 1}).status_code == 403
    client.post(reverse("quotes:action", args=[q.pk, "estado"]), {"to": "approved"})
    q.refresh_from_db()
    assert q.status == "draft"


def test_la_navegacion_muestra_presupuestos_y_remitos(admin_client):
    html = admin_client.get(reverse("sales:list")).content.decode()
    assert "Presupuestos" in html and "Remitos" in html


def test_la_auditoria_registra_el_ciclo(admin_user, customer):
    q = make_quote(admin_user, customer)
    quotes.set_status(q, "approved", user=admin_user)
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"quote.created", "quote.status_changed"} <= actions
