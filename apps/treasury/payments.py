"""Cobros que impactan en tesorería (RC-11, T2).

Ventas y mayorista avisan con las señales de `apps.sales.signals` (`payment_confirmed`, `payment_reverted`);
acá se escuchan. Sin regla en «Medios de cobro» para el medio, no pasa nada. Un error de tesorería (cuenta
inactiva, fecha anterior al saldo inicial) nunca frena la confirmación del pago: deja un aviso.
"""

import logging

from django.db import transaction
from django.utils import timezone

from apps.alerts import services as alerts

from . import services

logger = logging.getLogger(__name__)


def _ref(payment) -> str:
    return f"payment:{payment.pk}"


def _label(document) -> str:
    return str(getattr(document, "channel_reference", "") or getattr(document, "number", "") or "")


def on_payment_confirmed(sender, payment, document=None, **kwargs):
    try:
        with transaction.atomic():
            paid_on = timezone.localdate(payment.paid_at) if payment.paid_at else timezone.localdate()
            services.record_collection(
                _ref(payment),
                method=payment.method,
                amount=payment.amount,
                paid_on=paid_on,
                description=f"Cobro del pedido {_label(document)}".strip(),
            )
    except services.TreasuryError as exc:
        _warn(payment, document, str(exc))


def on_payment_reverted(sender, payment, document=None, **kwargs):
    try:
        with transaction.atomic():
            services.revert_collection(
                _ref(payment), reason="El cobro volvió a pendiente, se rechazó o se devolvió"
            )
    except services.TreasuryError as exc:
        _warn(payment, document, str(exc))


def _warn(payment, document, error: str) -> None:
    logger.warning("Cobro %s sin movimiento de tesorería: %s", payment.pk, error)
    alerts.emit(
        "treasury.collection_failed",
        title=f"Un cobro no se pudo registrar en tesorería: pedido {_label(document)}",
        body=error,
        link_url="/tesoreria/movimientos/",
        dedupe_key=_ref(payment),
    )
