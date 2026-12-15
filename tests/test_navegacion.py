"""M10-05 (DDEV-74): registro único de navegación, esqueleto nuevo con interruptor y buscador global."""

import re
import time

import pytest
from django.contrib.auth.models import Permission
from django.urls import URLPattern, get_resolver, reverse
from django.utils import timezone

from apps.accounts.models import UserPreference
from apps.accounts.roles import ADMIN, DEPOSITO, VENDEDOR, VENTAS
from apps.core import navigation
from apps.core.navigation import Navigation
from tests.test_url_permissions import iter_patterns

# Menú de siempre por rol, tal como se veía antes de M10-05 (foto tomada del _menu.html anterior).
LEGACY_MENU = {
    ADMIN: [
        ("Inicio", "/"),
        ("Pedidos", "/pedidos/"),
        ("Preparar", "/pedidos/preparar/"),
        ("Tandas", "/pedidos/tandas/"),
        ("Despacho", "/pedidos/despacho/"),
        ("Expresos", "/pedidos/expresos/"),
        ("Devoluciones", "/pedidos/devoluciones/"),
        ("Catálogo", "/catalogo/"),
        ("Sin vincular", "/catalogo/sin-vincular/"),
        ("Stock y precios", "/catalogo/stock-precios/"),
        ("Calidad", "/catalogo/calidad/"),
        ("Preguntas", "/ml/preguntas/"),
        ("Mensajes", "/ml/mensajes/"),
        ("Reclamos", "/ml/reclamos/"),
        ("Salud", "/ml/salud/"),
        ("Mayoristas", "/clientes-mayoristas/"),
        ("Reportes", "/reportes/"),
        ("Avisos", "/avisos/"),
        ("Integraciones", "/integraciones/"),
        ("Usuarios", "/cuenta/usuarios/"),
        ("Auditoría", "/auditoria/"),
    ],
    DEPOSITO: [
        ("Inicio", "/"),
        ("Pedidos", "/pedidos/"),
        ("Preparar", "/pedidos/preparar/"),
        ("Tandas", "/pedidos/tandas/"),
        ("Despacho", "/pedidos/despacho/"),
        ("Devoluciones", "/pedidos/devoluciones/"),
        ("Catálogo", "/catalogo/"),
        ("Avisos", "/avisos/"),
    ],
    VENTAS: [
        ("Inicio", "/"),
        ("Pedidos", "/pedidos/"),
        ("Preparar", "/pedidos/preparar/"),
        ("Tandas", "/pedidos/tandas/"),
        ("Despacho", "/pedidos/despacho/"),
        ("Devoluciones", "/pedidos/devoluciones/"),
        ("Catálogo", "/catalogo/"),
        ("Sin vincular", "/catalogo/sin-vincular/"),
        ("Stock y precios", "/catalogo/stock-precios/"),
        ("Calidad", "/catalogo/calidad/"),
        ("Preguntas", "/ml/preguntas/"),
        ("Mensajes", "/ml/mensajes/"),
        ("Reclamos", "/ml/reclamos/"),
        ("Salud", "/ml/salud/"),
        ("Mayoristas", "/clientes-mayoristas/"),
        ("Avisos", "/avisos/"),
    ],
    VENDEDOR: [
        ("Inicio", "/"),
        ("Pedidos", "/pedidos/"),
        ("Catálogo", "/catalogo/"),
        ("Preguntas", "/ml/preguntas/"),
        ("Mensajes", "/ml/mensajes/"),
        ("Mayoristas", "/clientes-mayoristas/"),
        ("Avisos", "/avisos/"),
    ],
}

