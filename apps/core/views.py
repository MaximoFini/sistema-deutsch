import time
from datetime import timedelta

from django.contrib import messages
from django.db import connection, transaction
from django.http import JsonResponse
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import FormView, TemplateView

from apps.accounts.mixins import PanelLoginRequiredMixin, PanelPermissionRequiredMixin
from apps.audit import services as audit

from . import search, usage
from .company import get_company
from .forms import CompanyForm
from .models import CompanySettings, WorkerHeartbeat

HEARTBEAT_MAX_AGE = timedelta(minutes=5)


def health(request):
    """Chequeo para monitoreo externo: base de datos + último latido del worker."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    beat = WorkerHeartbeat.objects.filter(name="default").first() if db_ok else None
    worker_ok = bool(beat and timezone.now() - beat.beat_at < HEARTBEAT_MAX_AGE)
    return JsonResponse({"db": db_ok, "worker": worker_ok}, status=200 if db_ok else 503)


class HomeView(PanelLoginRequiredMixin, TemplateView):
    """Inicio «Hoy» por rol (M10-07): 4 a 6 tarjetas accionables y una acción principal."""

    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        from . import home

        ctx = super().get_context_data(**kwargs)
        ctx["home"] = home.home_for(self.request.user)
        return ctx


class SearchView(PanelLoginRequiredMixin, TemplateView):
    """Buscador global (M10-05). Con ?fragmento=1 devuelve solo la lista para el combobox de la barra."""

    template_name = "core/search.html"

    def get_template_names(self):
        if self.request.GET.get("fragmento"):
            return ["ui/_search_results.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        from .navigation import Navigation

        start = time.perf_counter()
        q = (self.request.GET.get("q") or "").strip()
        limit = search.PER_GROUP if self.request.GET.get("fragmento") else 20
        nav = Navigation(self.request.user, self.request.path)
        groups = search.search(self.request.user, q, nav=nav, limit=limit)
        total = sum(len(g.results) for g in groups)
        too_short = len(q) < search.MIN_LENGTH
        if not too_short:
            # Uso del buscador (M10-01): largo de lo buscado y cantidad de resultados; nunca el texto.
            usage.record(
                "search",
                self.request,
                screen="search_bar" if self.request.GET.get("fragmento") else "search_page",
                duration_ms=int((time.perf_counter() - start) * 1000),
                detail=f"largo {len(q)}",
                count=total,
            )
        return {"q": q, "groups": groups, "total": total, "too_short": too_short}


class StyleGuideView(PanelLoginRequiredMixin, TemplateView):
    """Página de estilo viva del panel (M10-04): tokens, contrastes, componentes y chips de estado."""

    template_name = "core/style.html"

    def get_context_data(self, **kwargs):
        from django import forms

        from apps.sales import states

        from . import design

        class DemoForm(forms.Form):
            cuit = forms.CharField(label="CUIT", help_text="Sin guiones: 11 números.")
            email = forms.EmailField(label="Email")

        demo = DemoForm(data={"cuit": "20111111111", "email": "no-es-un-email"})
        demo.is_valid()
        tokens, high = design.read_tokens(), design.read_tokens(high_contrast=True)
        pairs = [
            {
                "fg": fg,
                "bg": bg,
                "fg_hex": tokens[fg],
                "bg_hex": tokens[bg],
                "ratio": round(design.contrast(tokens[fg], tokens[bg]), 2),
                "min": minimum,
                "high": round(design.contrast(high.get(fg, tokens[fg]), high.get(bg, tokens[bg])), 2),
            }
            for fg, bg, minimum in design.CONTRAST_PAIRS
        ]
        chips = [
            {
                "status": s,
                "label": states.label(s),
                "tone": design.STATUS_CHIPS[s][0],
                "icon": design.STATUS_CHIPS[s][1],
            }
            for s in states.LABELS
        ]
        return {
            "pairs": pairs,
            "chips": chips,
            "tones": design.TONES,
            "demo_form": demo,
            "demo_columns": [
                {"label": "Pedido", "key": "ref"},
                {"label": "Cliente", "key": "client"},
                {"label": "Unidades", "key": "units", "numeric": True},
                {"label": "Total", "key": "total", "numeric": True},
            ],
            "demo_rows": [
                {
                    "id": 1,
                    "ref": "TN-1042",
                    "client": "Club Náutico Hacoaj",
                    "units": 12,
                    "total": "$ 184.300,00",
                    "url": "#",
                },
                {
                    "id": 2,
                    "ref": "ML-2000009",
                    "client": "Comprador de ML",
                    "units": 1,
                    "total": "$ 21.990,00",
                    "url": "#",
                },
            ],
            "demo_filters": [("Canal: Tiendanube", "#"), ("Estado: Nuevo", "#")],
        }


class UsageView(PanelPermissionRequiredMixin, TemplateView):
    """Métricas de uso del panel (M10-01): solo administración."""

    permission_required = "core.view_usage_metrics"
    template_name = "core/usage.html"

    def get_context_data(self, **kwargs):
        try:
            days = max(1, min(int(self.request.GET.get("dias", 30)), 365))
        except ValueError:
            days = 30
        return {"m": usage.summary(days), "day_options": (7, 30, 90)}


class CompanyView(PanelPermissionRequiredMixin, FormView):
    """Datos de la empresa y parámetros (RC-01): solo Administrador."""

    permission_required = "core.change_company_settings"
    template_name = "core/company.html"
    form_class = CompanyForm
    success_url = reverse_lazy("core:company")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = get_company()
        return kwargs

    def form_valid(self, form):
        original = CompanySettings.objects.get(pk=1)  # form.instance ya trae los valores nuevos
        changed = [f for f in form.changed_data if f != "confirm_vat_change"]
        before = {f: str(getattr(original, f)) for f in changed}
        with transaction.atomic():
            company = form.save()
            if changed:
                audit.record(
                    self.request.user,
                    "company.updated",
                    company,
                    before=before,
                    after={f: str(getattr(company, f)) for f in changed},
                    request=self.request,
                )
            if "vat_condition" in changed:
                audit.record(
                    self.request.user,
                    "company.vat_condition_changed",
                    company,
                    before={"vat_condition": original.vat_condition},
                    after={"vat_condition": company.vat_condition},
                    request=self.request,
                )
        messages.success(self.request, "Guardamos los datos de la empresa.")
        return super().form_valid(form)
