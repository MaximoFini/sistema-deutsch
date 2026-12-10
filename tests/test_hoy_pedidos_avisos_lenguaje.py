"""M10-06 a M10-09: lenguaje (DDEV-76), inicio «Hoy» (DDEV-77), pedidos (DDEV-79) y avisos (DDEV-82)."""

import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import UserPreference
from apps.accounts.roles import ADMIN, DEPOSITO, VENDEDOR, VENTAS
from apps.alerts import services as alerts
from apps.alerts.models import Alert, AlertReceipt, AlertType
from apps.core import errors, home, navigation
from apps.fulfillment import batches
from apps.integrations.models import Channel
from apps.sales import queues, states
from apps.sales.models import Payment, SalesDocument, Shipment
from apps.sales.templatetags.orders import deadline_cell

pytestmark = pytest.mark.django_db
ROOT = Path(settings.BASE_DIR)


def make_order(
    channel="manual",
    status=states.NEW,
    total=Decimal("1000"),
    paid=True,
    deadline=None,
    method=Shipment.Method.CARRIER,
    ref="",
    **extra,
):
    doc = SalesDocument.objects.create(
        channel=Channel.objects.get(code=channel),
        status=status,
        issued_at=timezone.now(),
        total=total,
        channel_reference=ref or f"{channel}-{SalesDocument.objects.count() + 1}",
        **extra,
    )
    Shipment.objects.create(document=doc, method=method, dispatch_deadline=deadline)
    if paid:
        Payment.objects.create(document=doc, method="cash", amount=total, status=Payment.Status.CONFIRMED)
    return doc


def login(client, user):
    client.force_login(user)
    return client


def card(response, key):
    return next((c for c in response.context["home"].cards if c.key == key), None)


# ── DDEV-77 · Inicio «Hoy» ────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("role", "expected", "absent"),
    [
        (DEPOSITO, {"dispatch_today", "prepare", "batches", "ready", "returns"}, {"questions", "to_approve"}),
        (VENTAS, {"claims", "questions", "threads", "unpaid", "new_orders"}, {"prepare", "to_approve"}),
        (VENDEDOR, {"my_wholesale", "questions", "threads"}, {"prepare", "claims", "to_approve"}),
        (ADMIN, {"to_approve", "payments", "shortages", "critical_alerts", "yesterday"}, {"prepare"}),
    ],
)
def test_each_role_sees_only_its_cards(client, users_by_role, role, expected, absent):
    response = login(client, users_by_role[role]).get(reverse("core:home"))
    assert response.status_code == 200
    keys = {c.key for c in response.context["home"].cards}
    assert expected <= keys and not (absent & keys)
    assert 3 <= len(keys) <= 6


def test_home_numbers_match_the_lists_they_link_to(client, users_by_role):
    now = timezone.now()
    make_order(deadline=now - timedelta(hours=3), ref="vencido")
    make_order(deadline=now + timedelta(minutes=30), ref="hoy")
    make_order(deadline=now + timedelta(days=3), ref="lejos")
    make_order(paid=False, deadline=None, ref="sin-cobrar")
    make_order(status=states.DISPATCHED, deadline=now - timedelta(days=2), ref="ya-salio")  # no cuenta
    admin = users_by_role[ADMIN]
    login(client, admin)
    ctx = client.get(reverse("core:home")).context["home"]
    by_key = {c.key: c for c in ctx.cards}
    deposito = home.home_for(users_by_role[DEPOSITO])
    dispatch_today = next(c for c in deposito.cards if c.key == "dispatch_today")
    prepare = next(c for c in deposito.cards if c.key == "prepare")
    unpaid = home.card_unpaid(admin, now)
    for c in (dispatch_today, unpaid):
        assert client.get(c.url).context["paginator"].count == c.count, c.key
    assert dispatch_today.count == 2  # el vencido y el de hoy (el de pasado mañana y el despachado, no)
    assert prepare.count == batches.preparable_orders().count() == 4
    assert "yesterday" in by_key


def test_red_only_when_something_is_overdue(client, users_by_role):
    now = timezone.now()
    dep = users_by_role[DEPOSITO]
    make_order(deadline=now + timedelta(hours=1))
    assert home.card_dispatch_today(dep, now).tone == home.NEUTRAL
    make_order(deadline=now - timedelta(minutes=5))
    late = home.card_dispatch_today(dep, now)
    assert late.tone == home.CRITICAL and "vencido" in late.hint
    # Los contadores de trabajo son neutros aunque haya muchos.
    for _ in range(3):
        make_order()
    assert home.card_prepare(dep, now).tone == home.NEUTRAL
    html = login(client, users_by_role[DEPOSITO]).get(reverse("core:home")).content.decode()
    assert "ui-hoy__card--critical" in html and "Vencido" in html


