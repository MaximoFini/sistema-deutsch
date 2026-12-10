"""M10-04 (DDEV-72): tokens, contraste, componentes, chips de estado y alto contraste."""

import re
from pathlib import Path

import pytest
from django import forms
from django.conf import settings
from django.template import Context, Template
from django.template.loader import render_to_string
from django.urls import reverse

from apps.accounts.models import UserPreference
from apps.core import design
from apps.core.checks import templates_with_many_primaries
from apps.sales import states

TEMPLATES = Path(settings.BASE_DIR) / "templates"


# ── Tokens y contraste ──────────────────────────────────────────────────────────


def test_un_solo_archivo_de_tokens_para_panel_y_tienda():
    source = (Path(settings.BASE_DIR) / "assets" / "css" / "source.css").read_text(encoding="utf-8")
    assert source.count("tokens.css") == 1
    assert "panel-ui.css" in source
    # Tailwind expone los tokens como utilidades bg-brand-*, text-brand-*.
    for name in ("ink", "blue-text", "water", "gray-600", "danger", "warning", "success"):
        assert f"--color-brand-{name}: var(--brand-{name});" in source


@pytest.mark.parametrize("fg,bg,minimum", design.CONTRAST_PAIRS)
def test_cada_par_declarado_cumple_el_contraste_minimo(fg, bg, minimum):
    tokens = design.read_tokens()
    ratio = design.contrast(tokens[fg], tokens[bg])
    assert ratio >= minimum, f"{fg} sobre {bg}: {ratio:.2f}:1 (pide {minimum}:1)"


def test_el_azul_de_marca_no_alcanza_para_texto_normal():
    """#007DC5 da ~4,4:1: por eso el texto usa #00659F y el azul de marca solo logo, bordes y texto grande."""
    tokens = design.read_tokens()
    assert design.contrast(tokens["--brand-blue"], "#ffffff") < 4.5
    assert tokens["--ui-primary"] == tokens["--brand-blue-text"]
    assert tokens["--ui-link"] == tokens["--brand-blue-text"]


def test_ninguna_plantilla_usa_el_azul_de_marca_como_texto():
    offenders = [
        p.relative_to(TEMPLATES).as_posix()
        for p in TEMPLATES.rglob("*.html")
        if re.search(r"text-brand-blue(?![-\w])", p.read_text(encoding="utf-8"))
    ]
    assert not offenders


@pytest.mark.parametrize("fg,bg", design.HIGH_CONTRAST_PAIRS)
def test_alto_contraste_llega_a_7_a_1(fg, bg):
    tokens = design.read_tokens(high_contrast=True)
    ratio = design.contrast(tokens[fg], tokens[bg])
    assert ratio >= 7, f"{fg} sobre {bg} en alto contraste: {ratio:.2f}:1"


def test_contraste_conocido():
    assert round(design.contrast("#000000", "#ffffff"), 1) == 21.0
    assert round(design.contrast("#00659f", "#ffffff"), 1) == 6.2


def test_texto_escalable_en_rem_sin_px_en_la_escala():
    css = design.TOKENS_PATH.read_text(encoding="utf-8")
    for line in css.splitlines():
        if re.match(r"\s*--ui-text-(xs|sm|base|lg|xl|2xl):", line):
            assert "rem" in line and "px" not in line.split("/*")[0], line
    assert 'html[data-text="xlarge"]' in css and "125%" in css


# ── Chips de estado ─────────────────────────────────────────────────────────────


def test_todos_los_estados_tienen_chip_con_icono_texto_y_tono():
    assert set(design.STATUS_CHIPS) == set(states.LABELS)
    for status in states.LABELS:
        chip = design.status_chip(status)
        assert chip.label == states.label(status)
        assert chip.icon and chip.icon != "dot"
        assert chip.tone in design.TONES


def test_ningun_estado_usa_rojo_y_cancelado_e_historico_van_en_gris():
    assert all(design.status_chip(s).tone != "danger" for s in states.LABELS)
    assert design.status_chip(states.CANCELLED).tone == "neutral"
    hist = design.status_chip(states.DELIVERED, historical=True)
    assert hist.tone == "neutral" and hist.icon == "archive" and "Entregado" in hist.label


