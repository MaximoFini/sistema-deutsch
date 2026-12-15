"""Extracto bancario y conciliación (RC-11, T4).

Importación de CSV en dos pasos: `parse_statement` lee y valida cada fila (OK o ERROR, sin guardar nada) e
`import_statement` graba solo si todas dan OK. Importar dos veces el mismo extracto no duplica: la clave de cada
línea es cuenta + fecha + importe + referencia (con un número de orden si el archivo repite la combinación).

Columnas (la primera fila es el encabezado; punto y coma o coma; importes con coma o punto decimal):
Fecha, Concepto, Importe (con signo, o sin signo más la columna Tipo: ingreso o egreso), Referencia (también
«Ticket» o «Nro Ref»), Categoría, Observaciones. También se entiende un extracto con columnas Débito y Crédito.
Las demás columnas del formato de Contabilium (Banco, Cuenta contable, Medio de pago, Tipo de cambio) se ignoran.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.core.safe import to_decimal

from . import services
from .models import Concept, Movement, StatementImport, StatementLine, TreasuryAccount
from .services import TreasuryError

MAX_BYTES = 1_000_000
MAX_ROWS = 5000
MATCH_DAYS = 3

COLUMNS = {
    "fecha": {"fecha", "fecha de operacion"},
    "concepto": {"concepto", "descripcion", "detalle", "leyenda"},
    "importe": {"importe", "monto"},
    "tipo": {"tipo", "tipo de movimiento", "tipo movimiento"},
    "referencia": {"referencia", "nro ref", "nro de ref", "ticket", "nro de ticket", "comprobante"},
    "categoria": {"categoria"},
    "observaciones": {"observaciones", "observacion"},
    "debito": {"debito", "debitos", "debe"},
    "credito": {"credito", "creditos", "haber"},
}
INCOME_WORDS = {"ingreso", "credito"}
EXPENSE_WORDS = {"egreso", "debito"}


class StatementError(TreasuryError):
    """El archivo no se puede leer o tiene filas con error."""


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", text).strip()


def decode(raw: bytes) -> str:
    if len(raw) > MAX_BYTES:
        raise StatementError("El archivo pesa más de 1 MB. Dividilo por períodos y probá de nuevo.")
    if not raw.strip():
        raise StatementError("El archivo está vacío.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def parse_amount(text: str) -> Decimal:
    value = (text or "").strip().replace("$", "").replace(" ", "")
    if not value:
        raise ValueError("falta el importe")
    sign = -1 if value.startswith("-") or (value.startswith("(") and value.endswith(")")) else 1
    value = value.strip("-+()")
    if "," in value and "." in value:
        decimal_sep = "," if value.rfind(",") > value.rfind(".") else "."
        thousand = "." if decimal_sep == "," else ","
        value = value.replace(thousand, "").replace(decimal_sep, ".")
    elif "," in value:
        value = value.replace(",", ".") if value.count(",") == 1 else value.replace(",", "")
    elif value.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", value):
        value = value.replace(".", "")  # 1.234 y 1.234.567 son miles; 12.5 es decimal
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"«{text}» no es un importe") from None
    if to_decimal(number, allow_negative=True) is None:  # NaN, infinito o más grande que el campo
        raise ValueError(f"«{text}» no es un importe válido (demasiado grande o no numérico)")
    if number != number.quantize(Decimal("0.01")):
        raise ValueError(f"«{text}» no es un importe válido (máximo dos decimales)")
    return sign * number.quantize(Decimal("0.01"))


def parse_date(text: str) -> date:
    value = (text or "").strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"«{value}» no es una fecha (usá dd/mm/aaaa)" if value else "falta la fecha")


@dataclass
class Row:
    number: int  # número de fila del archivo (el encabezado es la 1)
    date: date | None = None
    description: str = ""
    reference: str = ""
    category: str = ""
    amount: Decimal | None = None
    errors: list[str] = field(default_factory=list)
    dedupe_key: str = ""

    @property
    def ok(self) -> bool:
        return not self.errors


def check_size(text: str) -> None:
    if len(text.encode("utf-8", "ignore")) > MAX_BYTES:
        raise StatementError("El archivo pesa más de 1 MB. Dividilo por períodos y probá de nuevo.")


def parse_statement(text: str) -> list[Row]:
    """Lee y valida todas las filas sin guardar nada. Lanza StatementError si el CSV no se puede leer."""
    check_size(text)
    try:
        return _parse_statement(text)
    except csv.Error as exc:
        raise StatementError(f"El CSV está mal formado ({exc}). Revisá el archivo y volvé a subirlo.") from None


def _parse_statement(text: str) -> list[Row]:
    first = text.lstrip("﻿").splitlines()[0] if text.strip() else ""
    delimiter = ";" if first.count(";") >= first.count(",") and ";" in first else ","
    reader = csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration:
        raise StatementError("El archivo está vacío.") from None
    index: dict[str, int] = {}
    for i, name in enumerate(header):
        key = _norm(name)
        for column, aliases in COLUMNS.items():
            if key in aliases and column not in index:
                index[column] = i
    for required in ("fecha", "concepto"):
        if required not in index:
            raise StatementError(f"Falta la columna «{required.capitalize()}» en la primera fila.")
    if "importe" not in index and not ({"debito", "credito"} & set(index)):
        raise StatementError("Falta la columna «Importe» (o «Débito» y «Crédito») en la primera fila.")

    def cell(row, column):
        i = index.get(column)
        return row[i].strip() if i is not None and i < len(row) else ""

    rows: list[Row] = []
    seen: dict[str, int] = {}
    today = timezone.localdate()
    for n, raw in enumerate(reader, start=2):
        if not any(c.strip() for c in raw):
            continue
        if len(rows) >= MAX_ROWS:
            raise StatementError(f"El archivo tiene más de {MAX_ROWS} filas. Dividilo por períodos.")
        row = Row(number=n, description=cell(raw, "concepto")[:300], reference=cell(raw, "referencia")[:100],
                  category=cell(raw, "categoria")[:100])  # fmt: skip
        try:
            row.date = parse_date(cell(raw, "fecha"))
            if row.date > today:
                row.errors.append("la fecha es futura")
        except ValueError as exc:
            row.errors.append(str(exc))
        try:
            row.amount = _row_amount(cell, raw, index)
        except ValueError as exc:
            row.errors.append(str(exc))
        if not row.description:
            row.errors.append("falta el concepto")
        if row.ok:
            base = f"{row.date.isoformat()}|{row.amount}|{row.reference.lower()}"
            seen[base] = seen.get(base, 0) + 1
            row.dedupe_key = base if seen[base] == 1 else f"{base}|#{seen[base]}"
        rows.append(row)
    if not rows:
        raise StatementError("El archivo no tiene filas para importar.")
    return rows


def _row_amount(cell, raw, index) -> Decimal:
    if "importe" in index:
        amount = parse_amount(cell(raw, "importe"))
        kind = _norm(cell(raw, "tipo"))
        if kind:
            if amount < 0:
                raise ValueError("con la columna Tipo el importe va sin signo")
            if kind in INCOME_WORDS:
                pass
            elif kind in EXPENSE_WORDS:
                amount = -amount
            else:
                raise ValueError(f"el tipo «{cell(raw, 'tipo')}» no es ingreso ni egreso")
    else:
        credit = parse_amount(cell(raw, "credito")) if cell(raw, "credito") else Decimal(0)
        debit = parse_amount(cell(raw, "debito")) if cell(raw, "debito") else Decimal(0)
        amount = abs(credit) - abs(debit)
    if amount == 0:
        raise ValueError("el importe no puede ser 0")
    return amount


@transaction.atomic
def import_statement(
    account: TreasuryAccount, text: str, *, file_name: str, user, request=None
) -> StatementImport:
    """Graba solo si todas las filas están bien. Las líneas que ya estaban (misma clave) se omiten."""
    TreasuryAccount.objects.select_for_update().get(pk=account.pk)  # un solo import por cuenta a la vez
    rows = parse_statement(text)
    errors = [r for r in rows if not r.ok]
    if errors:
        first = errors[0]
        raise StatementError(
            f"{len(errors)} fila(s) con error: no se importó nada. Primero, fila {first.number}: {first.errors[0]}."
        )
    existing = set(StatementLine.objects.filter(account=account).values_list("dedupe_key", flat=True))
    imp = StatementImport.objects.create(
        account=account, file_name=file_name[:200], total_rows=len(rows),
        created_by=user if getattr(user, "pk", None) else None,
    )  # fmt: skip
    new = [
        StatementLine(
            account=account, statement=imp, date=r.date, description=r.description, reference=r.reference,
            category=r.category, amount=r.amount, dedupe_key=r.dedupe_key,
        )
        for r in rows
        if r.dedupe_key not in existing
    ]  # fmt: skip
    StatementLine.objects.bulk_create(new, ignore_conflicts=True)
    imp.imported_rows = len(new)
    imp.skipped_rows = len(rows) - len(new)
    imp.save(update_fields=["imported_rows", "skipped_rows", "updated_at"])
    audit.record(
        user, "treasury.statement_imported", imp, request=request,
        after={"cuenta": str(account), "archivo": file_name, "nuevas": len(new), "repetidas": imp.skipped_rows},
    )  # fmt: skip
    return imp


# ── Conciliación ─────────────────────────────────────────────────────────────


def _free_movements(account: TreasuryAccount):
    """Movimientos de la cuenta que todavía se pueden conciliar: vigentes y sin línea de extracto."""
    return Movement.objects.filter(
        account=account, statement_line__isnull=True, reversal__isnull=True
    ).exclude(origin=Movement.Origin.REVERSAL)


def _matches(line: StatementLine, movement: Movement) -> bool:
    return (
        movement.signed_amount == line.amount
        and abs((movement.date - line.date).days) <= MATCH_DAYS
        and movement.account_id == line.account_id
    )


def overview(account: TreasuryAccount, limit: int = 300) -> dict:
    """Líneas sin conciliar con sus movimientos candidatos, y movimientos sin línea."""
    lines = list(
        StatementLine.objects.filter(account=account, movement__isnull=True).order_by("date", "id")[:limit]
    )
    moves = list(_free_movements(account).order_by("date", "id"))
    candidates = {line.pk: [m for m in moves if _matches(line, m)] for line in lines}
    taken: dict[int, int] = {}
    for found in candidates.values():
        for m in found:
            taken[m.pk] = taken.get(m.pk, 0) + 1
    return {
        "lines": [
            {
                "line": line,
                "candidates": candidates[line.pk],
                "sure": len(candidates[line.pk]) == 1 and taken[candidates[line.pk][0].pk] == 1,
            }
            for line in lines
        ],  # fmt: skip
        "movements": moves,
        "reconciled": StatementLine.objects.filter(account=account, movement__isnull=False).count(),
    }


@transaction.atomic
def reconcile(line: StatementLine, movement: Movement, *, user, request=None) -> StatementLine:
    line = StatementLine.objects.select_for_update().get(pk=line.pk)
    movement = Movement.objects.select_for_update().get(pk=movement.pk)
    if line.movement_id:
        raise TreasuryError("Esa línea del extracto ya está conciliada.")
    if line.account_id != movement.account_id:
        raise TreasuryError("El movimiento y la línea son de cuentas distintas.")
    if movement.origin == Movement.Origin.REVERSAL or hasattr(movement, "reversal"):
        raise TreasuryError("Ese movimiento está revertido o es un contramovimiento: no se concilia.")
    if StatementLine.objects.filter(movement=movement).exists():
        raise TreasuryError("Ese movimiento ya está conciliado con otra línea.")
    if movement.signed_amount != line.amount:
        raise TreasuryError(
            f"El importe no coincide: el extracto dice {line.amount} y el movimiento {movement.signed_amount}."
        )
    line.movement = movement
    line.reconciled_at = timezone.now()
    line.reconciled_by = user if getattr(user, "pk", None) else None
    line.save(update_fields=["movement", "reconciled_at", "reconciled_by"])
    audit.record(
        user, "treasury.reconciled", line, request=request,
        after={"movimiento": movement.pk, "importe": str(line.amount)},
    )  # fmt: skip
    return line


@transaction.atomic
def unreconcile(line: StatementLine, *, user, request=None) -> StatementLine:
    line = StatementLine.objects.select_for_update().get(pk=line.pk)
    if not line.movement_id:
        raise TreasuryError("Esa línea no está conciliada.")
    before = {"movimiento": line.movement_id}
    line.movement = None
    line.reconciled_at = None
    line.reconciled_by = None
    line.save(update_fields=["movement", "reconciled_at", "reconciled_by"])
    audit.record(user, "treasury.unreconciled", line, request=request, before=before)
    return line


@transaction.atomic
def auto_reconcile(account: TreasuryAccount, *, user, request=None) -> int:
    """Concilia solo los pares sin ambigüedad: mismo importe, hasta 3 días de diferencia y un único candidato
    de los dos lados."""
    done = 0
    for item in overview(account, limit=MAX_ROWS)["lines"]:
        if item["sure"]:
            reconcile(item["line"], item["candidates"][0], user=user, request=request)
            done += 1
    return done


@transaction.atomic
def movement_from_line(
    line: StatementLine, *, concept: Concept | None, user, counter_account_code: str = "", request=None
) -> Movement:
    """Para lo que está en el banco y no en el sistema (comisiones, impuestos): crea el movimiento y concilia."""
    line = StatementLine.objects.select_for_update().select_related("account").get(pk=line.pk)
    if line.movement_id:
        raise TreasuryError("Esa línea del extracto ya está conciliada.")
    movement = services.record_movement(
        line.account, date=line.date, direction=Movement.Direction.IN if line.amount > 0 else Movement.Direction.OUT,
        amount=abs(line.amount), concept=concept, reference=line.reference,
        description=line.description or line.category, origin=Movement.Origin.IMPORT, user=user,
        counter_account_code=counter_account_code, request=request,
    )  # fmt: skip
    reconcile(line, movement, user=user, request=request)
    return movement
