"""Inicio «Hoy» por rol (M10-07, DDEV-77).

Una pantalla, 4 a 6 tarjetas accionables, ordenadas por urgencia, con una acción principal por rol
(docs/ux/propuesta-front.md §4). Cada número se calcula con la misma consulta que usa la lista a la
que lleva la tarjeta, así que siempre coinciden. El rojo (tono «critical») aparece solo cuando algo
está vencido; los contadores de trabajo son neutros.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlencode

from django.db.models import Count, Max, Min, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.timesince import timesince

from apps.accounts import roles

NEUTRAL, ATTENTION, CRITICAL = "neutral", "attention", "critical"


@dataclass
class Card:
    key: str
    title: str
    count: int | None
    url: str
    icon: str
    hint: str = ""  # una línea de contexto debajo del número
    empty: str = ""  # qué decir cuando no hay nada (qué pasa + qué se puede hacer)
    tone: str = NEUTRAL
    text: str = ""  # para tarjetas que no son un número (p. ej. el resumen de ayer)

    @property
    def is_empty(self) -> bool:
        return self.count == 0


@dataclass
class Action:
    label: str
    url: str
    icon: str = "arrow-right"


@dataclass
class Home:
    kind: str
    title: str
    intro: str
    action: Action | None
    cards: list[Card] = field(default_factory=list)

    @property
    def all_clear(self) -> bool:
        counted = [c for c in self.cards if c.count is not None]
        return bool(counted) and all(c.count == 0 for c in counted)


def kind_for(user) -> str:
    """Qué inicio le toca: por rol y, si no tiene uno de los cuatro, por lo que puede hacer."""
    names = {g.name for g in user.groups.all()}
    if user.is_superuser or roles.ADMIN in names or user.has_perm("accounts.manage_users"):
        return "admin"
    for name, kind in ((roles.VENTAS, "ventas"), (roles.DEPOSITO, "deposito"), (roles.VENDEDOR, "vendedor")):
        if name in names:
            return kind
    if user.has_perm("sales.change_order_status"):
        return "deposito"
    if user.has_perm("conversations.view_question"):
        return "ventas"
    return "vendedor"


def _url(name: str, **params) -> str:
    base = reverse(name)
    params = {k: v for k, v in params.items() if v not in (None, "")}
    return f"{base}?{urlencode(params)}" if params else base


def _ago(moment, now) -> str:
    return f"hace {timesince(moment, now).split(',')[0]}"


def _orders():
    from apps.sales.views import orders_queryset

    return orders_queryset()


# ── Tarjetas ──────────────────────────────────────────────────────────────


def card_dispatch_today(user, now) -> Card | None:
    from apps.sales import queues

    if not user.has_perm("sales.view_salesdocument"):
        return None
    qs = _orders()
    late = queues.overdue(qs, now).count()
    today = queues.due_today(qs, now).count()
    if late:
        return Card(
            "dispatch_today",
            "A despachar hoy",
            today,
            _url("sales:list", estado="abiertos", limite="hoy"),
            "truck",
            hint=f"{late} con el límite vencido" if late > 1 else "1 con el límite vencido",
            tone=CRITICAL,
        )
    return Card(
        "dispatch_today",
        "A despachar hoy",
        today,
        _url("sales:list", estado="abiertos", limite="hoy"),
        "truck",
        hint="Ninguno vencido" if today else "",
        empty="Nada vence hoy. Mirá los pedidos abiertos por si hay que adelantar algo.",
    )


def card_prepare(user, now) -> Card | None:
    if not user.has_perm("sales.change_order_status"):
        return None
    from apps.fulfillment import batches
    from apps.sales.views import orders_queryset

    count = batches.preparable_orders().count()
    last = (
        orders_queryset()
        .filter(dispatched_at__date=timezone.localdate(now))
        .aggregate(m=Max("dispatched_at"))["m"]
    )
    empty = "No hay pedidos para preparar."
    if last:
        empty += f" Último despacho a las {timezone.localtime(last):%H:%M}."
    return Card("prepare", "Pedidos para preparar", count, reverse("sales:prepare"), "box", empty=empty)


def card_batches(user, now) -> Card | None:
    if not user.has_perm("fulfillment.view_pickbatch"):
        return None
    from apps.fulfillment.models import PickBatch

    count = PickBatch.objects.filter(status=PickBatch.Status.OPEN).count()
    return Card(
        "batches",
        "Tandas abiertas",
        count,
        reverse("sales:batches"),
        "layers",
        empty="No hay tandas abiertas. Armá una desde Preparar.",
    )


def card_ready(user, now) -> Card | None:
    if not user.has_perm("sales.change_order_status"):
        return None
    from apps.sales import states

    count = _orders().filter(status__in=[states.READY, states.READY_FOR_PICKUP]).count()
    return Card(
        "ready",
        "Listos para despachar o retirar",
        count,
        reverse("sales:dispatch"),
        "truck",
        empty="No hay pedidos listos todavía.",
    )


def card_returns(user, now) -> Card | None:
    if not user.has_perm("sales.receive_return"):
        return None
    from apps.sales.models import ReturnInfo

    count = ReturnInfo.objects.filter(received_at__isnull=True).count()
    return Card(
        "returns",
        "Devoluciones por recibir",
        count,
        reverse("sales:returns"),
        "return",
        empty="No hay devoluciones esperadas.",
    )


def card_claims(user, now) -> Card | None:
    if not user.has_perm("conversations.view_claim"):
        return None
    from apps.conversations.models import Claim

    qs = Claim.objects.filter(status="opened", action_required=True)
    count = qs.count()
    return Card(
        "claims",
        "Reclamos abiertos",
        count,
        reverse("ml:claims"),
        "flag",
        hint="Respondelos hoy: Mercado Libre mide los tiempos." if count else "",
        empty="No hay reclamos abiertos.",
        tone=CRITICAL if count else NEUTRAL,
    )


def card_questions(user, now) -> Card | None:
    if not user.has_perm("conversations.view_question"):
        return None
    from apps.conversations import inbox

    qs = inbox.unanswered_questions()
    agg = qs.aggregate(n=Count("pk"), oldest=Min("asked_at"))
    count = agg["n"]
    oldest = agg["oldest"]
    late = bool(oldest and oldest < inbox.warning_limit(now))
    return Card(
        "questions",
        "Preguntas sin responder",
        count,
        reverse("ml:questions"),
        "question",
        hint=f"La más antigua: {_ago(oldest, now)}" if oldest else "",
        empty="No hay preguntas pendientes.",
        tone=CRITICAL if late else NEUTRAL,
    )


def card_threads(user, now) -> Card | None:
    if not user.has_perm("conversations.view_message"):
        return None
    from apps.conversations import inbox

    return Card(
        "threads",
        "Mensajes sin responder",
        inbox.unread_threads_count(),
        reverse("ml:threads"),
        "message",
        empty="No hay mensajes nuevos.",
    )


def card_unpaid(user, now) -> Card | None:
    from apps.sales import queues

    if not user.has_perm("sales.view_salesdocument"):
        return None
    count = queues.unpaid_open(_orders()).count()
    return Card(
        "unpaid",
        "Pedidos con cobro pendiente",
        count,
        _url("sales:list", estado="abiertos", cobro="pendiente"),
        "wallet",
        empty="No hay pedidos con cobro pendiente.",
    )


def card_to_prepare_orders(user, now) -> Card | None:
    """Para Ventas: pedidos nuevos (la lista filtrada, sin la pantalla de armar tandas)."""
    from apps.sales import states

    if not user.has_perm("sales.view_salesdocument"):
        return None
    count = _orders().filter(status=states.NEW).count()
    return Card(
        "new_orders",
        "Pedidos nuevos",
        count,
        _url("sales:list", estado=states.NEW),
        "box",
        empty="No hay pedidos nuevos.",
    )


def card_my_wholesale(user, now) -> Card | None:
    from apps.sales import states

    if not user.has_perm("wholesale.order_on_behalf"):
        return None
    count = _orders().filter(wholesale__placed_by=user, status__in=states.OPEN).count()
    return Card(
        "my_wholesale",
        "Mis pedidos mayoristas en curso",
        count,
        _url("sales:list", estado="abiertos", cargado_por="yo"),
        "list",
        empty="No tenés pedidos en curso. Armá uno desde la ficha de un cliente.",
    )


def card_to_approve(user, now) -> Card | None:
    if not user.has_perm("wholesale.manage_customers"):
        return None
    from apps.wholesale import accounts

    count = accounts.pending_count()
    return Card(
        "to_approve",
        "Clientes por aprobar",
        count,
        _url("wholesale_customers:list", estado="pending"),
        "users",
        hint="Aprobá o rechazá cada uno con su motivo." if count else "",
        empty="No hay clientes esperando aprobación.",
        tone=ATTENTION if count else NEUTRAL,
    )


def card_payments(user, now) -> Card | None:
    from apps.sales import states

    if not user.has_perm("wholesale.confirm_payment"):
        return None
    count = _orders().filter(channel__code="mayorista", status=states.AWAITING_PAYMENT).count()
    return Card(
        "payments",
        "Pagos por confirmar",
        count,
        _url("sales:list", canal="mayorista", estado=states.AWAITING_PAYMENT),
        "wallet",
        empty="No hay transferencias esperando confirmación.",
    )


def card_shortages(user, now) -> Card | None:
    if not user.has_perm("wholesale.resolve_shortage"):
        return None
    count = _orders().filter(shortages__resolved_at__isnull=True).distinct().count()
    return Card(
        "shortages",
        "Pedidos con faltante por resolver",
        count,
        _url("sales:list", faltantes="1"),
        "alert-circle",
        empty="No hay faltantes sin resolver.",
        tone=ATTENTION if count else NEUTRAL,
    )


def card_integrations(user, now) -> Card | None:
    """Solo aparece si hay algo roto: un semáforo que está siempre verde no ayuda a decidir."""
    if not user.has_perm("integrations.view_status"):
        return None
    from apps.integrations.models import InboundEvent

    count = InboundEvent.objects.filter(status=InboundEvent.Status.FAILED).count()
    if not count:
        return None
    return Card(
        "integrations",
        "Integraciones con fallas",
        count,
        reverse("integrations:status"),
        "plug",
        hint="Hay eventos de un canal que no se pudieron procesar.",
        tone=CRITICAL,
    )


def card_critical_alerts(user, now) -> Card | None:
    if not user.has_perm("alerts.view_alert"):
        return None
    from apps.alerts.models import AlertReceipt

    count = AlertReceipt.objects.filter(
        user=user, read_at__isnull=True, alert__alert_type__severity="critical"
    ).count()
    return Card(
        "critical_alerts",
        "Avisos críticos sin leer",
        count,
        _url("alerts:list", nivel="critical", unread="1"),
        "bell",
        empty="No hay avisos críticos.",
        tone=CRITICAL if count else NEUTRAL,
    )


def card_yesterday(user, now) -> Card | None:
    if not user.has_perm("reports.view_reports"):
        return None
    yesterday = timezone.localdate(now) - timedelta(days=1)
    agg = (
        _orders()
        .filter(issued_at__date=yesterday)
        .exclude(status="cancelled")
        .aggregate(n=Count("pk"), total=Sum("total"))
    )
    total = agg["total"] or Decimal(0)
    n = agg["n"]
    text = (
        f"Ayer entraron {n} pedido{'s' if n != 1 else ''} por $ {total:,.0f}".replace(",", ".")
        if n
        else "Ayer no entraron pedidos."
    )
    return Card("yesterday", "Ventas de ayer", None, reverse("reports:summary"), "chart", text=text)


# ── Los cuatro inicios ────────────────────────────────────────────────────


def _build(kind: str, user, now) -> Home:
    if kind == "deposito":
        builders = [card_dispatch_today, card_prepare, card_batches, card_ready, card_returns]
        action = Action("Preparar pedidos", reverse("sales:prepare"), "box")
        title, intro = "Depósito", "Lo que hay para armar y despachar hoy."
    elif kind == "ventas":
        builders = [card_claims, card_questions, card_threads, card_unpaid, card_to_prepare_orders]
        title, intro = "Ventas", "Lo que espera una respuesta, de lo más urgente a lo menos."
        action = None  # se resuelve abajo: lleva a la cola más urgente
    elif kind == "vendedor":
        builders = [card_my_wholesale, card_questions, card_threads]
        action = Action("Nuevo pedido para un cliente", reverse("wholesale_customers:list"), "users")
        title, intro = "Vendedor", "Tus pedidos y lo que te preguntaron."
    else:
        builders = [
            card_to_approve,
            card_payments,
            card_shortages,
            card_integrations,
            card_critical_alerts,
            card_yesterday,
        ]
        action = None
        title, intro = "Administración", "Lo que necesita una decisión tuya."
    cards = [c for b in builders if (c := b(user, now)) is not None]
    # Orden por urgencia: rojo primero, después lo que tiene trabajo, al final lo que está al día.
    # sorted() es estable: dentro de cada grupo queda el orden de la propuesta.
    cards = sorted(cards, key=lambda c: (c.tone != CRITICAL, bool(c.count == 0), c.count is None))
    home = Home(kind, title, intro, action, cards)
    if kind == "ventas":
        home.action = _reply_action(cards)
    elif kind == "admin":
        home.action = _admin_action(cards)
    return home


def _reply_action(cards: list[Card]) -> Action | None:
    """«Responder» lleva a la cola más urgente: reclamos, después preguntas, después mensajes."""
    by_key = {c.key: c for c in cards}
    for key in ("claims", "questions", "threads"):
        card = by_key.get(key)
        if card and card.count:
            return Action("Responder", card.url, "message")
    card = by_key.get("questions") or by_key.get("threads") or by_key.get("claims")
    return Action("Responder", card.url, "message") if card else None


def _admin_action(cards: list[Card]) -> Action | None:
    by_key = {c.key: c for c in cards}
    if (c := by_key.get("to_approve")) and c.count:
        return Action("Aprobar clientes", c.url, "users")
    if (c := by_key.get("integrations")) and c.count:
        return Action("Ver lo que falla", c.url, "plug")
    if (c := by_key.get("payments")) and c.count:
        return Action("Confirmar pagos", c.url, "wallet")
    return Action("Ver pedidos", reverse("sales:list"), "list")


def home_for(user, now=None) -> Home:
    now = now or timezone.now()
    return _build(kind_for(user), user, now)