def test_empty_state_says_what_happens_and_the_last_dispatch(client, users_by_role):
    response = login(client, users_by_role[DEPOSITO]).get(reverse("core:home"))
    assert card(response, "prepare").empty.startswith("No hay pedidos para preparar.")
    assert response.context["home"].all_clear and "Todo al día" in response.content.decode()
    done = make_order(status=states.DISPATCHED)
    SalesDocument.objects.filter(pk=done.pk).update(dispatched_at=timezone.now())
    assert "Último despacho a las" in home.card_prepare(users_by_role[DEPOSITO], timezone.now()).empty


def test_primary_action_per_role(client, users_by_role):
    deposito = home.home_for(users_by_role[DEPOSITO])
    assert deposito.action.label == "Preparar pedidos" and deposito.action.url == reverse("sales:prepare")
    assert home.home_for(users_by_role[VENDEDOR]).action.label == "Nuevo pedido para un cliente"
    ventas = home.home_for(users_by_role[VENTAS])
    assert ventas.action.label == "Responder"
    assert home.home_for(users_by_role[ADMIN]).action.label  # Aprobar / Ver lo que falla / Ver pedidos


def test_home_query_budget(client, users_by_role):
    for role in (DEPOSITO, VENTAS, VENDEDOR, ADMIN):
        login(client, users_by_role[role])
        client.get(reverse("core:home"))  # calienta sesión y permisos
        with CaptureQueriesContext(connection) as ctx:
            client.get(reverse("core:home"))
        assert len(ctx.captured_queries) <= 40, (role, len(ctx.captured_queries))


def test_home_has_contextual_help(client, users_by_role):
    html = login(client, users_by_role[DEPOSITO]).get(reverse("core:home")).content.decode()
    assert "¿Cómo se usa?" in html and "<details" in html


# ── DDEV-79 · Pedidos: lista y ficha ──────────────────────────────────────


def test_list_applied_filters_chips_and_clear_all(admin_client):
    make_order()
    html = admin_client.get(
        reverse("sales:list"), {"estado": "new", "cobro": "pendiente", "sku": "ZAP"}
    ).content.decode()
    assert "Filtrando por:" in html and "Estado: Nuevo" in html and "Cobro: Pendiente de cobro" in html
    assert "SKU: ZAP" in html and "Limpiar todo" in html and "quitar este filtro" in html
    assert "Más filtros" in html and "Columnas" in html


def test_list_limit_filters_use_the_same_queues_as_home(admin_client):
    now = timezone.now()
    late = make_order(deadline=now - timedelta(hours=1))
    make_order(deadline=now + timedelta(days=5))
    ids = lambda r: [o.pk for o in r.context["orders"]]  # noqa: E731
    assert ids(admin_client.get(reverse("sales:list"), {"limite": "vencidos"})) == [late.pk]
    assert late.pk in ids(admin_client.get(reverse("sales:list"), {"limite": "hoy"}))


def test_list_default_order_is_deadline_and_columns_sort(admin_client):
    now = timezone.now()
    a = make_order(total=Decimal("500"), deadline=now + timedelta(hours=5))
    b = make_order(total=Decimal("900"), deadline=now + timedelta(hours=1))
    c = make_order(total=Decimal("100"), deadline=None)
    url = reverse("sales:list")
    assert [o.pk for o in admin_client.get(url).context["orders"]] == [b.pk, a.pk, c.pk]
    asc = admin_client.get(url, {"orden": "total", "dir": "asc"})
    assert [o.pk for o in asc.context["orders"]] == [c.pk, a.pk, b.pk]
    desc = admin_client.get(url, {"orden": "total", "dir": "desc"})
    assert [o.pk for o in desc.context["orders"]] == [b.pk, a.pk, c.pk]
    assert 'aria-sort="descending"' in desc.content.decode()