def test_ningun_estado_depende_solo_del_color():
    """En escala de grises dos estados con el mismo tono se distinguen por ícono y texto."""
    seen = {}
    for status in states.LABELS:
        chip = design.status_chip(status)
        key = (chip.icon, chip.label)
        assert key not in seen, f"{status} y {seen[key]} solo se distinguirían por color"
        seen[key] = status


def test_el_chip_renderiza_icono_y_texto():
    html = Template("{% load ui %}{% status_chip 'claim' %}").render(Context())
    assert "ui-chip--warning" in html and "Con reclamo" in html and "<svg" in html
    assert 'aria-hidden="true"' in html  # el ícono acompaña, no reemplaza al texto


def test_ya_no_existen_las_clases_de_familia_viejas():
    from apps.sales.templatetags import orders

    assert not hasattr(orders, "FAMILY_CLASSES")
    assert not hasattr(orders, "status_classes")
    for p in TEMPLATES.rglob("*.html"):
        assert "status_classes" not in p.read_text(encoding="utf-8"), p


def test_el_rojo_solo_en_lo_reservado():
    """En los componentes nuevos el rojo aparece solo en: peligro (acción destructiva), error y crítico."""
    css = (Path(settings.BASE_DIR) / "assets" / "css" / "panel-ui.css").read_text(encoding="utf-8")
    selectors = []
    for block in re.finditer(r"([^{}]+)\{([^{}]*--brand-danger[^{}]*)\}", css):
        selectors.append(block.group(1).strip())
    allowed = ("--danger", "ui-error", "ui-required", "aria-invalid", "--critical")
    assert selectors and all(any(a in s for a in allowed) for s in selectors), selectors


# ── Componentes ─────────────────────────────────────────────────────────────────


class DemoForm(forms.Form):
    cuit = forms.CharField(label="CUIT", help_text="Sin guiones.")
    email = forms.EmailField(label="Email")


@pytest.mark.parametrize("variant", ["primary", "secondary", "ghost", "danger"])
def test_boton_por_jerarquia(variant):
    html = render_to_string("ui/components/button.html", {"label": "Guardar", "variant": variant})
    assert f"ui-btn--{variant}" in html and "Guardar" in html and "<button" in html


def test_boton_deshabilitado_dice_el_motivo():
    html = render_to_string(
        "ui/components/button.html", {"label": "Facturar", "disabled_reason": "Falta cobrar.", "id": "x"}
    )
    assert "disabled" in html and 'aria-describedby="x-why"' in html and "Falta cobrar." in html


def test_boton_destructivo_pide_confirmacion_con_consecuencia():
    html = render_to_string(
        "ui/components/button.html", {"label": "Cancelar", "variant": "danger", "confirm": "Se avisa a TN."}
    )
    assert 'data-confirm="Se avisa a TN."' in html


@pytest.mark.parametrize(
    "tone,role", [("success", "status"), ("info", "status"), ("warning", "alert"), ("danger", "alert")]
)
def test_mensajes_con_icono_y_rol_correcto(tone, role):
    html = render_to_string("ui/components/alert.html", {"tone": tone, "title": "Hola", "text": "Chau"})
    assert f'role="{role}"' in html and "<svg" in html and "Hola" in html


def test_error_no_se_cierra_solo_y_exito_si():
    ok = render_to_string("ui/components/alert.html", {"tone": "success", "title": "x", "autoclose": True})
    err = render_to_string("ui/components/alert.html", {"tone": "danger", "title": "x", "autoclose": True})
    assert "data-autoclose" in ok and "data-autoclose" not in err


COLUMNS = [{"label": "Pedido", "key": "ref"}, {"label": "Total", "key": "total", "numeric": True}]


