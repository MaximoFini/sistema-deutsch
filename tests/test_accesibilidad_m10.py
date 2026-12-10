"""M10-13 (DDEV-84): revisión automática de accesibilidad WCAG 2.2 AA sobre las pantallas principales."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

pytestmark = pytest.mark.django_db

PAGES = [
    "core:home",
    "sales:list",
    "sales:prepare",
    "sales:dispatch",
    "sales:batches",
    "ml:questions",
    "catalog:list",
    "catalog:unlinked",
    "reports:summary",
    "accounts:user_list",
    "accounts:preferences",
    "audit:list",
]
CSS = (Path(settings.BASE_DIR) / "assets" / "css" / "panel-ui.css").read_text(encoding="utf-8")


def _controls(html):
    """Campos visibles (sin hidden/submit/checkbox ya envueltos) con su etiqueta."""
    for m in re.finditer(r"<(input|select|textarea)\b([^>]*)>", html):
        attrs = m.group(2)
        if re.search(r'type="(hidden|submit|button)"', attrs):
            continue
        yield m.start(), attrs


@pytest.mark.parametrize("name", PAGES)
def test_pantalla_principal_cumple_lo_basico(admin_client, name):
    html = admin_client.get(reverse(name)).content.decode()
    assert 'lang="es-AR"' in html
    assert 'class="ui-skip"' in html and 'id="contenido"' in html
    assert len(re.findall(r"<h1\b", html)) == 1, "una sola h1 por pantalla"
    # Imágenes: con alt (vacío si es decorativa).
    for img in re.findall(r"<img\b[^>]*>", html):
        assert "alt=" in img, img
    # Cada campo tiene una etiqueta asociada, aria-label o está dentro de un <label>.
    for pos, attrs in _controls(html):
        has_name = "aria-label" in attrs or "aria-labelledby" in attrs
        id_match = re.search(r'\bid="([^"]+)"', attrs)
        labelled_for = bool(id_match and re.search(rf'<label[^>]*for="{re.escape(id_match.group(1))}"', html))
        open_label = html.rfind("<label", 0, pos) > html.rfind("</label>", 0, pos)
        assert has_name or labelled_for or open_label, f"{name}: campo sin etiqueta → {attrs[:80]}"
    # Tablas con encabezados de columna con scope.
    for table in re.findall(r"<table\b.*?</table>", html, flags=re.S):
        assert "<caption" in table or "aria-label" in table, "tabla sin título para lectores de pantalla"
        for th in re.findall(r"<th\b[^>]*>", table):
            assert "scope=" in th, th


def test_foco_visible_no_tapado_y_objetivo_minimo():
    assert ".ui-body :focus-visible" in CSS
    assert "scroll-padding-top" in CSS  # 2.4.11 foco no oculto
    assert "min-height: 1.5rem" in CSS  # 2.5.8 objetivo mínimo 24 px
    assert "prefers-reduced-motion" in CSS
    assert "forced-colors" in CSS


def test_ningun_aviso_se_apoya_solo_en_el_color(admin_client):
    html = admin_client.get(reverse("core:home")).content.decode()
    # Los chips de estado siempre llevan texto además del ícono y el color.
    for chip in re.findall(r'<span class="ui-chip[^"]*">(.*?)</span></span>', html, flags=re.S):
        assert re.sub(r"<[^>]+>", "", chip).strip()


def test_alto_contraste_y_tamano_de_texto_se_aplican_al_documento(client, make_user):
    from apps.accounts.models import UserPreference

    user = make_user("a11y@example.com", "Administrador")
    UserPreference.objects.create(user=user, high_contrast=True, text_size="xlarge")
    client.force_login(user)
    html = client.get(reverse("core:home")).content.decode()
    assert 'data-contrast="high"' in html and 'data-text="xlarge"' in html