# Pantallas del panel que a propósito NO están en la navegación: detalles (llevan id), descargas,
# acciones POST, fragmentos HTMX y subpantallas a las que se llega desde otra.
NOT_IN_NAV = {
    "core:search",
    "accounts:login",
    "accounts:logout",
    "accounts:password_reset",
    "accounts:password_reset_done",
    "accounts:password_reset_complete",
    "accounts:preferences",
    "accounts:ui_switch",
    "accounts:whatsnew_seen",
    "accounts:user_create",
    "inventory:warehouse_create",  # se llega desde Depósitos
    "catalog:product_kind",  # se llega desde la ficha del producto
    "pricing:variant",  # se llega desde Costos y rentabilidad
    "quotes:create",  # se llega desde Presupuestos
    "quotes:edit",
    "quotes:detail",
    "quotes:pdf",
    "quotes:action",
    "quotes:customer_search",
    "quotes:product_search",
    "remitos:create",  # se llega desde un pedido o un presupuesto
    "remitos:detail",
    "remitos:edit",
    "remitos:void",
    "remitos:pdf",
    "treasury:account_create",  # se llega desde Cajas y bancos
    "treasury:account_edit",
    "treasury:movement_create",  # se llega desde Movimientos de caja y banco
    "treasury:movement_revert",
    "treasury:transfer_create",  # se llega desde Transferencias entre cuentas
    "treasury:transfer_revert",
    "treasury:statement_import",  # se llega desde Extractos bancarios
    "purchasing:supplier_create",  # se llega desde Proveedores
    "purchasing:supplier_import",
    "purchasing:purchase_create",  # se llega desde Compras
    "purchasing:product_search",
    "purchasing:order_create",  # se llega desde Órdenes de compra
    "customers:create",  # se llega desde Ficha de clientes
    "customers:edit",
    "accounting:account_create",  # se llega desde Plan de cuentas
    "accounting:account_edit",
    "accounting:roles",  # se llega desde Plan de cuentas
    "accounting:manual_entry",  # se llega desde Libro diario
    "accounting:manual_entry_delete",
    "accounting:cost_center_delete",
    "alerts:bell",
    "alerts:report",  # se llega desde Avisos (solo administración)
    "alerts:mark_all_read",
    "ml:counters",
    "ml:questions_answered",
    "ml:saved_replies",
    "ml:health_xlsx",
    "sales:manual_create",
    "sales:customer_search",
    "sales:product_search",
    "catalog:variant_search",
    "labeling:generate",  # se llega desde Etiquetas QR
    "labeling:pdf",
    "labeling:settings",
    "labeling:scan",
    "labeling:resolve",
    "labeling:verify",
    "catalog:contabilium",
    "reports:summary_excel",
    "reports:sales",
    "reports:sales_excel",
    "reports:products",
    "reports:products_excel",
    "reports:operations",
    "reports:operations_excel",
    "reports:wholesale",
    "reports:wholesale_excel",
    "wholesale_customers:invitations_switch",
    "wholesale_customers:invitations_send",
    "store_admin:email_templates",
    "store_admin:outbound_emails",
    # conexión de canales: se llega desde Integraciones
    "tiendanube:connect",
    "tiendanube:callback",
    "mercadolibre:connect",
    "mercadolibre:callback",
    "mercadolibre:paste_url",
    # herramientas internas de la tienda mayorista (guía de estilo y «comprar como cliente»)
    "store:style",
    "store:acting",
    "store:acting_stop",
}


def legacy_links(html: str):
    return [
        (label.strip(), href)
        for href, label in re.findall(r'<a href="([^"]+)" class="hover:underline">([^<]+)', html)
    ]


# ── Registro único ──────────────────────────────────────────────────────────────


@pytest.mark.django_db
@pytest.mark.parametrize("role", [ADMIN, DEPOSITO, VENTAS, VENDEDOR])
def test_el_menu_de_siempre_no_cambia_para_ningun_rol(client, users_by_role, role):
    UserPreference.objects.create(user=users_by_role[role], ui_v2=False)
    client.force_login(users_by_role[role])
    html = client.get("/").content.decode()
    assert legacy_links(html) == LEGACY_MENU[role]


def test_cantidades_por_rol_como_en_la_auditoria():
    assert [len(LEGACY_MENU[r]) for r in (ADMIN, VENTAS, DEPOSITO, VENDEDOR)] == [21, 16, 8, 7]


@pytest.mark.django_db
def test_todo_permiso_del_registro_existe():
    existing = {
        f"{p.content_type.app_label}.{p.codename}" for p in Permission.objects.select_related("content_type")
    }
    missing = [(i.key, p) for i in navigation.all_items() for p in i.perms if p not in existing]
    assert not missing


