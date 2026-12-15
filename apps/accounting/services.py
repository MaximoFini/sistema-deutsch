"""Motor de asientos por eventos (RC-02). Contrato en docs/contabilium/07-contabilidad.md §5.2.

Cada módulo llama a `post_event` dentro de la transacción de su operación. El motor:
- no hace nada si `ACCOUNTING_ENABLED` está apagado;
- es idempotente por `source_key`;
- nunca guarda un asiento con debe distinto de haber ni en un período cerrado;
- si algo falla (cuenta sin configurar, no cierra, período cerrado) NO rompe la operación: deja el evento en
  `PendingAccountingEvent`, avisa y se puede reprocesar.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts import roles
from apps.alerts import services as alerts
from apps.audit import services as audit
from apps.core.safe import MAX_MONEY

from .models import (
    Account,
    AccountingSettings,
    AccountRole,
    ChannelCostCenter,
    CostCenter,
    JournalEntry,
    JournalLine,
    PendingAccountingEvent,
    PostingRule,
)

logger = logging.getLogger(__name__)
CENT = Decimal("0.01")
MAX_ROUNDING = Decimal("0.05")


class AccountingError(Exception):
    """Un evento que no se puede convertir en asiento. El mensaje es para mostrar."""


class PeriodClosed(AccountingError):
    pass


@dataclass(frozen=True)
class AccountingEvent:
    event_type: str
    source_key: str
    occurred_on: date
    description: str
    components: dict[str, Decimal] = field(default_factory=dict)
    account_overrides: dict[str, str] = field(default_factory=dict)  # rol → código de cuenta
    cost_center: int | None = None
    currency: str = "ARS"
    exchange_rate: Decimal = Decimal(1)
    party: str = ""

    def to_payload(self) -> dict:
        return {
            "event_type": self.event_type,
            "source_key": self.source_key,
            "occurred_on": self.occurred_on.isoformat(),
            "description": self.description,
            "components": {k: str(v) for k, v in self.components.items()},
            "account_overrides": dict(self.account_overrides),
            "cost_center": self.cost_center,
            "currency": self.currency,
            "exchange_rate": str(self.exchange_rate),
            "party": self.party,
        }

    @classmethod
    def from_payload(cls, data: dict) -> AccountingEvent:
        return cls(
            event_type=data["event_type"],
            source_key=data["source_key"],
            occurred_on=date.fromisoformat(data["occurred_on"]),
            description=data["description"],
            components={k: Decimal(v) for k, v in data["components"].items()},
            account_overrides=data.get("account_overrides", {}),
            cost_center=data.get("cost_center"),
            currency=data.get("currency", "ARS"),
            exchange_rate=Decimal(data.get("exchange_rate", "1")),
            party=data.get("party", ""),
        )


def enabled() -> bool:
    return bool(getattr(settings, "ACCOUNTING_ENABLED", False))


def _money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


# ── Períodos y centros de costo ──────────────────────────────────────────────


def get_settings() -> AccountingSettings:
    obj, _ = AccountingSettings.objects.get_or_create(pk=1)
    return obj


def closed_message(limit: date) -> str:
    return f"El período está cerrado hasta {limit:%d/%m/%Y}. Pedile a un administrador."


def assert_open(on_date: date) -> None:
    """Falla si la fecha cae en un período cerrado (fecha de restricción de carga). Sin fecha cargada, no limita.

    Es el tope duro de lo automático (sin persona atrás): nadie lo saltea. Para lo que hace una persona
    (asiento manual, borrado, contraasiento) usar `check_period`, que deja pasar al Administrador.
    """
    limit = get_settings().restriction_date
    if limit and on_date <= limit:
        raise PeriodClosed(closed_message(limit))


def can_override_closed_period(user) -> bool:
    """Administrador (rol de apps/accounts/roles.py) o superusuario."""
    if not getattr(user, "is_authenticated", False):
        return False
    return bool(user.is_superuser or user.groups.filter(name=roles.ADMIN).exists())


def check_period(*dates: date, user, request=None, action: str = "", record: bool = True) -> bool:
    """Control de período para lo que hace una persona. Devuelve True si hubo que saltear el cierre.

    Quien no es Administrador no puede tocar nada con fecha igual o anterior a la de cierre (`PeriodClosed`).
    El Administrador pasa, y si `record` queda en auditoría (usar `record=False` solo para validar antes).
    """
    limit = get_settings().restriction_date
    closed = sorted({d for d in dates if d is not None and limit and d <= limit})
    if not closed:
        return False
    if not can_override_closed_period(user):
        raise PeriodClosed(closed_message(limit))
    if record:
        audit.record(
            user, "accounting.closed_period_override", None, request=request,
            after={
                "cierre": f"{limit:%d/%m/%Y}", "fechas": ", ".join(f"{d:%d/%m/%Y}" for d in closed),
                "operacion": action,
            },
        )  # fmt: skip
    return True


def cost_center_for_channel(channel_code: str) -> CostCenter | None:
    """Centro de costo que corresponde a un canal de venta (ML y Tiendanube → Online). Sin mapa, General."""
    mapping = (
        ChannelCostCenter.objects.select_related("cost_center").filter(channel_code=channel_code).first()
    )
    if mapping:
        return mapping.cost_center
    return CostCenter.objects.filter(name="General", parent__isnull=True).first()


# ── Armado del asiento ───────────────────────────────────────────────────────


def _resolve_account(role: str, overrides: dict[str, str]) -> Account:
    code = overrides.get(role)
    if code:
        account = Account.objects.filter(code=code).first()
        if account is None:
            raise AccountingError(f"La cuenta {code} (rol «{role}») no existe en el plan de cuentas.")
    else:
        mapping = AccountRole.objects.select_related("account").filter(role=role).first()
        if mapping is None or mapping.account is None:
            raise AccountingError(f"Falta configurar la cuenta del rol «{role}».")
        account = mapping.account
    if not account.is_active:
        raise AccountingError(f"La cuenta {account} está inactiva.")
    if not account.is_postable:
        raise AccountingError(f"La cuenta {account} es una carpeta: no recibe asientos.")
    return account


def build_lines(event: AccountingEvent) -> list[tuple[Account, Decimal, Decimal]]:
    """Líneas (cuenta, debe, haber) del evento. Valida la regla, las cuentas y que el asiento cierre."""
    rule = PostingRule.objects.filter(event_type=event.event_type, is_active=True).first()
    if rule is None:
        raise AccountingError(f"No hay regla de asiento para «{event.event_type}».")
    lines: list[tuple[Account, Decimal, Decimal]] = []
    for spec in rule.lines:
        amount = _money(event.components.get(spec["component"], 0) * event.exchange_rate)
        if amount == 0:
            continue
        if amount < 0:
            raise AccountingError(f"El importe «{spec['component']}» no puede ser negativo.")
        account = _resolve_account(spec["role"], event.account_overrides)
        lines.append(
            (
                account,
                amount if spec["side"] == "debit" else Decimal(0),
                amount if spec["side"] == "credit" else Decimal(0),
            )
        )
    if not lines:
        raise AccountingError("El evento no tiene importes: no hay nada que registrar.")
    debit = sum(d for _, d, _ in lines)
    credit = sum(c for _, _, c in lines)
    diff = debit - credit
    if diff != 0:
        if abs(diff) > MAX_ROUNDING:
            raise AccountingError(f"El asiento no cierra: debe {debit} y haber {credit}.")
        rounding = _resolve_account(
            "redondeo", event.account_overrides
        )  # diferencia de centavos por conversión
        lines.append((rounding, Decimal(0) if diff > 0 else -diff, diff if diff > 0 else Decimal(0)))
    return lines


def _write_entry(event, lines, *, version, user=None) -> JournalEntry:
    center = CostCenter.objects.filter(pk=event.cost_center).first() if event.cost_center else None
    entry = JournalEntry.objects.create(
        date=event.occurred_on, description=event.description[:300], origin=event.event_type,
        source_key=event.source_key, version=version, currency=event.currency,
        exchange_rate=event.exchange_rate, party=event.party[:200], created_by=user,
    )  # fmt: skip
    JournalLine.objects.bulk_create(
        JournalLine(
            entry=entry, account=account, debit=debit, credit=credit,
            cost_center=center if account.is_result else None,  # solo las cuentas de resultado llevan centro (R9)
        )
        for account, debit, credit in lines
    )  # fmt: skip
    return entry


def _live_entry(source_key: str) -> JournalEntry | None:
    return JournalEntry.objects.filter(source_key=source_key, status=JournalEntry.Status.POSTED).first()


def post_event(event: AccountingEvent, *, user=None, override_closed=False) -> JournalEntry | None:
    """Convierte un evento en asiento. Devuelve el asiento, o None si está apagado o quedó pendiente."""
    if not enabled():
        return None
    existing = _live_entry(event.source_key)
    if existing:
        return existing  # idempotente
    try:
        with transaction.atomic():  # si falla, no queda nada a medias y la operación que llamó sigue
            if not override_closed:  # solo lo pide quien ya pasó `check_period` siendo Administrador
                assert_open(event.occurred_on)
            lines = build_lines(event)
            last = (
                JournalEntry.objects.filter(source_key=event.source_key)
                .order_by("-version")
                .values_list("version", flat=True)
                .first()
            )
            entry = _write_entry(event, lines, version=(last or 0) + 1, user=user)
    except AccountingError as exc:
        _park(event, str(exc))
        return None
    PendingAccountingEvent.objects.filter(source_key=event.source_key, resolved_at__isnull=True).update(
        resolved_at=timezone.now()
    )
    return entry


def _park(event: AccountingEvent, error: str) -> None:
    pending, created = PendingAccountingEvent.objects.get_or_create(
        source_key=event.source_key,
        defaults={"event_type": event.event_type, "payload": event.to_payload(), "error": error[:400]},
    )
    if not created:
        pending.payload = event.to_payload()
        pending.error = error[:400]
        pending.attempts += 1
        pending.resolved_at = None
        pending.save()
    alerts.emit(
        "accounting.entry_pending",
        title=f"Un asiento quedó pendiente: {event.description[:100]}",
        body=error,
        link_url="/contabilidad/pendientes/",
        dedupe_key=f"accounting:{event.source_key}",
    )
    logger.warning("Asiento pendiente %s: %s", event.source_key, error)


@transaction.atomic
def reverse_event(source_key: str, reason: str, on_date: date, *, user=None, request=None) -> JournalEntry:
    """Contraasiento espejo del asiento vigente. El original queda `reversed` y no se edita.

    Con un usuario (una persona lo pidió) valen la fecha del contraasiento y la del original: si alguna cae en
    un período cerrado, solo el Administrador puede. Sin usuario (el sistema) el cierre es un tope duro.
    """
    original = _live_entry(source_key)
    if original is None:
        raise AccountingError("No hay un asiento vigente para ese evento.")
    if user is not None:
        check_period(on_date, original.date, user=user, request=request, action="contraasiento")
    else:
        assert_open(on_date)
    mirror = JournalEntry.objects.create(
        date=on_date, description=f"Reversión: {original.description}"[:300], origin=original.origin,
        reverses=original, reason=reason[:255], created_by=user, currency=original.currency,
        exchange_rate=original.exchange_rate, party=original.party,
    )  # fmt: skip
    JournalLine.objects.bulk_create(
        JournalLine(
            entry=mirror, account=ln.account, debit=ln.credit, credit=ln.debit, cost_center=ln.cost_center
        )
        for ln in original.lines.all()
    )
    original.status = JournalEntry.Status.REVERSED
    original.save(update_fields=["status"])
    return mirror


@dataclass
class ReprocessReport:
    posted: int = 0
    still_pending: int = 0
    errors: list[str] = field(default_factory=list)


def reprocess(source_keys=None, *, user=None) -> ReprocessReport:
    """Reintenta los eventos pendientes (por ejemplo, después de configurar una cuenta)."""
    report = ReprocessReport()
    qs = PendingAccountingEvent.objects.filter(resolved_at__isnull=True)
    if source_keys is not None:
        qs = qs.filter(source_key__in=list(source_keys))
    for pending in qs:
        entry = post_event(AccountingEvent.from_payload(pending.payload), user=user)
        if entry:
            report.posted += 1
        else:
            report.still_pending += 1
            pending.refresh_from_db()
            report.errors.append(f"{pending.source_key}: {pending.error}")
    if report.posted and user is not None:
        audit.record(
            user,
            "accounting.reprocessed",
            None,
            after={"registrados": report.posted, "pendientes": report.still_pending},
        )
    return report


# ── Asientos manuales ────────────────────────────────────────────────────────


@transaction.atomic
def create_manual_entry(
    *, on_date, description, lines, user, as_template=False, request=None
) -> JournalEntry:
    """Asiento manual. `lines`: lista de (cuenta, debe, haber, centro_o_None). Valida R1, R2, R3 y R9."""
    if not as_template:
        check_period(on_date, user=user, request=request, action="asiento manual")
    if len(lines) < 2:
        raise AccountingError("Un asiento necesita al menos dos líneas.")
    debit = credit = Decimal(0)
    clean = []
    for account, d, c, center in lines:
        try:
            d, c = Decimal(d or 0), Decimal(c or 0)
        except (InvalidOperation, ValueError, TypeError):
            raise AccountingError(f"La línea de {account} tiene un importe que no es un número.") from None
        if not d.is_finite() or not c.is_finite():
            raise AccountingError(f"La línea de {account} tiene un importe que no es un número.")
        if d < 0 or c < 0:
            raise AccountingError(
                f"La línea de {account} tiene un importe negativo: usá el otro lado del asiento."
            )
        if d > MAX_MONEY or c > MAX_MONEY:
            raise AccountingError(f"La línea de {account} tiene un importe demasiado grande.")
        d, c = _money(d), _money(c)
        if (d > 0) == (c > 0):
            raise AccountingError(f"La línea de {account} tiene que tener solo debe o solo haber.")
        if not account.is_postable:
            raise AccountingError(f"La cuenta {account} es una carpeta: no recibe asientos.")
        if not account.allows_manual:
            raise AccountingError(f"La cuenta {account} solo la usan los asientos automáticos.")
        if center and not account.is_result:
            raise AccountingError(f"El centro de costo solo va en cuentas de resultado ({account}).")
        debit, credit = debit + d, credit + c
        clean.append((account, d, c, center))
    if debit != credit:
        raise AccountingError(f"El asiento no cierra: debe {debit} y haber {credit}.")
    entry = JournalEntry.objects.create(
        date=on_date, description=description[:300], origin="manual_entry", is_manual=True,
        is_template=as_template, created_by=user,
    )  # fmt: skip
    JournalLine.objects.bulk_create(
        JournalLine(entry=entry, account=a, debit=d, credit=c, cost_center=cc) for a, d, c, cc in clean
    )
    audit.record(
        user,
        "accounting.manual_entry_created",
        entry,
        request=request,
        after={"lineas": len(clean), "total": str(debit)},
    )
    return entry


@transaction.atomic
def delete_manual_entry(entry: JournalEntry, *, user, request=None) -> None:
    if not entry.is_manual:
        raise AccountingError("Los asientos automáticos no se borran: se revierten.")
    if not entry.is_template:
        check_period(entry.date, user=user, request=request, action="borrado de asiento manual")
    audit.record(
        user, "accounting.manual_entry_deleted", entry, request=request, before={"leyenda": entry.description}
    )
    entry.delete()


# ── Centros de costo ─────────────────────────────────────────────────────────


def delete_cost_center(center: CostCenter, *, user, request=None) -> None:
    """No se borra un centro con ítems ni uno con movimientos (como en Contabilium)."""
    if center.items.exists():
        raise AccountingError("El centro tiene ítems: borrá primero los ítems.")
    if center.lines.exists() or center.channels.exists():
        raise AccountingError("El centro tiene movimientos o canales asignados: no se puede borrar.")
    audit.record(
        user,
        "accounting.cost_center_changed",
        center,
        request=request,
        before={"nombre": center.name},
        after={"borrado": True},
    )
    center.delete()
