"""Datos del panel de plataforma de KEI Software: salud, rendimiento y altas de usuarios.

Cada bloque se arma por separado y nunca rompe la pantalla: si una consulta falla, ese bloque
muestra «no disponible» y el resto sigue.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)


def _rows(sql: str, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def _safe(label: str, func):
    try:
        return func()
    except Exception:  # noqa: BLE001
        logger.warning("Plataforma KEI: no se pudo calcular «%s»", label, exc_info=True)
        return None


def database() -> dict:
    def build():
        started = timezone.now()
        _rows("SELECT 1")
        ping_ms = round((timezone.now() - started).total_seconds() * 1000, 1)
        size = _rows("SELECT pg_size_pretty(pg_database_size(current_database()))")[0][0]
        conns = _rows(
            "SELECT count(*) FILTER (WHERE state = 'active'), count(*) FROM pg_stat_activity "
            "WHERE datname = current_database()"
        )[0]
        hit = _rows(
            "SELECT round(100.0 * sum(blks_hit) / NULLIF(sum(blks_hit) + sum(blks_read), 0), 1) "
            "FROM pg_stat_database WHERE datname = current_database()"
        )[0][0]
        tables = _rows(
            "SELECT relname, pg_size_pretty(pg_total_relation_size(relid)), n_live_tup, n_dead_tup, "
            "last_autoanalyze, last_analyze FROM pg_stat_user_tables "
            "ORDER BY pg_total_relation_size(relid) DESC LIMIT 8"
        )
        long_running = _rows(
            "SELECT pid, round(extract(epoch FROM now() - query_start)::numeric, 1), left(query, 120) "
            "FROM pg_stat_activity WHERE datname = current_database() AND state = 'active' "
            "AND pid <> pg_backend_pid() AND now() - query_start > interval '5 seconds' "
            "ORDER BY query_start LIMIT 5"
        )
        return {
            "ping_ms": ping_ms,
            "size": size,
            "active_connections": conns[0],
            "total_connections": conns[1],
            "cache_hit": hit,
            "tables": [
                {
                    "name": r[0],
                    "size": r[1],
                    "live": r[2],
                    "dead": r[3],
                    "analyzed": r[4] or r[5],
                    "needs_analyze": (r[4] is None and r[5] is None)
                    or (r[3] or 0) > max(1000, (r[2] or 0) * 0.2),
                }
                for r in tables
            ],
            "long_running": [{"pid": r[0], "seconds": r[1], "query": r[2]} for r in long_running],
        }

    return _safe("base de datos", build) or {}


def queue() -> dict:
    def build():
        rows = _rows("SELECT status, count(*) FROM procrastinate_jobs GROUP BY status")
        counts = {status: n for status, n in rows}
        oldest = _rows(
            "SELECT extract(epoch FROM now() - min(scheduled_at)) FROM procrastinate_jobs "
            "WHERE status = 'todo' AND scheduled_at < now()"
        )[0][0]
        return {
            "todo": counts.get("todo", 0),
            "doing": counts.get("doing", 0),
            "failed": counts.get("failed", 0),
            "oldest_wait_min": round(float(oldest) / 60, 1) if oldest else 0,
        }

    return _safe("cola de tareas", build) or {}


def worker() -> dict:
    from apps.core.models import WorkerHeartbeat

    def build():
        beat = WorkerHeartbeat.objects.filter(name="default").first()
        if beat is None:
            return {"alive": False, "age_min": None}
        age = timezone.now() - beat.beat_at
        return {"alive": age < timedelta(minutes=10), "age_min": round(age.total_seconds() / 60, 1)}

    return _safe("worker", build) or {"alive": False, "age_min": None}


def channels() -> list[dict]:
    from apps.integrations.models import Channel, InboundEvent, SyncRun

    def build():
        out = []
        for channel in Channel.objects.exclude(code__in=["manual", "mayorista", "contabilium"]).order_by(
            "code"
        ):
            last = SyncRun.objects.filter(channel=channel).order_by("-started_at").first()
            failed = InboundEvent.objects.filter(channel=channel, status=InboundEvent.Status.FAILED).count()
            out.append(
                {
                    "code": channel.code,
                    "name": channel.name,
                    "last_status": last.status if last else "",
                    "last_at": last.started_at if last else None,
                    "failed_events": failed,
                }
            )
        return out

    return _safe("canales", build) or []


def usage(hours: int = 24) -> dict:
    from apps.core.models import UsageEvent

    def build():
        since = timezone.now() - timedelta(hours=hours)
        pages = UsageEvent.objects.filter(kind=UsageEvent.Kind.PAGE, created_at__gte=since)
        errors = UsageEvent.objects.filter(kind=UsageEvent.Kind.SERVER_ERROR, created_at__gte=since).count()
        slow = _rows(
            "SELECT screen, count(*), round(avg(duration_ms)), "
            "round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms)) "
            "FROM core_usageevent WHERE kind = 'page' AND created_at >= %s AND screen <> '' "
            "GROUP BY screen HAVING count(*) >= 3 ORDER BY 4 DESC LIMIT 8",
            [since],
        )
        return {
            "hours": hours,
            "pages": pages.count(),
            "server_errors": errors,
            "slowest": [{"screen": r[0], "n": r[1], "avg": r[2], "p95": r[3]} for r in slow],
        }

    return _safe("uso", build) or {}


def snapshot() -> dict:
    return {
        "database": database(),
        "queue": queue(),
        "worker": worker(),
        "channels": channels(),
        "usage": usage(),
        "checked_at": timezone.now(),
    }


def access_link(user, request) -> str:
    """Enlace de un solo uso para que la persona elija su contraseña (no se guarda en ningún lado)."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    path = reverse("accounts:password_reset_confirm", kwargs={"uidb64": uid, "token": token})
    return request.build_absolute_uri(path) if request else path


def link_hours() -> int:
    return settings.PASSWORD_RESET_TIMEOUT // 3600