def test_list_columns_default_and_optional(admin_client):
    make_order()
    default = admin_client.get(reverse("sales:list"))
    assert [c["key"] for c in default.context["cols"]] == [
        "pedido",
        "comprador",
        "total",
        "cobro",
        "limite",
        "estado",
    ]  # 6 columnas por defecto
    head = default.content.decode().split("<thead>")[1].split("</thead>")[0]
    assert "Fecha" not in head and "Productos" not in head
    more = admin_client.get(reverse("sales:list"), {"col": ["fecha", "productos"]})
    keys = [c["key"] for c in more.context["cols"]]
    assert "fecha" in keys and "productos" in keys and len(keys) == 8
    head = more.content.decode().split("<thead>")[1].split("</thead>")[0]
    assert "Fecha" in head and "Productos" in head


def test_list_renders_cards_up_to_1024px_and_table_above(admin_client):
    make_order()
    html = admin_client.get(reverse("sales:list")).content.decode()
    assert "hidden lg:block" in html and "ui-cards lg:hidden" in html


def test_deadline_cell_relative_time_and_red_only_when_overdue():
    now = timezone.now()
    late = make_order(deadline=now - timedelta(minutes=40))
    soon = make_order(deadline=now + timedelta(hours=1))
    later = make_order(deadline=now + timedelta(hours=9))
    done = make_order(status=states.DELIVERED, deadline=now - timedelta(days=1))
    from apps.sales.views import orders_queryset

    cells = {
        d.pk: str(deadline_cell(orders_queryset().get(pk=d.pk), now)).replace(" ", " ")
        for d in (late, soon, later, done)
    }
    assert "venció hace 40 minutos" in cells[late.pk] and "ui-limit--critical" in cells[late.pk]
    assert "vence en" in cells[soon.pk] and "ui-limit--soon" in cells[soon.pk]
    assert (
        "vence en" in cells[later.pk] and "critical" not in cells[later.pk] and "soon" not in cells[later.pk]
    )
    assert "vence" not in cells[done.pk] and "critical" not in cells[done.pk]  # ya salió: fecha, sin rojo
    assert 'title="' in cells[late.pk]  # la fecha completa al pasar el cursor


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (states.NEW, states.PREPARING),
        (states.PREPARING, states.READY),
        (states.READY, states.DISPATCHED),
        (states.DISPATCHED, states.DELIVERED),
    ],
)
def test_detail_next_step_is_the_right_one_for_each_state(admin_client, status, expected):
    doc = make_order(status=status)
    response = admin_client.get(reverse("sales:detail", args=[doc.pk]))
    assert response.context["primary"]["code"] == expected
    assert states.CANCELLED not in {response.context["primary"]["code"]}
    assert "Lo que sigue" in response.content.decode()


def test_detail_pickup_goes_to_ready_for_pickup_and_then_delivered(admin_client):
    doc = make_order(status=states.READY, method=Shipment.Method.PICKUP)
    assert (
        admin_client.get(reverse("sales:detail", args=[doc.pk])).context["primary"]["code"]
        == states.READY_FOR_PICKUP
    )
    doc.status = states.READY_FOR_PICKUP
    doc.save()
    assert (
        admin_client.get(reverse("sales:detail", args=[doc.pk])).context["primary"]["code"]
        == states.DELIVERED
    )


def test_detail_cancel_is_secondary_with_consequence(admin_client):
    doc = make_order(status=states.NEW)
    response = admin_client.get(reverse("sales:detail", args=[doc.pk]))
    cancel = next(a for a in response.context["secondary"] if a["code"] == states.CANCELLED)
    assert cancel["danger"] and "no se puede deshacer" in cancel["consequence"] and cancel["reason"]
    html = response.content.decode()
    assert "ui-btn--danger" in html and 'data-confirm="Se cancela el pedido' in html


def test_detail_tiendanube_dispatch_warns_before_confirming(admin_client):
    doc = make_order(channel="tiendanube", status=states.READY)
    response = admin_client.get(reverse("sales:detail", args=[doc.pk]))
    primary = response.context["primary"]
    assert (
        primary["code"] == states.DISPATCHED
        and "Tiendanube" in primary["consequence"]
        and primary["tracking"]
    )


def test_detail_payment_is_an_explicit_button_visible_without_scrolling(admin_client):
    doc = make_order(paid=False, total=Decimal("2500"))
    html = admin_client.get(reverse("sales:detail", args=[doc.pk])).content.decode()
    assert "Confirmar el cobro" in html and "Pendiente de cobro" in html
    assert html.index("Confirmar el cobro") < html.index(">Productos</h2>")  # arriba del todo
    assert 'type="checkbox" name="paid"' not in html  # ya no es «casilla + Guardar»
    paid = make_order(paid=True)
    html = admin_client.get(reverse("sales:detail", args=[paid.pk])).content.decode()
    assert "Marcar como no cobrado" in html and "Cobrado" in html