@pytest.mark.django_db
def test_un_permiso_inexistente_rompe_el_chequeo(monkeypatch):
    fake = navigation.Item("x", "X", "core:home", ("ventas.no_existe",))
    monkeypatch.setattr(navigation, "all_items", lambda: [fake])
    existing = {
        f"{p.content_type.app_label}.{p.codename}" for p in Permission.objects.select_related("content_type")
    }
    assert any(p not in existing for i in navigation.all_items() for p in i.perms)


def test_claves_unicas_y_urls_que_existen():
    keys = [i.key for i in navigation.all_items()]
    assert len(keys) == len(set(keys))
    for item in navigation.all_items():
        assert item.url.startswith("/")


def test_toda_pantalla_del_panel_esta_en_el_registro_o_en_la_lista_de_excepciones():
    in_nav = {i.url_name for i in navigation.all_items()}
    orphans = []
    for namespace, pattern in iter_patterns(get_resolver().url_patterns):
        if not isinstance(pattern, URLPattern) or pattern.name in (None, "health"):
            continue
        view = getattr(pattern.callback, "view_class", None)
        if getattr(view, "panel_access", None) not in ("login", "permission"):
            continue
        if pattern.pattern.regex.groups:  # detalles y acciones con id: se llega desde una lista
            continue
        name = f"{namespace}:{pattern.name}"
        if name not in in_nav and name not in NOT_IN_NAV:
            orphans.append(name)
    assert not orphans, f"Pantallas sin lugar en la navegación ni excepción explícita: {orphans}"


def test_item_actual_por_prefijo_mas_largo():
    assert navigation.item_for_path("/").key == "home"
    assert navigation.item_for_path("/pedidos/").key == "orders"
    assert navigation.item_for_path("/pedidos/preparar/").key == "prepare"
    assert navigation.item_for_path("/pedidos/123/").key == "orders"
    assert navigation.item_for_path("/ml/preguntas/4/").key == "questions"
    assert navigation.item_for_path("/no-existe/") is None


@pytest.mark.django_db
def test_grupos_de_la_barra_lateral_por_rol(users_by_role):
    groups = {r: [g.group.key for g in Navigation(u, "/").groups] for r, u in users_by_role.items()}
    assert groups[DEPOSITO] == ["hoy", "pedidos", "preparacion", "catalogo"]
    assert groups[VENDEDOR] == ["hoy", "pedidos", "ml", "catalogo", "mayoristas"]
    assert groups[ADMIN][-1] == "sistema" and len(groups[ADMIN]) == 11
    assert "sistema" not in groups[VENTAS]
    # «Avisos» vive en la campana, no en la barra lateral.
    admin_items = [i.key for g in Navigation(users_by_role[ADMIN], "/").groups for i in g.items]
    assert "alerts" not in admin_items and "usage" in admin_items


# ── Esqueleto nuevo con interruptor por usuario ────────────────────────────────


@pytest.mark.django_db
def test_solo_quien_activa_el_interruptor_ve_el_esqueleto_nuevo(client, users_by_role):
    deposito, ventas = users_by_role[DEPOSITO], users_by_role[VENTAS]
    client.force_login(deposito)
    resp = client.post(reverse("accounts:ui_switch"), {"ui_v2": "1", "next": "/pedidos/"})
    assert resp.status_code == 302 and resp["Location"] == "/pedidos/"
    html = client.get("/pedidos/").content.decode()
    assert 'data-ui="v2"' in html and "ui-sidebar" in html
    UserPreference.objects.create(user=ventas, ui_v2=False)
    client.force_login(ventas)
    html = client.get("/pedidos/").content.decode()
    assert 'data-ui="v2"' not in html and "Probar el diseño nuevo" in html


@pytest.mark.django_db
def test_un_clic_vuelve_al_anterior_y_se_recuerda(client, users_by_role):
    user = users_by_role[VENTAS]
    UserPreference.objects.create(user=user, ui_v2=True)
    client.force_login(user)
    assert "Volver a la versión anterior" in client.get("/").content.decode()
    client.post(reverse("accounts:ui_switch"), {"ui_v2": "0"})
    client.logout()
    client.force_login(user)
    assert 'data-ui="v2"' not in client.get("/").content.decode()


