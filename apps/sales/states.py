"""Estados internos de los pedidos y el único servicio que los cambia (US-2).

Toda transición, manual o automática, pasa por `change_status`: valida, audita y dispara efectos.
"""

from django.db import transaction
from django.utils import timezone

from apps.alerts import services as alerts
from apps.audit import services as audit

from .models import SalesDocument, Shipment
from .signals import order_placed, order_status_changed

NEW, PREPARING, READY = "new", "preparing", "ready"
DISPATCHED, READY_FOR_PICKUP, DELIVERED = "dispatched", "ready_for_pickup", "delivered"
CANCELLED, CLAIM, AWAITING_PAYMENT, AWAITING_CUSTOMER = (
    "cancelled",
    "claim",
    "awaiting_payment",
    "awaiting_customer",
)

LABELS = {
    NEW: "Nuevo",
    PREPARING: "En preparación",
    READY: "Listo",
    DISPATCHED: "Despachado",
    READY_FOR_PICKUP: "Listo para retirar",
    DELIVERED: "Entregado",
    CANCELLED: "Cancelado",
    CLAIM: "Con reclamo",
    AWAITING_PAYMENT: "Esperando pago",
    AWAITING_CUSTOMER: "Esperando cliente",
}
FAMILY = {  # para el color del badge
    NEW: "flow",
    PREPARING: "flow",
    READY: "flow",
    DISPATCHED: "flow",
    READY_FOR_PICKUP: "flow",
    DELIVERED: "final",
    CANCELLED: "final",
    CLAIM: "special",
    AWAITING_PAYMENT: "special",
    AWAITING_CUSTOMER: "special",
}
FINAL = {DELIVERED, CANCELLED}
OPEN = {NEW, PREPARING, READY, AWAITING_CUSTOMER, AWAITING_PAYMENT, CLAIM}

TRANSITIONS: dict[str, set[str]] = {
    NEW: {PREPARING, AWAITING_CUSTOMER, CANCELLED},
    PREPARING: {READY, NEW, AWAITING_CUSTOMER, CANCELLED},
    READY: {DISPATCHED, READY_FOR_PICKUP, PREPARING, AWAITING_CUSTOMER, CANCELLED},
    DISPATCHED: {DELIVERED},
    READY_FOR_PICKUP: {DELIVERED, READY},
    AWAITING_CUSTOMER: {NEW, PREPARING, READY, CANCELLED},
    AWAITING_PAYMENT: {NEW, CANCELLED},
    CLAIM: set(),  # sale al estado anterior (ver allowed_transitions)
    DELIVERED: set(),
    CANCELLED: set(),
}
# Estados que se informan a Tiendanube cuando los pone una persona.
TN_EFFECTS = {
    READY: "packed",
    DISPATCHED: "dispatched",
    READY_FOR_PICKUP: "dispatched",
    DELIVERED: "delivered",
}


class TransitionNotAllowed(Exception):
    pass


MAX_TRACKING_CODE = 100
MAX_TRACKING_URL = 300


def _valid_tracking_url(url: str) -> bool:
    from urllib.parse import urlsplit

    if len(url) > MAX_TRACKING_URL:
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


HISTORICAL_READ_ONLY = "Pedido histórico importado de TiendaQuick: solo lectura."


def label(status: str) -> str:
    return LABELS.get(status, status)


def is_pickup(doc: SalesDocument) -> bool:
    return doc.shipments.filter(method=Shipment.Method.PICKUP).exists()


def is_manual(doc: SalesDocument) -> bool:
    return doc.channel.code == "manual"


def cancellable_here(doc: SalesDocument) -> bool:
    """Pedidos que se cancelan desde el sistema (no en el canal): manuales y mayoristas (M8)."""
    return doc.channel.code in ("manual", "mayorista")


def allowed_transitions(doc: SalesDocument, user=None) -> list[str]:
    """Destinos que la UI ofrece a este usuario (solo pedidos)."""
    if doc.doc_type != SalesDocument.DocType.ORDER or doc.is_historical:
        return []
    if user is not None and not user.has_perm("sales.change_order_status"):
        return []
    targets = set(TRANSITIONS.get(doc.status, set()))
    if doc.status == CLAIM and doc.status_before_claim and not doc.claims.filter(status="opened").exists():
        targets = {doc.status_before_claim}
    pickup = is_pickup(doc)
    targets.discard(DISPATCHED if pickup else READY_FOR_PICKUP)
    if doc.channel.code == "mayorista":
        # M8: el pago se confirma desde «Pago por transferencia» y el faltante se resuelve ajustando el
        # pedido; no se saltean con un cambio de estado suelto.
        if doc.status == AWAITING_PAYMENT:
            targets.discard(NEW)
        if doc.status == AWAITING_CUSTOMER and doc.shortages.filter(resolved_at__isnull=True).exists():
            targets &= {CANCELLED}
    if CANCELLED in targets and (
        not cancellable_here(doc) or (user is not None and not user.has_perm("sales.cancel_manual_order"))
    ):
        targets.discard(CANCELLED)
    order = list(LABELS)
    return sorted(targets, key=order.index)


