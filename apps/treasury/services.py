"""Reglas de tesorería (RC-11). Todo el dinero pasa por acá: la vista y las señales no escriben movimientos.

- Saldo de una cuenta = saldo inicial + ingresos − egresos (los contramovimientos cuentan como cualquier otro).
- Libro de solo altas: corregir es revertir con motivo (contramovimiento enlazado). Nada se edita ni se borra.
- Con `ACCOUNTING_ENABLED` apagado no se genera ningún asiento; encendido, un movimiento con la cuenta contable
  de tesorería y una contrapartida avisa a `apps.accounting.services.post_event` (que nunca rompe la operación).
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.audit import services as audit

from .models import CollectionRule, Concept, FundsTransfer, Movement, TreasuryAccount

CENT = Decimal("0.01")
ZERO = Decimal(0)
MONEY = DecimalField(max_digits=14, decimal_places=2)

# Códigos de los conceptos que usa el sistema (los crea la migración 0002).
CONCEPT_PAYMENT = "payment"
CONCEPT_TRANSFER = "transfer"
CONCEPT_REVERSAL = "reversal"


class TreasuryError(Exception):
    """Algo que la persona tiene que corregir. El mensaje se muestra tal cual."""


def _gate_period(on_date, user, request, action, *, record=True) -> bool:
    """Período contable cerrado: solo el Administrador puede cargar o revertir con esa fecha (y queda auditado).

    Devuelve True si hubo que saltearlo. Sin una persona atrás (sistema) no controla: lo automático sigue
    frenado por el motor contable, que deja el asiento pendiente.
    """
    from apps.accounting import services as accounting

    if not getattr(user, "pk", None) or not accounting.enabled():
        return False
    try:
        return accounting.check_period(on_date, user=user, request=request, action=action, record=record)
    except accounting.PeriodClosed as exc:
        raise TreasuryError(str(exc)) from None


def _gate_reversal(source_key: str, user, request, action) -> None:
    """Antes de revertir: si el asiento vigente cae en un período cerrado y no es Administrador, no se hace nada."""
    from apps.accounting import services as accounting

    if not getattr(user, "pk", None) or not accounting.enabled():
        return
    entry = accounting._live_entry(source_key)
    if entry is not None:
        _gate_period(entry.date, user, request, action, record=False)


def money(value) -> Decimal:
    try:
        number = Decimal(str(value).strip().replace(",", ".")) if not isinstance(value, Decimal) else value
    except Exception:
        raise TreasuryError("El importe tiene que ser un número.") from None
    if not number.is_finite():
        raise TreasuryError("El importe tiene que ser un número.")
    if number != number.quantize(CENT, rounding=ROUND_HALF_UP):
        raise TreasuryError("El importe admite como máximo dos decimales.")
    return number.quantize(CENT)


def system_concept(code: str) -> Concept:
    names = {
        CONCEPT_PAYMENT: "Cobro de pedido",
        CONCEPT_TRANSFER: "Transferencia entre cuentas",
        CONCEPT_REVERSAL: "Reversión",
    }
    concept = Concept.objects.filter(code=code).first()
    if concept is None:
        concept, _ = Concept.objects.get_or_create(code=code, defaults={"name": names[code]})
    return concept


# ── Saldos ───────────────────────────────────────────────────────────────────


def _signed_sum(qs):
    inc = Coalesce(Sum("amount", filter=Q(direction=Movement.Direction.IN)), Value(ZERO), output_field=MONEY)
    out = Coalesce(Sum("amount", filter=Q(direction=Movement.Direction.OUT)), Value(ZERO), output_field=MONEY)
    row = qs.aggregate(inc=inc, out=out)
    return row["inc"], row["out"]


def balance(account: TreasuryAccount, on: date | None = None) -> Decimal:
    """Saldo al cierre de `on` (o actual): saldo inicial + ingresos − egresos."""
    qs = Movement.objects.filter(account=account)
    if on is not None:
        qs = qs.filter(date__lte=on)
    inc, out = _signed_sum(qs)
    return account.opening_balance + inc - out


def balances() -> dict[int, Decimal]:
    """Saldo actual de todas las cuentas en una sola consulta."""
    rows = (
        Movement.objects.values("account_id")
        .annotate(
            inc=Coalesce(Sum("amount", filter=Q(direction="in")), Value(ZERO), output_field=MONEY),
            out=Coalesce(Sum("amount", filter=Q(direction="out")), Value(ZERO), output_field=MONEY),
        )
        .order_by()
    )
    moves = {r["account_id"]: r["inc"] - r["out"] for r in rows}
    return {a.pk: a.opening_balance + moves.get(a.pk, ZERO) for a in TreasuryAccount.objects.all()}


def liquidity(since: date, until: date) -> list[dict]:
    """Saldos de liquidez entre fechas: por cuenta, saldo al comienzo, ingresos, egresos y saldo al cierre."""
    rows = []
    for account in TreasuryAccount.objects.order_by("kind", "name"):
        before_in, before_out = _signed_sum(Movement.objects.filter(account=account, date__lt=since))
        start = account.opening_balance + before_in - before_out
        inc, out = _signed_sum(Movement.objects.filter(account=account, date__gte=since, date__lte=until))
        rows.append(
            {"account": account, "start": start, "income": inc, "expense": out, "end": start + inc - out}
        )
    return rows


# ── Cuentas ──────────────────────────────────────────────────────────────────


def assert_usable(account: TreasuryAccount, on_date: date) -> None:
    if not account.is_active and (account.deactivated_on is None or on_date >= account.deactivated_on):
        raise TreasuryError(f"La cuenta «{account}» está inactiva: no se puede usar con esa fecha.")
    if on_date < account.opening_date:
        raise TreasuryError(
            f"La fecha {on_date:%d/%m/%Y} es anterior al saldo inicial de «{account}» ({account.opening_date:%d/%m/%Y})."
        )


def apply_active_change(account: TreasuryAccount, was_active: bool) -> None:
    """Baja o reactivación: `account.is_active` ya trae el valor nuevo. Una cuenta que usa un medio de cobro
    no se desactiva. La baja guarda la fecha; la reactivación la borra."""
    if account.is_active == was_active:
        return
    if not account.is_active and CollectionRule.objects.filter(account=account, is_active=True).exists():
        raise TreasuryError(
            "No se puede desactivar: algún medio de cobro la usa. Cambialo primero en «Medios de cobro»."
        )
    account.deactivated_on = None if account.is_active else timezone.localdate()


# ── Movimientos ──────────────────────────────────────────────────────────────


def record_movement(
    account: TreasuryAccount,
    *,
    date: date,
    direction: str,
    amount,
    concept: Concept | None = None,
    method: str = "",
    reference: str = "",
    description: str = "",
    origin: str = Movement.Origin.MANUAL,
    user=None,
    counter_account_code: str = "",
    source_ref: str = "",
    source_key: str | None = None,
    transfer: FundsTransfer | None = None,
    reverses: Movement | None = None,
    reason: str = "",
    post_accounting: bool = True,
    check_account: bool = True,
    request=None,
) -> Movement:
    if direction not in Movement.Direction.values:
        raise TreasuryError("Elegí si es un ingreso o un egreso.")
    amount = money(amount)
    if amount <= 0:
        raise TreasuryError("El importe tiene que ser mayor a 0.")
    if date > timezone.localdate():
        raise TreasuryError("La fecha no puede ser futura.")
    if check_account:
        assert_usable(account, date)
    override = False
    if (
        post_accounting
        and origin in (Movement.Origin.MANUAL, Movement.Origin.IMPORT)
        and account.ledger_account_code
        and counter_account_code
    ):
        override = _gate_period(date, user, request, "movimiento de tesorería")
    if concept is not None and not concept.is_active and origin == Movement.Origin.MANUAL:
        raise TreasuryError(f"El concepto «{concept}» está inactivo.")
    movement = Movement.objects.create(
        account=account, date=date, direction=direction, amount=amount, concept=concept, method=method,
        reference=reference.strip(), description=description.strip()[:300], origin=origin,
        source_ref=source_ref, source_key=source_key, counter_account_code=counter_account_code.strip(),
        transfer=transfer, reverses=reverses, reason=reason, created_by=user if getattr(user, "pk", None) else None,
    )  # fmt: skip
    audit.record(
        user, "treasury.movement_created", movement, request=request,
        after={"cuenta": str(account), "tipo": direction, "importe": str(amount), "origen": origin},
    )  # fmt: skip
    if post_accounting and origin in (Movement.Origin.MANUAL, Movement.Origin.IMPORT):
        _post_accounting(movement, user, override_closed=override)
    return movement


def _post_accounting(movement: Movement, user, override_closed: bool = False) -> None:
    from apps.accounting import services as accounting

    if not accounting.enabled():
        return
    account = movement.account
    if not account.ledger_account_code or not movement.counter_account_code:
        return  # sin cuenta contable de tesorería o sin contrapartida no hay asiento que armar
    event_type = "cash_income" if movement.direction == Movement.Direction.IN else "cash_expense"
    accounting.post_event(
        accounting.AccountingEvent(
            event_type=event_type,
            source_key=f"treasury:movement:{movement.pk}",
            occurred_on=movement.date,
            description=(movement.description or str(movement.concept or "Movimiento de tesorería"))[:200],
            components={"amount": movement.amount},
            account_overrides={
                "caja": account.ledger_account_code,
                "cuenta_elegida": movement.counter_account_code,
            },
        ),
        user=user,
        override_closed=override_closed,
    )


def _reverse_accounting(source_key: str, reason: str, on_date: date, user, request=None) -> None:
    from apps.accounting import services as accounting

    if not accounting.enabled():
        return
    try:
        accounting.reverse_event(source_key, reason, on_date, user=user, request=request)
    except accounting.AccountingError:
        pass  # el movimiento no había generado asiento (o ya estaba revertido)


@transaction.atomic
def revert_movement(
    movement: Movement, *, reason: str, user, request=None, _allow_transfer_leg=False
) -> Movement:
    """Contramovimiento enlazado, con motivo obligatorio. El original no se toca."""
    reason = (reason or "").strip()
    if not reason:
        raise TreasuryError("El motivo es obligatorio.")
    movement = Movement.objects.select_for_update().select_related("account").get(pk=movement.pk)
    if movement.origin == Movement.Origin.REVERSAL:
        raise TreasuryError("Un contramovimiento no se revierte: cargá un movimiento nuevo.")
    if hasattr(movement, "reversal"):
        raise TreasuryError("Ese movimiento ya fue revertido.")
    if movement.transfer_id and not _allow_transfer_leg:
        raise TreasuryError("Es parte de una transferencia: revertí la transferencia completa.")
    if getattr(movement, "statement_line", None) is not None:
        raise TreasuryError("Está conciliado con el extracto: primero desconcilialo.")
    _gate_reversal(f"treasury:movement:{movement.pk}", user, request, "reversión de movimiento de tesorería")
    opposite = (
        Movement.Direction.OUT if movement.direction == Movement.Direction.IN else Movement.Direction.IN
    )
    counter = record_movement(
        movement.account, date=max(timezone.localdate(), movement.date), direction=opposite, amount=movement.amount,
        concept=system_concept(CONCEPT_REVERSAL), method=movement.method, reference=movement.reference,
        description=f"Reversión: {reason}"[:300], origin=Movement.Origin.REVERSAL, user=user, reverses=movement,
        reason=reason, transfer=movement.transfer, post_accounting=False, check_account=False, request=request,
    )  # fmt: skip
    audit.record(
        user, "treasury.movement_reverted", movement, request=request,
        before={"importe": str(movement.amount), "tipo": movement.direction}, after={"motivo": reason},
    )  # fmt: skip
    _reverse_accounting(f"treasury:movement:{movement.pk}", reason, counter.date, user, request)
    return counter


# ── Transferencias ───────────────────────────────────────────────────────────


@transaction.atomic
def add_transfer(
    source: TreasuryAccount,
    target: TreasuryAccount,
    *,
    date: date,
    amount,
    description: str = "",
    user,
    request=None,
) -> FundsTransfer:
    """Egreso en el origen e ingreso en el destino en la misma transacción: si falla una, no queda ninguna."""
    if source.pk == target.pk:
        raise TreasuryError("La cuenta de origen no puede ser igual a la de destino.")
    amount = money(amount)
    if amount <= 0:
        raise TreasuryError("El importe tiene que ser mayor a 0.")
    if source.currency != target.currency:
        raise TreasuryError("Las dos cuentas tienen que tener la misma moneda.")
    if date > timezone.localdate():
        raise TreasuryError("La fecha no puede ser futura.")
    assert_usable(source, date)
    assert_usable(target, date)
    override = False
    if source.ledger_account_code and target.ledger_account_code:
        override = _gate_period(date, user, request, "transferencia entre cuentas")
    transfer = FundsTransfer.objects.create(
        from_account=source, to_account=target, date=date, amount=amount, description=description.strip()[:300],
        created_by=user if getattr(user, "pk", None) else None,
    )  # fmt: skip
    concept = system_concept(CONCEPT_TRANSFER)
    text = f"Transferencia {source} → {target}" + (f": {description.strip()}" if description.strip() else "")
    for account, direction in ((source, Movement.Direction.OUT), (target, Movement.Direction.IN)):
        record_movement(
            account, date=date, direction=direction, amount=amount, concept=concept, description=text,
            origin=Movement.Origin.TRANSFER, user=user, transfer=transfer, post_accounting=False, request=request,
        )  # fmt: skip
    audit.record(
        user, "treasury.transfer_created", transfer, request=request,
        after={"origen": str(source), "destino": str(target), "importe": str(amount)},
    )  # fmt: skip
    _post_transfer_accounting(transfer, user, override_closed=override)
    return transfer


def _post_transfer_accounting(transfer: FundsTransfer, user, override_closed: bool = False) -> None:
    from apps.accounting import services as accounting

    if not accounting.enabled():
        return
    src, dst = transfer.from_account.ledger_account_code, transfer.to_account.ledger_account_code
    if not (src and dst):
        return
    accounting.post_event(
        accounting.AccountingEvent(
            event_type="funds_transfer",
            source_key=f"treasury:transfer:{transfer.pk}",
            occurred_on=transfer.date,
            description=f"Transferencia {transfer.from_account} → {transfer.to_account}"[:200],
            components={"amount": transfer.amount},
            account_overrides={"cuenta_origen": src, "cuenta_destino": dst},
        ),
        user=user,
        override_closed=override_closed,
    )


@transaction.atomic
def revert_transfer(transfer: FundsTransfer, *, reason: str, user, request=None) -> FundsTransfer:
    reason = (reason or "").strip()
    if not reason:
        raise TreasuryError("El motivo es obligatorio.")
    transfer = FundsTransfer.objects.select_for_update().get(pk=transfer.pk)
    if transfer.reverted_at:
        raise TreasuryError("Esa transferencia ya fue revertida.")
    _gate_reversal(f"treasury:transfer:{transfer.pk}", user, request, "reversión de transferencia")
    for leg in transfer.legs.filter(origin=Movement.Origin.TRANSFER).order_by("id"):
        revert_movement(leg, reason=reason, user=user, request=request, _allow_transfer_leg=True)
    transfer.reverted_at = timezone.now()
    transfer.reverted_by = user if getattr(user, "pk", None) else None
    transfer.revert_reason = reason[:300]
    transfer.save(update_fields=["reverted_at", "reverted_by", "revert_reason", "updated_at"])
    audit.record(user, "treasury.transfer_reverted", transfer, request=request, after={"motivo": reason})
    _reverse_accounting(f"treasury:transfer:{transfer.pk}", reason, timezone.localdate(), user, request)
    return transfer


# ── Medios de cobro ──────────────────────────────────────────────────────────


def collection_account(method: str) -> TreasuryAccount | None:
    rule = CollectionRule.objects.select_related("account").filter(method=method, is_active=True).first()
    return rule.account if rule else None


def live_payment_movement(ref: str) -> Movement | None:
    """El movimiento vigente (no revertido) de un cobro."""
    return (
        Movement.objects.filter(source_ref=ref, origin=Movement.Origin.PAYMENT, reversal__isnull=True)
        .select_related("account")
        .first()
    )


def record_collection(ref: str, *, method: str, amount, paid_on: date, description: str) -> Movement | None:
    """Ingreso por un cobro confirmado. Idempotente por `ref`: confirmar dos veces no duplica; si cambió la
    cuenta o el importe, revierte el anterior y deja el nuevo. Sin regla para el medio, no hace nada."""
    account = collection_account(method)
    if account is None:
        return None
    amount = money(amount)
    if amount <= 0:
        return None
    with transaction.atomic():
        current = live_payment_movement(ref)
        if current is not None:
            if current.account_id == account.pk and current.amount == amount:
                return current
            revert_movement(current, reason="Cambió el medio o el importe del cobro", user=None)
        n = Movement.objects.filter(source_ref=ref).count() + 1
        try:
            with transaction.atomic():
                return record_movement(
                    account, date=min(paid_on, timezone.localdate()), direction=Movement.Direction.IN, amount=amount,
                    concept=system_concept(CONCEPT_PAYMENT), method=_movement_method(method),
                    description=description, origin=Movement.Origin.PAYMENT, source_ref=ref,
                    source_key=f"{ref}:{n}", post_accounting=False,
                )  # fmt: skip
        except IntegrityError:  # otro proceso lo cargó al mismo tiempo
            return live_payment_movement(ref)


def revert_collection(ref: str, *, reason: str) -> Movement | None:
    current = live_payment_movement(ref)
    if current is None:
        return None
    return revert_movement(current, reason=reason, user=None)


def _movement_method(payment_method: str) -> str:
    return {"cash": "cash", "transfer": "transfer", "mercadopago": "other"}.get(payment_method, "other")