def test_detail_historical_is_read_only(admin_client):
    doc = make_order(status=states.NEW, is_historical=True)
    response = admin_client.get(reverse("sales:detail", args=[doc.pk]))
    assert response.context["primary"] is None and not response.context["secondary"]
    assert "solo lectura" in response.content.decode()
    assert "Lo que sigue" not in response.content.decode()


def test_detail_viewer_without_permission_sees_why(client, users_by_role):
    doc = make_order(status=states.NEW)
    html = login(client, users_by_role[VENDEDOR]).get(reverse("sales:detail", args=[doc.pk])).content.decode()
    assert "no cambiar su estado" in html and "Pasar a" not in html


def test_changing_status_still_goes_through_change_status(admin_client):
    doc = make_order(status=states.NEW)
    admin_client.post(reverse("sales:status", args=[doc.pk]), {"to": states.PREPARING})
    doc.refresh_from_db()
    assert doc.status == states.PREPARING


# ── DDEV-82 · Avisos ──────────────────────────────────────────────────────


def emit(code, title, users_by_role, **kw):
    alert = alerts.emit(code, title, dedupe_key=title, link_url=kw.get("link_url", "/pedidos/"))
    assert alert is not None
    return alert


def test_every_alert_type_has_level_owner_and_expected_action():
    types = list(AlertType.objects.all())
    assert types
    for t in types:
        assert t.severity in AlertType.Severity.values, t.code
        assert t.owner and t.expected_action, f"{t.code} sin dueño o acción esperada"
    assert AlertType.objects.get(code="ml.question_unanswered_long").severity == "critical"
    assert AlertType.objects.get(code="orders.new").severity == "info"


def test_bell_counts_only_critical_and_attention(users_by_role, django_capture_on_commit_callbacks):
    admin = users_by_role[ADMIN]
    with django_capture_on_commit_callbacks(execute=True):
        emit("wholesale.data_change_requested", "Info 1", users_by_role)  # informativo
        emit("wholesale.data_change_requested", "Info 2", users_by_role)
        assert alerts.badge_count(admin) == 0 and not alerts.has_critical_unread(admin)
        emit("wholesale.registration_new", "Atención 1", users_by_role)  # atención
        assert alerts.badge_count(admin) == 1 and not alerts.has_critical_unread(admin)
        emit("integration.event_failed", "Crítico 1", users_by_role)
        assert alerts.badge_count(admin) == 2 and alerts.has_critical_unread(admin)
    assert alerts.unread_count(admin) == 4  # el total sigue contando todo en el centro de avisos