# Siguiente paso destacado en la ficha (M10-08): por estado, los destinos que pueden ser «lo que sigue»,
# del más probable al menos. Cancelar nunca es el siguiente paso. Esperando cliente/pago no tienen uno
# solo correcto: el sistema no adivina, ofrece todas las opciones como secundarias.
NEXT_STEP: dict[str, list[str]] = {
    NEW: [PREPARING],
    PREPARING: [READY],
    READY: [DISPATCHED, READY_FOR_PICKUP],
    DISPATCHED: [DELIVERED],
    READY_FOR_PICKUP: [DELIVERED],
}
NEXT_STEP_BUTTON = {
    PREPARING: "Empezar a preparar",
    READY: "Marcar como listo",
    DISPATCHED: "Marcar como despachado",
    READY_FOR_PICKUP: "Marcar listo para retirar",
    DELIVERED: "Marcar como entregado",
}


def consequence(doc: SalesDocument, to: str) -> str:
    """Qué pasa al confirmar un cambio, para mostrarlo ANTES de confirmar (acciones difíciles de deshacer)."""
    if to == CANCELLED:
        return "Se cancela el pedido y no se puede deshacer."
    if doc.channel.code == "tiendanube" and to in TN_EFFECTS:
        return "Se avisa a Tiendanube y el cliente recibe el aviso."
    if to == AWAITING_CUSTOMER:
        return "El pedido queda frenado hasta que el cliente responda."
    return ""


def next_step(doc: SalesDocument, user=None, allowed: list[str] | None = None) -> str | None:
    """El destino que la ficha destaca como botón principal, o None si no hay uno claro.

    `allowed` evita volver a calcular los destinos si la vista ya los tiene."""
    if allowed is None:
        allowed = allowed_transitions(doc, user)
    if doc.status == CLAIM:
        return allowed[0] if len(allowed) == 1 else None
    for candidate in NEXT_STEP.get(doc.status, []):
        if candidate in allowed:
            return candidate
    return None


