from datetime import date, datetime

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import ListView, TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.core.safe import to_int

from .models import Alert, AlertReceipt, AlertType
from .services import badge_count, group_unread, has_critical_unread

UNREAD_GROUP_LIMIT = 300


class AlertListView(PanelPermissionRequiredMixin, ListView):
    """Centro de avisos: arriba lo sin leer, agrupado por tipo y del más grave al menos; abajo lo leído."""

    permission_required = "alerts.view_alert"
    template_name = "alerts/list.html"
    paginate_by = 30
    context_object_name = "receipts"

    def get_queryset(self):
        qs = AlertReceipt.objects.filter(user=self.request.user).select_related("alert__alert_type")
        level = self.request.GET.get("nivel")
        if level in AlertType.Severity.values:
            qs = qs.filter(alert__alert_type__severity=level)
        if self.request.GET.get("unread"):
            return qs.filter(read_at__isnull=True)
        return qs.filter(read_at__isnull=False)  # lo sin leer va agrupado arriba

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        unread = AlertReceipt.objects.filter(user=self.request.user, read_at__isnull=True).select_related(
            "alert__alert_type"
        )
        level = self.request.GET.get("nivel")
        if level in AlertType.Severity.values:
            unread = unread.filter(alert__alert_type__severity=level)
        only_unread = bool(self.request.GET.get("unread"))
        ctx.update(
            groups=group_unread(unread[:UNREAD_GROUP_LIMIT]),
            only_unread=only_unread,
            level=level if level in AlertType.Severity.values else "",
            levels=AlertType.Severity.choices,
            can_report=self.request.user.has_perm("alerts.change_alerttype"),
        )
        if only_unread:
            ctx["receipts"] = []  # ya están todas en los grupos
            ctx["is_paginated"] = False
        return ctx


class AlertBellView(PanelPermissionRequiredMixin, TemplateView):
    """Fragmento HTMX con el contador de la campana (se refresca cada 60 s). Solo críticos y de atención."""

    permission_required = "alerts.view_alert"
    template_name = "alerts/_bell.html"

    def get_context_data(self, **kwargs):
        user = self.request.user
        return {"unread": badge_count(user), "critical": has_critical_unread(user)}

    def get_template_names(self):
        if self.request.GET.get("formato") == "numero":
            return ["alerts/_bell_count.html"]  # diseño nuevo (M10-05): solo el número
        return [self.template_name]


class AlertMarkReadView(PanelPermissionRequiredMixin, View):
    permission_required = "alerts.view_alert"
    http_method_names = ["post"]

    def post(self, request, pk=None):
        qs = AlertReceipt.objects.filter(user=request.user, read_at__isnull=True)
        if pk is not None:
            receipt = get_object_or_404(AlertReceipt, pk=pk, user=request.user)
            qs = qs.filter(pk=receipt.pk)
        elif request.POST.get("tipo"):  # «Marcar leídos» de un grupo
            type_id = to_int(request.POST["tipo"])
            qs = qs.filter(alert__alert_type_id=type_id) if type_id is not None and type_id < 2**31 else qs.none()
        qs.update(read_at=timezone.now())
        target = request.POST.get("next") or ""
        if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
            target = ""
        return redirect(target or "alerts:list")


class AlertOpenView(PanelPermissionRequiredMixin, View):
    """«Ver» un aviso: lo marca leído y registra que se actuó (para medir la tasa de acción) y va al detalle."""

    permission_required = "alerts.view_alert"
    http_method_names = ["get"]

    def get(self, request, pk):
        receipt = get_object_or_404(AlertReceipt.objects.select_related("alert"), pk=pk, user=request.user)
        now = timezone.now()
        fields = {"acted_at": now}
        if receipt.read_at is None:
            fields["read_at"] = now
        AlertReceipt.objects.filter(pk=receipt.pk).update(**fields)
        link = receipt.alert.link_url
        if not link or not url_has_allowed_host_and_scheme(link, allowed_hosts={request.get_host()}):
            return redirect("alerts:list")
        return redirect(link)


def _month(value: str) -> date:
    try:
        year, month = (int(part) for part in value.split("-"))
        if not 2000 <= year <= timezone.localdate().year + 1:
            raise ValueError
        return date(year, month, 1)
    except (ValueError, AttributeError):
        today = timezone.localdate()
        return date(today.year, today.month, 1)


class AlertReportView(PanelPermissionRequiredMixin, TemplateView):
    """Reporte mensual por tipo de aviso: cuántos hubo, cuántos se leyeron y en cuántos se actuó."""

    permission_required = "alerts.change_alerttype"
    template_name = "alerts/report.html"

    def get_context_data(self, **kwargs):
        start = _month(self.request.GET.get("mes", ""))
        end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
        tz = timezone.get_current_timezone()
        lo = timezone.make_aware(datetime(start.year, start.month, 1), tz)
        hi = timezone.make_aware(datetime(end.year, end.month, 1), tz)
        alerts_per_type = dict(
            Alert.objects.filter(created_at__gte=lo, created_at__lt=hi)
            .values_list("alert_type_id")
            .annotate(n=Count("pk"))
        )
        receipts = (
            AlertReceipt.objects.filter(alert__created_at__gte=lo, alert__created_at__lt=hi)
            .values("alert__alert_type_id")
            .annotate(
                total=Count("pk"),
                read=Count("pk", filter=Q(read_at__isnull=False)),
                acted=Count("pk", filter=Q(acted_at__isnull=False)),
            )
        )
        by_type = {r["alert__alert_type_id"]: r for r in receipts}
        rows = []
        level_order = {"critical": 0, "warning": 1, "info": 2}
        for alert_type in sorted(
            AlertType.objects.all(), key=lambda t: (level_order.get(t.severity, 3), t.name)
        ):
            n = alerts_per_type.get(alert_type.pk, 0)
            r = by_type.get(alert_type.pk, {"total": 0, "read": 0, "acted": 0})
            if not n and not r["total"]:
                continue
            read_only = r["read"] - min(r["read"], r["acted"])
            rows.append(
                {
                    "type": alert_type,
                    "alerts": n,
                    "receipts": r["total"],
                    "read": r["read"],
                    "acted": r["acted"],
                    "action_rate": round(100 * r["acted"] / r["total"]) if r["total"] else None,
                    "read_without_action": read_only,
                }
            )
        previous = date(start.year - (start.month == 1), (start.month - 2) % 12 + 1, 1)
        return {
            "rows": rows,
            "month": start,
            "previous": f"{previous:%Y-%m}",
            "next": f"{end:%Y-%m}",
            "is_current": end > timezone.localdate(),
        }