def test_tabla_con_filas_numeros_a_la_derecha_y_seleccion():
    rows = [{"id": 7, "ref": "TN-1", "total": "$ 10", "url": "/pedidos/7/"}]
    html = render_to_string(
        "ui/components/table.html", {"columns": COLUMNS, "rows": rows, "selectable": True}
    )
    assert "<thead>" in html and 'class="ui-num"' in html and 'href="/pedidos/7/"' in html
    assert "data-select-all" in html and 'value="7"' in html and "Seleccionar TN-1" in html


def test_tabla_vacia_cargando_y_con_error():
    empty = render_to_string(
        "ui/components/table.html", {"columns": COLUMNS, "rows": [], "empty_title": "Nada"}
    )
    loading = render_to_string(
        "ui/components/table.html", {"columns": COLUMNS, "rows": [1], "loading": "Cargando pedidos…"}
    )
    error = render_to_string(
        "ui/components/table.html", {"columns": COLUMNS, "rows": [1], "error": "No pudimos traerlos."}
    )
    assert "ui-empty" in empty and "Nada" in empty and "<table" not in empty
    assert 'role="status"' in loading and "Cargando pedidos…" in loading
    assert 'role="alert"' in error and "No pudimos traerlos." in error


def test_campo_con_error_enlazado_al_control():
    form = DemoForm(data={"cuit": "", "email": "x"})
    form.is_valid()
    html = Template(
        "{% load ui %}{% form_errors form %}{% ui_field form.cuit %}{% ui_field form.email %}"
    ).render(Context({"form": form}))
    assert 'aria-invalid="true"' in html
    assert 'aria-describedby="id_cuit-help id_cuit-error"' in html
    assert 'href="#id_cuit"' in html and 'role="alert"' in html and "No se perdió lo que cargaste" in html


def test_campo_sin_error_no_marca_invalido():
    html = Template("{% load ui %}{% ui_field form.cuit %}").render(Context({"form": DemoForm()}))
    assert (
        "aria-invalid" not in html
        and "Sin guiones." in html
        and '<label class="ui-label" for="id_cuit">' in html
    )


def test_ficha_estado_vacio_filtros_paginacion_y_carga():
    card = render_to_string(
        "ui/components/card.html",
        {"title": "Pedido 1", "status": "new", "action_label": "Preparar", "action_href": "/x/"},
    )
    assert "ui-chip--info" in card and "ui-btn--primary" in card and "aria-labelledby" in card
    empty = render_to_string(
        "ui/components/empty.html", {"title": "Sin pedidos", "action_label": "Ver", "action_href": "/"}
    )
    assert "Sin pedidos" in empty and 'href="/"' in empty
    filters = render_to_string(
        "ui/components/filters.html", {"applied": [("Canal: TN", "/?")], "clear_url": "/"}
    )
    assert "Canal: TN" in filters and "Limpiar todo" in filters and "quitar este filtro" in filters
    assert render_to_string("ui/components/filters.html", {"applied": []}).strip() == ""

    class Page:
        number, has_previous, has_next = 2, True, True
        previous_page_number, next_page_number = 1, 3

        class paginator:  # noqa: N801
            num_pages = 3

    pag = render_to_string("ui/components/pagination.html", {"page_obj": Page, "querystring": "canal=tn"})
    assert "Página 2 de 3" in pag and "?canal=tn&amp;page=3" in pag and 'aria-label="Paginación"' in pag
    loading = render_to_string("ui/components/loading.html", {"text": "Preparando etiquetas…"})
    assert 'role="status"' in loading and "Preparando etiquetas…" in loading


def test_componentes_usan_solo_tokens():
    """Los componentes no traen colores sueltos: todo color sale de var(--…)."""
    css = (Path(settings.BASE_DIR) / "assets" / "css" / "panel-ui.css").read_text(encoding="utf-8")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    loose = re.findall(r"#[0-9a-fA-F]{3,6}\b", css)
    assert not loose, loose


def test_una_sola_accion_primaria_por_plantilla():
    assert templates_with_many_primaries() == []


def test_el_chequeo_avisa_si_hay_dos_primarias(tmp_path):
    (tmp_path / "x.html").write_text(
        '{% include "ui/components/button.html" with variant="primary" %}<a class="ui-btn ui-btn--primary">',
        encoding="utf-8",
    )
    assert templates_with_many_primaries(tmp_path) == [("x.html", 2)]


