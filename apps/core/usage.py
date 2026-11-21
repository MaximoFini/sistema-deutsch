"""Registro de uso del panel en producción (M10-01, DDEV-68).

Mide lo que hace falta para comparar el front nuevo contra el de antes, sin datos personales:
pantallas abiertas (y cuánto tardó el servidor), uso del buscador, formularios con errores y errores
del sistema. Las alertas no se registran acá: su tasa de lectura sale de `alerts.AlertReceipt`.

Nada de esto puede romper una pantalla: cualquier falla al registrar se loguea y se sigue.
Se apaga con USAGE_METRICS_ENABLED=False.
"""

from __future__ import annotations

import logging
import time
from datetime import timedelta

from django.conf import settings
from django.db.models import Avg, Count, F, Q
from django.utils import timezone

logger = logging.getLogger(__name__)

# Fragmentos que se refrescan solos (campana, contadores) y archivos: no son «abrir una pantalla».
SKIP_PREFIXES = (
    "/static/",
    "/media/",
    "/health/",
    "/hooks/",
    "/soporte/",
    "/avisos/campana/",
    "/ml/contadores/",
)


def enabled() -> bool:
    return bool(getattr(settings, "USAGE_METRICS_ENABLED", False))


def _role(user) -> str:
    try:
        group = user.groups.first()
    except Exception:  # noqa: BLE001
        return ""
    return group.name if group else ("superusuario" if user.is_superuser else "")


def _layout(user, request=None) -> str:
    from apps.accounts.models import preference_for

    return "v2" if preference_for(user, getattr(request, "session", None)).ui_v2 else "v1"


def record(
    kind: str,
    request=None,
    *,
    screen: str = "",
    duration_ms: int = 0,
    status_code: int = 200,
    detail: str = "",
    count: int | None = None,
) -> None:
    """Guarda un evento. Nunca lanza: si falla, queda en el log y la pantalla sigue."""
    if not enabled():
        return
    from .models import UsageEvent

    try:
        user = getattr(request, "user", None)
        UsageEvent.objects.create(
            kind=kind,
            screen=screen[:40],
            role=_role(user)[:40] if user is not None and user.is_authenticated else "",
            layout=_layout(user, request) if user is not None and user.is_authenticated else "",
            duration_ms=max(0, min(int(duration_ms), 2_000_000_000)),
            status_code=status_code,
            detail=detail[:200],
            count=count,
        )
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo registrar el evento de uso %s", kind)


def screen_for(path: str) -> str:
    from .navigation import item_for_path

    item = item_for_path(path)
    return item.key if item else "otra"


class UsageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        response = self.get_response(request)
        if enabled():
            try:
                self._after(request, response, int((time.perf_counter() - start) * 1000))
            except Exception:  # noqa: BLE001
                logger.exception("Falló el registro de uso")
        return response

    def process_template_response(self, request, response):
        # Formulario re-mostrado con errores: guardamos el NOMBRE del formulario y de los campos, nunca valores.
        if request.method == "POST" and enabled():
            form = (response.context_data or {}).get("form") if hasattr(response, "context_data") else None
            if form is not None and getattr(form, "errors", None):
                fields = sorted(form.errors.keys())
                request._usage_form_error = f"{type(form).__name__}: {', '.join(fields)}"
        return response

    def _after(self, request, response, ms: int) -> None:
        from apps.accounts.mixins import is_store_customer

        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or is_store_customer(user):
            return
        path = request.path
        if path.startswith(SKIP_PREFIXES) or path.startswith("/" + settings.WHOLESALE_PATH.strip("/") + "/"):
            return
        status = response.status_code
        if status >= 500:
            record("server_error", request, screen=screen_for(path), duration_ms=ms, status_code=status)
            return
        if getattr(request, "_usage_form_error", None):
            record(
                "form_error",
                request,
                screen=screen_for(path),
                duration_ms=ms,
                detail=request._usage_form_error,
            )
            return
        if request.method != "GET" or status != 200 or getattr(request, "htmx", False):
            return
        if "text/html" not in response.get("Content-Type", "") or request.GET.get("fragmento"):
            return
        record("page", request, screen=screen_for(path), duration_ms=ms)


