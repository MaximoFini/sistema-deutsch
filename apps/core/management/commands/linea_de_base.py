"""Línea de base del panel (M10-01, DDEV-68): lo que se puede medir sin observar a nadie.

    uv run python manage.py linea_de_base --email admin@deutsch.local

1. Avisos de los últimos N días por tipo: recibidos, leídos y leídos dentro de las 24 h.
2. Tiempo de respuesta en el servidor de Hoy, Pedidos, Preparar y Despacho (3 repeticiones), con el
   usuario indicado. Es el tiempo de Django en ESTA máquina: no incluye la red ni el navegador.

Las pruebas con personas (tareas cronometradas por rol, en la computadora de Deutsch) quedaron fuera
por decisión del 21/11/2026; ver docs/ux/linea-de-base.md.
"""

import time
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, F, Q
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

SCREENS = (
    ("Hoy", "core:home"),
    ("Pedidos", "sales:list"),
    ("Preparar", "sales:prepare"),
    ("Despacho", "sales:dispatch"),
)


class Command(BaseCommand):
    help = "Mide la línea de base del panel: avisos por tipo y tiempos de las pantallas clave."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="Usuario interno con el que se abren las pantallas.")
        parser.add_argument("--dias", type=int, default=30)
        parser.add_argument("--repeticiones", type=int, default=3)

    def handle(self, *args, **opts):
        from apps.accounts.models import User
        from apps.alerts.models import AlertReceipt

        since = timezone.now() - timedelta(days=opts["dias"])
        self.stdout.write(f"## Avisos de los últimos {opts['dias']} días\n")
        self.stdout.write("| Tipo | Nivel | Recibidos | Leídos | Leídos en 24 h |\n|---|---|---:|---:|---:|")
        rows = (
            AlertReceipt.objects.filter(alert__created_at__gte=since)
            .values("alert__alert_type__name", "alert__alert_type__severity")
            .annotate(
                n=Count("id"),
                read=Count("id", filter=Q(read_at__isnull=False)),
                fast=Count("id", filter=Q(read_at__lte=F("alert__created_at") + timedelta(hours=24))),
            )
            .order_by("-n")
        )
        for r in rows:
            self.stdout.write(
                f"| {r['alert__alert_type__name']} | {r['alert__alert_type__severity']} | {r['n']} | "
                f"{r['read']} | {r['fast']} |"
            )
        if not rows:
            self.stdout.write("| (sin avisos en el período) | | | | |")
        self.stdout.write(
            "\n«Leído» es lo único que registra el sistema; si el aviso llevó a una acción no queda guardado.\n"
        )

        if not opts["email"]:
            self.stdout.write("Sin --email no se miden tiempos de pantallas.")
            return
        user = User.objects.filter(email__iexact=opts["email"]).first()
        if user is None:
            raise CommandError(f"No existe el usuario {opts['email']}.")
        client = Client()
        client.force_login(user)
        self.stdout.write(f"## Tiempo en el servidor ({opts['repeticiones']} repeticiones, esta máquina)\n")
        self.stdout.write("| Pantalla | Mediciones (ms) | Mediana (ms) |\n|---|---|---:|")
        with override_settings(USAGE_METRICS_ENABLED=False):  # la medición no ensucia el registro de uso
            self._measure(client, opts["repeticiones"])

    def _measure(self, client, reps):
        for label, name in SCREENS:
            times = []
            for _ in range(reps):
                start = time.perf_counter()
                resp = client.get(reverse(name), HTTP_HOST="localhost")
                times.append(int((time.perf_counter() - start) * 1000))
                if resp.status_code != 200:
                    times[-1] = -resp.status_code
            ordered = sorted(times)
            self.stdout.write(f"| {label} | {', '.join(map(str, times))} | {ordered[len(ordered) // 2]} |")