def change_status(
    doc: SalesDocument,
    to: str,
    *,
    user=None,
    reason: str = "",
    tracking_code: str = "",
    tracking_url: str = "",
    system: bool = False,
    request=None,
) -> bool:
    """Cambia el estado. Devuelve True si cambió. Lanza TransitionNotAllowed si no se permite."""
    if to not in LABELS:
        raise TransitionNotAllowed("No reconocemos ese estado. Recargá la página y probá de nuevo.")
    tracking_code, tracking_url = (tracking_code or "").strip(), (tracking_url or "").strip()
    if len(tracking_code) > MAX_TRACKING_CODE:
        raise TransitionNotAllowed(f"El código de seguimiento es demasiado largo (máximo {MAX_TRACKING_CODE}).")
    if tracking_url and not _valid_tracking_url(tracking_url):
        raise TransitionNotAllowed(
            "El enlace de seguimiento tiene que empezar con http:// o https:// y no superar "
            f"{MAX_TRACKING_URL} caracteres."
        )
    with transaction.atomic():
        doc = SalesDocument.objects.select_for_update().select_related("channel").get(pk=doc.pk)
        if doc.is_historical:
            raise TransitionNotAllowed(
                f"{HISTORICAL_READ_ONLY} No se puede cambiar el estado de un pedido histórico."
            )
        current = doc.status
        if current == to:
            return False
        if system and current in FINAL and not (current == DELIVERED and to == CLAIM):
            # El pedido se cerró mientras tanto (otra persona o el canal): el sistema no lo reabre.
            # Única excepción: un reclamo sobre un pedido entregado.
            return False
        if not system:
            if user is None or not user.has_perm("sales.change_order_status"):
                raise TransitionNotAllowed("No tenés permiso para cambiar el estado de los pedidos.")
            if to not in allowed_transitions(doc, user):
                if (
                    to == CANCELLED
                    and cancellable_here(doc)
                    and CANCELLED in TRANSITIONS.get(current, set())
                    and not user.has_perm("sales.cancel_manual_order")
                ):
                    raise TransitionNotAllowed(
                        "No tenés permiso para cancelar pedidos. Pedile a un administrador que lo cancele."
                    )
                if to == CANCELLED and not cancellable_here(doc):
                    raise TransitionNotAllowed(
                        f"Los pedidos de {doc.channel.name} se cancelan en el canal; cancelalo ahí y el sistema lo refleja solo."
                    )
                raise TransitionNotAllowed(
                    f"No se puede pasar de «{label(current)}» a «{label(to)}». Mirá las opciones disponibles en la ficha del pedido."
                )
        if to == CLAIM:
            doc.status_before_claim = current
        doc.status = to
        doc.status_changed_at = timezone.now()
        _stamp_moments(doc, to, system)
        doc.save(
            update_fields=[
                "status",
                "status_before_claim",
                "status_changed_at",
                "ready_at",
                "dispatched_at",
                "updated_at",
            ]
        )
        audit.record(
            user,  # con system=True puede venir el usuario de una acción propia (p. ej. confirmar un pago)
            "order.status_changed",
            doc,
            request=request,
            before={"estado": current},
            after={"estado": to},
            motivo=reason,
            canal=doc.channel.code,
            **({"seguimiento": tracking_code} if tracking_code else {}),
        )
        if not system and doc.channel.code == "tiendanube" and to in TN_EFFECTS:
            _tn_effect(doc, TN_EFFECTS[to], user, tracking_code, tracking_url)
        if to == CANCELLED and current in (PREPARING, READY):
            doc_ref = doc.channel_reference or str(doc)
            transaction.on_commit(
                lambda: alerts.emit(
                    "orders.cancelled_in_progress",
                    title=f"Se canceló {doc_ref}, que ya estaba {label(current).lower()}",
                    body=reason or "Revisar si hay mercadería separada para devolver a la estantería.",
                    link_url=f"/pedidos/{doc.pk}/",
                    dedupe_key=f"cancel:{doc.pk}",
                )
            )
        if to == NEW and current == AWAITING_PAYMENT:
            emit_new_order(doc)  # recién ahora hay que prepararlo
        changed_doc = doc
        transaction.on_commit(
            lambda: order_status_changed.send(
                sender=SalesDocument, document=changed_doc, old=current, new=to, system=system
            )
        )
    return True


def _stamp_moments(doc: SalesDocument, to: str, system: bool) -> None:
    """M7: cuándo quedó listo para preparar y cuándo salió (solo la primera vez)."""
    now = doc.status_changed_at
    if to == NEW and doc.ready_at is None:
        doc.ready_at = now
    if doc.dispatched_at is not None or to not in (DISPATCHED, READY_FOR_PICKUP, DELIVERED):
        return
    # Si el canal informa cuándo salió el paquete (p. ej. un pedido viejo que se importa ya
    # despachado), vale esa fecha; si lo marca una persona, es ahora.
    shipped = (
        doc.shipments.filter(shipped_at__isnull=False, shipped_at__lte=now)
        .order_by("shipped_at")
        .values_list("shipped_at", flat=True)
        .first()
    )
    if to == DELIVERED:
        doc.dispatched_at = shipped  # sin dato del envío no se inventa la fecha de despacho
    else:
        doc.dispatched_at = shipped if (system and shipped) else now


def mark_ready_on_create(doc: SalesDocument) -> None:
    """Un pedido que entra ya pagado (Nuevo) está listo para preparar desde que se creó."""
    if doc.is_historical:
        return
    if doc.ready_at is None and doc.status != AWAITING_PAYMENT:
        doc.ready_at = doc.issued_at
        SalesDocument.objects.filter(pk=doc.pk, ready_at__isnull=True).update(ready_at=doc.issued_at)


def _tn_effect(doc, action, user, tracking_code, tracking_url):
    from apps.integrations.adapters.tiendanube import fulfillment

    if action == "packed":
        fulfillment.mark_packed(doc, actor=user)
    elif action == "dispatched":
        fulfillment.mark_dispatched(doc, actor=user, tracking_code=tracking_code, tracking_url=tracking_url)
    elif action == "delivered":
        fulfillment.mark_delivered(doc, actor=user)


def emit_new_order(doc: SalesDocument) -> None:
    if doc.is_historical:
        return
    ref = doc.channel_reference or str(doc)
    doc_id = doc.pk
    transaction.on_commit(lambda: order_placed.send(sender=SalesDocument, document=doc))
    transaction.on_commit(
        lambda: alerts.emit(
            "orders.new",
            title=f"Pedido nuevo para preparar: {ref}",
            link_url=f"/pedidos/{doc_id}/",
            dedupe_key=f"new:{doc_id}",
        )
    )