def purge_old_events() -> int:
    from .models import UsageEvent

    cutoff = timezone.now() - timedelta(days=getattr(settings, "USAGE_RETENTION_DAYS", 180))
    deleted, _ = UsageEvent.objects.filter(created_at__lt=cutoff).delete()
    return deleted


# ── Lecturas para el panel de métricas ──────────────────────────────────────────


def _percentile(values: list[int], pct: float) -> int:
    if not values:
        return 0
    values = sorted(values)
    idx = min(len(values) - 1, max(0, round(pct * (len(values) - 1))))
    return values[idx]


def summary(days: int = 30) -> dict:
    """Las métricas de propuesta-front.md §12.2 que se pueden medir sin observar a nadie."""
    from apps.alerts.models import AlertReceipt

    from .models import UsageEvent
    from .navigation import all_items

    since = timezone.now() - timedelta(days=days)
    events = UsageEvent.objects.filter(created_at__gte=since)
    labels = {i.key: i.label for i in all_items()}
    labels["otra"] = "Otras pantallas"

    screens = []
    for row in (
        events.filter(kind="page")
        .values("screen")
        .annotate(n=Count("id"), avg=Avg("duration_ms"))
        .order_by("-n")
    ):
        durations = list(
            events.filter(kind="page", screen=row["screen"]).values_list("duration_ms", flat=True)[:5000]
        )
        screens.append(
            {
                "key": row["screen"],
                "label": labels.get(row["screen"], row["screen"]),
                "views": row["n"],
                "p50": _percentile(durations, 0.5),
                "p95": _percentile(durations, 0.95),
            }
        )

    searches = events.filter(kind="search")
    search_total = searches.count()
    search_empty = searches.filter(count=0).count()
    search_durations = list(searches.values_list("duration_ms", flat=True)[:5000])

    by_layout = {
        row["layout"] or "—": row["n"]
        for row in events.filter(kind="page").values("layout").annotate(n=Count("id"))
    }
    by_role = list(events.filter(kind="page").values("role").annotate(n=Count("id")).order_by("-n"))
    form_errors = list(
        events.filter(kind="form_error")
        .values("screen", "detail")
        .annotate(n=Count("id"))
        .order_by("-n")[:15]
    )
    for row in form_errors:
        row["label"] = labels.get(row["screen"], row["screen"])
    server_errors = events.filter(kind="server_error").count()

    # Avisos: cuántos se recibieron, cuántos se leyeron y cuántos se leyeron dentro de las 24 h.
    # «Leído» es lo único que el sistema sabe hoy; si llevó a una acción no queda registrado (ver doc).
    receipts = AlertReceipt.objects.filter(alert__created_at__gte=since)
    alerts = list(
        receipts.values("alert__alert_type__name", "alert__alert_type__severity")
        .annotate(
            received=Count("id"),
            read=Count("id", filter=Q(read_at__isnull=False)),
            read_24h=Count(
                "id",
                filter=Q(read_at__isnull=False, read_at__lte=F("alert__created_at") + timedelta(hours=24)),
            ),
        )
        .order_by("-received")
    )
    for row in alerts:
        row["read_pct"] = round(100 * row["read"] / row["received"]) if row["received"] else 0
        row["read_24h_pct"] = round(100 * row["read_24h"] / row["received"]) if row["received"] else 0

    return {
        "days": days,
        "enabled": enabled(),
        "retention_days": getattr(settings, "USAGE_RETENTION_DAYS", 180),
        "total_events": events.count(),
        "screens": screens,
        "search": {
            "total": search_total,
            "empty": search_empty,
            "empty_pct": round(100 * search_empty / search_total) if search_total else 0,
            "p50": _percentile(search_durations, 0.5),
            "p95": _percentile(search_durations, 0.95),
        },
        "by_layout": by_layout,
        "by_role": by_role,
        "form_errors": form_errors,
        "server_errors": server_errors,
        "alerts": alerts,
    }