def test_bell_fragment_only_red_when_critical(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        emit("wholesale.registration_new", "Atención", users_by_role)
    c = login(client, users_by_role[ADMIN])
    html = c.get(reverse("alerts:bell"), {"formato": "numero"}).content.decode()
    assert "ui-count" in html and "ui-count--critical" not in html
    with django_capture_on_commit_callbacks(execute=True):
        emit("integration.event_failed", "Crítico", users_by_role)
    html = c.get(reverse("alerts:bell"), {"formato": "numero"}).content.decode()
    assert "ui-count--critical" in html and "críticos" in html
    old = c.get(reverse("alerts:bell")).content.decode()
    assert "bg-red-700" in old and "bg-red-600" not in old


def test_same_type_alerts_are_grouped(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        for i in range(8):
            emit("ml.claim_opened", f"Reclamo {i}", users_by_role)
        emit("wholesale.registration_new", "Un registro", users_by_role)
    response = login(client, users_by_role[ADMIN]).get(reverse("alerts:list"))
    groups = response.context["groups"]
    assert [g["level"] for g in groups] == ["critical", "warning"]  # lo más grave primero
    assert len(groups[0]["items"]) == 8
    html = response.content.decode()
    assert "8 avisos: Reclamo nuevo" in html and "Qué hacer:" in html and "Ver los otros 3" in html


def test_alert_list_filters_by_level(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        emit("ml.claim_opened", "Crítico", users_by_role)
        emit("wholesale.registration_new", "Atención", users_by_role)
    response = login(client, users_by_role[ADMIN]).get(reverse("alerts:list"), {"nivel": "critical"})
    assert [g["level"] for g in response.context["groups"]] == ["critical"]


def test_opening_an_alert_marks_it_read_and_acted(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        emit("integration.event_failed", "Falló", users_by_role, link_url="/integraciones/")
    receipt = AlertReceipt.objects.get()
    response = login(client, users_by_role[ADMIN]).get(reverse("alerts:open", args=[receipt.pk]))
    assert response.status_code == 302 and response.url == "/integraciones/"
    receipt.refresh_from_db()
    assert receipt.read_at and receipt.acted_at


def test_marking_read_does_not_count_as_acting(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        emit("integration.event_failed", "Falló", users_by_role)
    receipt = AlertReceipt.objects.get()
    login(client, users_by_role[ADMIN]).post(reverse("alerts:mark_read", args=[receipt.pk]))
    receipt.refresh_from_db()
    assert receipt.read_at and receipt.acted_at is None


def test_open_never_redirects_to_another_site(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        emit("integration.event_failed", "Malo", users_by_role, link_url="https://evil.example.com/")
    receipt = AlertReceipt.objects.get()
    response = login(client, users_by_role[ADMIN]).get(reverse("alerts:open", args=[receipt.pk]))
    assert response.url == reverse("alerts:list")


def test_mark_group_read_only_marks_that_type(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        emit("ml.claim_opened", "R1", users_by_role)
        emit("wholesale.registration_new", "W1", users_by_role)
    claim_type = AlertType.objects.get(code="ml.claim_opened")
    login(client, users_by_role[ADMIN]).post(reverse("alerts:mark_all_read"), {"tipo": claim_type.pk})
    admin = users_by_role[ADMIN]
    unread = AlertReceipt.objects.filter(user=admin, read_at__isnull=True)
    assert [r.alert.alert_type.code for r in unread] == ["wholesale.registration_new"]


def test_monthly_report_by_type(client, users_by_role, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        emit("ml.claim_opened", "R1", users_by_role)
        emit("ml.claim_opened", "R2", users_by_role)
    first = AlertReceipt.objects.order_by("pk").first()
    admin = login(client, users_by_role[ADMIN])
    admin.get(reverse("alerts:open", args=[first.pk]))
    response = admin.get(reverse("alerts:report"))
    row = next(r for r in response.context["rows"] if r["type"].code == "ml.claim_opened")
    assert row["alerts"] == 2 and row["receipts"] >= 2 and row["acted"] == 1 and row["read"] == 1
    assert row["action_rate"] is not None
    assert "Tasa de acción" in response.content.decode()


def test_monthly_report_is_admin_only(client, users_by_role):
    for role in (DEPOSITO, VENTAS, VENDEDOR):
        assert login(client, users_by_role[role]).get(reverse("alerts:report")).status_code == 403


def test_menu_work_counters_are_not_red():
    html = (ROOT / "templates" / "conversations" / "_menu_links.html").read_text(encoding="utf-8")
    assert "bg-red" not in html


def test_alert_docs_cover_every_type():
    doc = (ROOT / "docs" / "ux" / "alertas.md").read_text(encoding="utf-8")
    for code in AlertType.objects.values_list("code", flat=True):
        assert code in doc, f"{code} no está en docs/ux/alertas.md"
    assert "1.4.1" in doc and "Sin sonido" in doc


# ── DDEV-76 · Lenguaje ────────────────────────────────────────────────────


CODE = re.compile(r"código: <strong[^>]*>([A-Z2-9]{6})</strong>")


def test_errors_explain_what_to_do_and_carry_a_reference_code(client, admin_client):
    page = admin_client.get("/no-existe-esta-pagina/")
    html = page.content.decode()
    assert page.status_code == 404 and CODE.search(html) and "__CODIGO__" not in html
    assert "Maico" in html
    anonymous = client.get("/tampoco-existe/")
    assert CODE.search(anonymous.content.decode())


def test_403_explains_and_has_code(client, users_by_role):
    response = login(client, users_by_role[DEPOSITO]).get(reverse("reports:summary"))
    html = response.content.decode()
    assert response.status_code == 403 and "pedile a un administrador" in html and CODE.search(html)


def test_500_has_code_and_stays_static():
    response = errors.server_error(RequestFactory().get("/"))
    html = response.content.decode()
    assert response.status_code == 500 and CODE.search(html) and "__CODIGO__" not in html
    assert "Algo salió mal de nuestro lado" in html
    codes = {
        CODE.search(errors.server_error(RequestFactory().get("/")).content.decode()).group(1)
        for _ in range(5)
    }
    assert len(codes) > 1  # cada error tiene su propio código


def test_every_page_layout_loads_the_one_submit_guard(client, users_by_role):
    user = users_by_role[ADMIN]
    for v2 in (True, False):
        UserPreference.objects.update_or_create(user=user, defaults={"ui_v2": v2})
        client.logout()
        login(client, user)
        html = client.get(reverse("sales:list")).content.decode()
        assert "panel/ui.js" in html, f"ui_v2={v2}: el diseño no carga el control de un solo envío"
    js = (ROOT / "static" / "panel" / "ui.js").read_text(encoding="utf-8")
    assert "Enviando…" in js and "btn.disabled = true" in js and 'addEventListener("submit"' in js


def test_no_panel_form_opts_out_of_the_submit_guard():
    offenders = []
    for path in (ROOT / "templates").rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        if "data-keep-label" in text or "data-no-submit-guard" in text:
            offenders.append(path.name)
    assert not offenders, offenders


def test_inline_validation_and_error_focus_are_wired():
    js = (ROOT / "static" / "panel" / "ui.js").read_text(encoding="utf-8")
    assert 'addEventListener("focusout"' in js and "Falta completar" in js
    assert "data-error-summary" in js
    layout = (ROOT / "templates" / "ui" / "layouts" / "v2.html").read_text(encoding="utf-8")
    assert "summary=forloop.first" in layout  # el primer error de un envío recibe el foco


def test_glossary_matches_navigation_labels():
    glossary = (ROOT / "docs" / "ux" / "glosario.md").read_text(encoding="utf-8")
    missing = [i.label for g in navigation.NAVIGATION for i in g.items if i.label not in glossary]
    missing += [g.label for g in navigation.NAVIGATION if g.label not in glossary]
    assert not missing, missing
    assert "Deutsch" in glossary and "DEUTSCH" not in glossary.replace("(no DEUTSCH ni deutsch)", "")


def test_microcopy_guide_has_enough_examples_and_templates():
    guide = (ROOT / "docs" / "ux" / "microcopy.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| \d+ \| .+ \| .+ \|$", guide, flags=re.M)
    assert len(rows) >= 15
    for kind in ("Éxito", "Error", "Estado vacío", "Confirmación"):
        assert kind in guide


def test_rewritten_error_messages_say_what_to_do():
    from apps.sales import manual

    with pytest.raises(states.TransitionNotAllowed, match="Recargá la página"):
        states.change_status(make_order(), "no-existe", system=True)
    src = (ROOT / "apps" / "sales" / "manual.py").read_text(encoding="utf-8")
    assert "Poné 1 o más" in src and "no se editan acá" in src and manual.ManualOrderError


def test_whatsnew_shows_once_then_never_again(client, users_by_role):
    c = login(client, users_by_role[DEPOSITO])
    html = c.get(reverse("core:home")).content.decode()
    assert "Qué cambió en el panel" in html
    c.post(reverse("accounts:whatsnew_seen"), {"next": "/"})
    assert "Qué cambió en el panel" not in c.get(reverse("core:home")).content.decode()
    c.logout()
    login(client, users_by_role[DEPOSITO])
    assert "Qué cambió en el panel" not in client.get(reverse("core:home")).content.decode()  # se recuerda


def test_whatsnew_is_not_shown_in_the_old_layout(client, users_by_role):
    UserPreference.objects.create(user=users_by_role[DEPOSITO], ui_v2=False)
    html = login(client, users_by_role[DEPOSITO]).get(reverse("core:home")).content.decode()
    assert "Qué cambió en el panel" not in html


def test_help_is_keyboard_operable_details_summary(client, users_by_role):
    for name in ("core:home", "sales:list", "alerts:list"):
        html = login(client, users_by_role[ADMIN]).get(reverse(name)).content.decode()
        assert '<details class="ui-howto"><summary>' in html, name


def test_queue_helpers_are_consistent():
    now = timezone.now()
    make_order(deadline=now - timedelta(hours=1))
    make_order(deadline=now + timedelta(hours=1))
    from apps.sales.views import orders_queryset

    qs = orders_queryset()
    assert queues.overdue(qs, now).count() == 1
    assert queues.due_today(qs, now).count() >= 1
    assert Alert.objects.count() == 0 and queues.apply_limit(qs, "", now).count() == 2