# ── Página de estilo, logo, favicon, preferencias ───────────────────────────────


@pytest.mark.django_db
def test_pagina_de_estilo_documenta_todo(admin_client):
    html = admin_client.get(reverse("core:style")).content.decode()
    for text in (
        "Colores y contraste",
        "Estados de pedido",
        "Botones",
        "Tabla",
        "Ficha",
        "Formulario",
        "Estado vacío",
        "rojo",
    ):
        assert text in html
    for status in states.LABELS:
        assert states.label(status) in html
    assert "No cumple" not in html


@pytest.mark.django_db
def test_favicon_fuente_y_logo_en_el_panel(admin_client, admin_user):
    html = admin_client.get("/").content.decode()
    assert "deutsch-isotipo.svg" in html and 'rel="icon"' in html
    assert "Source+Sans+3" in html and "display=optional" in html
    admin_client.post(reverse("accounts:ui_switch"), {"ui_v2": "1"})
    html = admin_client.get("/").content.decode()
    assert "deutsch-logo-negativo.svg" in html and 'width="124" height="28"' in html


@pytest.mark.django_db
def test_preferencias_se_guardan_por_usuario_y_se_aplican(client, make_user):
    user = make_user("ana@test.local", "Ventas")
    other = make_user("beto@test.local", "Ventas")
    client.force_login(user)
    resp = client.post(
        reverse("accounts:preferences"),
        {"high_contrast": "on", "text_size": "xlarge", "density": "compact"},
    )
    assert resp.status_code == 302
    html = client.get("/").content.decode()
    assert (
        'data-contrast="high"' in html and 'data-text="xlarge"' in html and 'data-density="compact"' in html
    )
    client.logout()
    client.force_login(user)  # se recuerda al volver a entrar
    assert 'data-contrast="high"' in client.get("/").content.decode()
    client.force_login(other)
    assert 'data-contrast="normal"' in client.get("/").content.decode()


@pytest.mark.django_db
def test_preferencias_rechaza_valores_invalidos(client, make_user):
    client.force_login(make_user("ana@test.local", "Ventas"))
    resp = client.post(reverse("accounts:preferences"), {"text_size": "gigante", "density": "normal"})
    assert resp.status_code == 200 and "Revisá" in resp.content.decode()
    assert not UserPreference.objects.exists()


@pytest.mark.django_db
def test_la_preferencia_no_suma_consultas_por_pagina(client, make_user):
    """Se lee una vez por sesión: las páginas siguientes no consultan la tabla de preferencias."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client.force_login(make_user("ana@test.local", "Ventas"))
    client.get("/")
    with CaptureQueriesContext(connection) as ctx:
        client.get("/")
    assert not [q for q in ctx.captured_queries if "accounts_userpreference" in q["sql"]]


# ── M10-12 (DDEV-93): tienda mayorista sobre el mismo sistema ──────────────────


def test_tienda_y_panel_comparten_tokens_y_foco():
    store = (Path(settings.BASE_DIR) / "assets" / "css" / "store.css").read_text(encoding="utf-8")
    # Los bordes de campo usan el token común con contraste 3:1, no un gris propio.
    assert "var(--brand-gray-400); border-radius" not in store
    assert "var(--ui-border-strong)" in store
    tokens = design.read_tokens()
    assert design.contrast(tokens["--brand-gray-500"], "#ffffff") >= 3.0


@pytest.mark.parametrize("name", ["login", "register", "cart"])
def test_paginas_de_la_tienda_tienen_idioma_salto_y_main(client, name):
    html = client.get(reverse(f"store:{name}")).content.decode()
    if "<html" not in html:
        pytest.skip("redirige a la entrada")
    assert 'lang="es-AR"' in html
    assert 'href="#contenido"' in html and 'id="contenido"' in html


def test_guia_de_estilo_de_la_tienda_muestra_el_sistema_comun(admin_client):
    html = admin_client.get(reverse("store:style")).content.decode()
    assert "Sistema común con el panel" in html
    assert "--ui-border-strong" in html