@pytest.mark.django_db
def test_el_interruptor_no_redirige_afuera(client, users_by_role):
    client.force_login(users_by_role[VENTAS])
    resp = client.post(reverse("accounts:ui_switch"), {"ui_v2": "1", "next": "https://malo.example.com/"})
    assert resp["Location"] == "/"


@pytest.mark.django_db
def test_esqueleto_nuevo_accesible(client, users_by_role):
    user = users_by_role[DEPOSITO]
    UserPreference.objects.create(user=user, ui_v2=True)
    client.force_login(user)
    html = client.get("/pedidos/preparar/").content.decode()
    assert 'href="#contenido"' in html and "Saltar al contenido" in html and 'id="contenido"' in html
    assert '<nav class="ui-sidebar" aria-label="Navegación principal">' in html
    current = re.findall(r'<a class="ui-navitem[^"]*" href="([^"]+)" aria-current="page"', html)
    assert current == ["/pedidos/preparar/"]
    # el grupo de la página actual está abierto
    assert re.search(r'<details class="ui-navgroup" open data-group="preparacion">', html)
    assert re.search(r'<details class="ui-navgroup" data-group="pedidos">', html)
    # el depósito no ve grupos que no le tocan
    sidebar = re.search(r'<nav class="ui-sidebar".*?</nav>', html, re.S).group(0)
    assert "Mercado Libre" not in sidebar and "Sistema" not in sidebar and "Catálogo" in sidebar


@pytest.mark.django_db
def test_contadores_con_espacio_reservado(client, users_by_role):
    """Los contadores llegan después pero ya tienen su lugar: no mueven el diseño."""
    user = users_by_role[VENTAS]
    UserPreference.objects.create(user=user, ui_v2=True)
    client.force_login(user)
    html = client.get("/").content.decode()
    assert '<span class="ui-count" data-count="questions"></span>' in html
    assert "data-ml-counters" in html
    data = client.get(reverse("ml:counters") + "?formato=json").json()
    assert set(data) == {"questions", "threads", "claims"}
    bell = client.get(reverse("alerts:bell") + "?formato=numero")
    assert bell.status_code == 200 and "🔔" not in bell.content.decode()


@pytest.mark.django_db
def test_mensajes_del_sistema_en_el_esqueleto_nuevo(client, users_by_role):
    user = users_by_role[VENTAS]
    client.force_login(user)
    resp = client.post(reverse("accounts:ui_switch"), {"ui_v2": "1"}, follow=True)
    html = resp.content.decode()
    assert "ui-alert--success" in html and "Estás usando el diseño nuevo" in html


@pytest.mark.django_db
def test_paginas_principales_andan_con_el_esqueleto_nuevo(client, users_by_role):
    user = users_by_role[ADMIN]
    UserPreference.objects.create(user=user, ui_v2=True)
    client.force_login(user)
    for item in navigation.all_items():
        resp = client.get(item.url)
        assert resp.status_code == 200, item.url
        assert 'data-ui="v2"' in resp.content.decode(), item.url


# ── Buscador global ─────────────────────────────────────────────────────────────


@pytest.fixture
def datos_busqueda(db):
    from apps.catalog.models import Product, Variant
    from apps.conversations.models import Question
    from apps.customers.models import Customer
    from apps.integrations.models import Channel
    from apps.sales.models import SalesDocument

    channel = Channel.objects.get_or_create(code="tiendanube", defaults={"name": "Tiendanube"})[0]
    customer = Customer.objects.create(legal_name="Natación Quilmes SRL", tax_id="30712345678")
    order = SalesDocument.objects.create(
        channel=channel, customer=customer, channel_reference="TN-55123", issued_at=timezone.now()
    )
    product = Product.objects.create(name="Antiparras Pro Racing")
    variant = Variant.objects.create(product=product, sku="ANT-PRO-NEG")
    question = Question.objects.create(
        channel=Channel.objects.get_or_create(code="mercadolibre", defaults={"name": "Mercado Libre"})[0],
        external_id="q1",
        text="¿Las antiparras tienen protección UV?",
        asker_nickname="NADADOR22",
    )
    return {"order": order, "variant": variant, "question": question}


