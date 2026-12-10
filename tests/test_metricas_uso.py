"""M10-01 (DDEV-68): registro de uso del panel sin datos personales, panel de métricas y apagado."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.roles import ADMIN, DEPOSITO, VENTAS
from apps.core import usage
from apps.core.models import UsageEvent


@pytest.fixture
def metrics_on(settings):
    settings.USAGE_METRICS_ENABLED = True
    return settings


@pytest.mark.django_db
def test_registra_pantallas_con_rol_diseno_y_duracion(client, users_by_role, metrics_on):
    client.force_login(users_by_role[DEPOSITO])
    client.get(reverse("sales:prepare"))
    ev = UsageEvent.objects.get()
    assert (ev.kind, ev.screen, ev.role, ev.layout, ev.status_code) == (
        "page",
        "prepare",
        DEPOSITO,
        "v2",  # el diseño nuevo es el de siempre para quien no eligió otro
        200,
    )
    assert ev.duration_ms >= 0


@pytest.mark.django_db
def test_registra_el_diseno_anterior_de_quien_volvio(client, users_by_role, metrics_on):
    from apps.accounts.models import UserPreference

    UserPreference.objects.create(user=users_by_role[DEPOSITO], ui_v2=False)
    client.force_login(users_by_role[DEPOSITO])
    client.get(reverse("sales:prepare"))
    assert UsageEvent.objects.get().layout == "v1"


@pytest.mark.django_db
def test_no_registra_fragmentos_que_se_refrescan_solos(client, users_by_role, metrics_on):
    client.force_login(users_by_role[VENTAS])
    client.get(reverse("alerts:bell"))
    client.get(reverse("ml:counters"))
    client.get(reverse("core:home"), HTTP_HX_REQUEST="true")
    assert not UsageEvent.objects.exists()


@pytest.mark.django_db
def test_no_registra_anonimos(client, metrics_on):
    client.get(reverse("accounts:login"))
    assert not UsageEvent.objects.exists()


@pytest.mark.django_db
def test_busqueda_guarda_largo_y_cantidad_pero_nunca_el_texto(client, admin_user, metrics_on):
    client.force_login(admin_user)
    client.get(reverse("core:search"), {"q": "Juana Pérez 20-12345678-9", "fragmento": "1"})
    ev = UsageEvent.objects.get(kind="search")
    assert ev.detail == "largo 25" and ev.count == 0 and ev.screen == "search_bar"
    stored = " ".join(str(v) for v in UsageEvent.objects.values_list("detail", "screen", "role", "layout"))
    assert "Juana" not in stored and "12345678" not in stored


@pytest.mark.django_db
def test_formulario_con_error_guarda_campos_no_valores(client, users_by_role, metrics_on):
    client.force_login(users_by_role[VENTAS])
    client.post(reverse("accounts:preferences"), {"text_size": "secreto-valor", "density": "normal"})
    ev = UsageEvent.objects.get(kind="form_error")
    assert ev.detail == "PreferenceForm: text_size"
    assert "secreto" not in ev.detail


@pytest.mark.django_db
def test_no_hay_campos_de_usuario_ni_ip_en_el_modelo():
    names = {f.name for f in UsageEvent._meta.get_fields()}
    assert not names & {"user", "user_id", "ip", "email", "query", "path"}


@pytest.mark.django_db
def test_se_apaga_sin_romper_nada(client, users_by_role, settings):
    settings.USAGE_METRICS_ENABLED = False
    client.force_login(users_by_role[DEPOSITO])
    assert client.get(reverse("sales:prepare")).status_code == 200
    assert not UsageEvent.objects.exists()


@pytest.mark.django_db
def test_si_falla_el_registro_la_pantalla_sigue(client, users_by_role, metrics_on, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("base caída")

    monkeypatch.setattr(UsageEvent.objects, "create", boom)
    client.force_login(users_by_role[DEPOSITO])
    assert client.get(reverse("sales:prepare")).status_code == 200


@pytest.mark.django_db
def test_retencion_borra_lo_viejo(metrics_on):
    metrics_on.USAGE_RETENTION_DAYS = 30
    old = UsageEvent.objects.create(kind="page", screen="orders")
    UsageEvent.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
    UsageEvent.objects.create(kind="page", screen="orders")
    assert usage.purge_old_events() == 1
    assert UsageEvent.objects.count() == 1


@pytest.mark.django_db
def test_panel_de_metricas_solo_administrador(client, users_by_role, metrics_on):
    url = reverse("core:usage")
    client.force_login(users_by_role[VENTAS])
    assert client.get(url).status_code == 403
    client.force_login(users_by_role[ADMIN])
    client.get(reverse("sales:list"))
    client.get(reverse("core:search"), {"q": "zz", "fragmento": "1"})
    resp = client.get(url, {"dias": "7"})
    html = resp.content.decode()
    assert resp.status_code == 200
    assert "Pedidos" in html and "Buscador global" in html and "Avisos: cuántos se leen" in html


@pytest.mark.django_db
def test_resumen_calcula_tiempos_busquedas_y_avisos(admin_user, metrics_on):
    from apps.alerts.models import Alert, AlertReceipt, AlertType

    for ms in (100, 200, 300, 400, 5000):
        UsageEvent.objects.create(kind="page", screen="orders", duration_ms=ms, role=ADMIN, layout="v2")
    UsageEvent.objects.create(kind="search", count=0, duration_ms=50)
    UsageEvent.objects.create(kind="search", count=3, duration_ms=70)
    atype = AlertType.objects.create(code="test_m10", name="Prueba M10", severity="critical")
    alert = Alert.objects.create(alert_type=atype, title="x", dedupe_key="k")
    AlertReceipt.objects.create(alert=alert, user=admin_user, read_at=timezone.now())
    m = usage.summary(30)
    orders = next(s for s in m["screens"] if s["key"] == "orders")
    assert orders["views"] == 5 and orders["p50"] == 300 and orders["p95"] == 5000
    assert m["search"]["total"] == 2 and m["search"]["empty_pct"] == 50
    assert m["by_layout"] == {"v2": 5}
    row = next(a for a in m["alerts"] if a["alert__alert_type__name"] == "Prueba M10")
    assert row["received"] == 1 and row["read_24h_pct"] == 100


def test_el_rol_administrador_tiene_el_permiso_de_metricas():
    from apps.accounts.roles import ROLE_PERMISSIONS

    assert "core.view_usage_metrics" in ROLE_PERMISSIONS[ADMIN]
    assert all("core.view_usage_metrics" not in ROLE_PERMISSIONS[r] for r in (DEPOSITO, VENTAS))