@pytest.mark.django_db
def test_busca_por_pedido_cuit_sku_producto_y_pregunta(client, admin_user, datos_busqueda):
    client.force_login(admin_user)
    url = reverse("core:search")

    def hrefs(q):
        return client.get(url, {"q": q, "fragmento": "1"}).content.decode()

    d = datos_busqueda
    assert reverse("sales:detail", args=[d["order"].pk]) in hrefs("55123")
    assert reverse("sales:detail", args=[d["order"].pk]) in hrefs("30712345678")
    assert reverse("sales:detail", args=[d["order"].pk]) in hrefs("quilmes")
    assert reverse("catalog:detail", args=[d["variant"].pk]) in hrefs("ANT-PRO")
    assert reverse("catalog:detail", args=[d["variant"].pk]) in hrefs("racing")
    assert reverse("ml:question_detail", args=[d["question"].pk]) in hrefs("protección")
    assert reverse("sales:dispatch") in hrefs("despacho")  # accesos directos a pantallas


@pytest.mark.django_db
def test_nunca_devuelve_lo_que_el_rol_no_puede_ver(client, users_by_role, datos_busqueda):
    url = reverse("core:search")
    d = datos_busqueda
    client.force_login(users_by_role[DEPOSITO])  # sin preguntas de ML
    html = client.get(url, {"q": "antiparras", "fragmento": "1"}).content.decode()
    assert reverse("ml:question_detail", args=[d["question"].pk]) not in html
    assert reverse("catalog:detail", args=[d["variant"].pk]) in html
    html = client.get(url, {"q": "auditor", "fragmento": "1"}).content.decode()
    assert reverse("audit:list") not in html
    client.force_login(
        users_by_role[VENDEDOR]
    )  # sin clientes mayoristas → sí (view_customeraccount); sin reportes
    html = client.get(url, {"q": "reportes", "fragmento": "1"}).content.decode()
    assert reverse("reports:summary") not in html


@pytest.mark.django_db
def test_buscador_accesible_y_estados_vacios(client, users_by_role, datos_busqueda):
    user = users_by_role[VENTAS]
    UserPreference.objects.create(user=user, ui_v2=True)
    client.force_login(user)
    html = client.get("/").content.decode()
    assert 'role="combobox"' in html and 'aria-controls="ui-search-list"' in html and 'role="listbox"' in html
    assert "(tecla /)" in html  # el placeholder dice cómo abrirlo
    url = reverse("core:search")
    short = client.get(url, {"q": "a", "fragmento": "1"}).content.decode()
    assert "al menos 2 letras" in short
    none = client.get(url, {"q": "zzzzqqq", "fragmento": "1"}).content.decode()
    assert "No encontramos nada" in none and "CUIT" in none
    found = client.get(url, {"q": "antiparras", "fragmento": "1"}).content.decode()
    assert 'role="option"' in found and 'role="group"' in found and 'aria-selected="false"' in found
    page = client.get(url, {"q": "antiparras"})
    assert page.status_code == 200 and "Antiparras Pro Racing" in page.content.decode()


@pytest.mark.django_db
def test_buscador_responde_rapido_y_con_pocas_consultas(
    client, admin_user, datos_busqueda, django_assert_max_num_queries
):
    client.force_login(admin_user)
    url = reverse("core:search")
    client.get(url, {"q": "calentar", "fragmento": "1"})
    start = time.perf_counter()
    with django_assert_max_num_queries(15):
        client.get(url, {"q": "antiparras", "fragmento": "1"})
    assert (
        time.perf_counter() - start
    ) < 1.0  # meta 300 ms en producción; acá hay margen por el entorno de test


@pytest.mark.django_db
def test_buscador_requiere_sesion(client):
    resp = client.get(reverse("core:search"), {"q": "algo"})
    assert resp.status_code == 302 and "/cuenta/login/" in resp["Location"]
