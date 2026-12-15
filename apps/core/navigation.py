"""Registro único de navegación del panel (M10-05, DDEV-74).

Un solo lugar define grupos, ítems, etiquetas, íconos, URL y permiso. De acá salen:
- la barra lateral agrupada del diseño nuevo (`templates/ui/layouts/v2.html`);
- el menú de siempre (`templates/_menu.html`), con sus etiquetas y su orden de antes (`legacy_*`);
- el buscador global (accesos directos a pantallas) y el marcado de la página actual.

No cambia permisos ni URLs: cada ítem usa el permiso que ya pide su vista. Los grupos y nombres son
los de la propuesta (docs/ux/propuesta-front.md §3.2); si el equipo los cambia, se cambian acá.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.urls import reverse


@dataclass(frozen=True)
class Item:
    key: str
    label: str
    url_name: str
    perms: tuple[str, ...] = ()  # alcanza con uno; vacío = cualquier usuario interno logueado
    icon: str = "dot"
    legacy_label: str = ""  # nombre en el menú de siempre ("" = no estaba)
    legacy_order: int | None = (
        None  # posición en el menú de siempre (iguales = se muestra el primero visible)
    )
    in_sidebar: bool = True  # «Avisos» vive en la campana del diseño nuevo, no en la barra lateral
    count_key: str = ""  # contador de trabajo que llega por /ml/contadores/
    keywords: tuple[str, ...] = ()  # palabras extra para el buscador (cómo lo dice el equipo)
    query: str = ""  # filtro fijo en la URL (por ejemplo «?canal=tiendanube»): no cuenta como pantalla actual

    def visible_for(self, user) -> bool:
        return not self.perms or any(user.has_perm(p) for p in self.perms)

    @property
    def url(self) -> str:
        return reverse(self.url_name) + self.query


@dataclass(frozen=True)
class Group:
    key: str
    label: str
    icon: str
    items: tuple[Item, ...] = field(default_factory=tuple)


ML_COUNTS_ORDER = 12  # en el menú de siempre, el bloque de Mercado Libre se refresca con sus contadores

NAVIGATION: tuple[Group, ...] = (
    Group(
        "hoy",
        "Hoy",
        "home",
        (Item("home", "Inicio", "core:home", icon="home", legacy_label="Inicio", legacy_order=1),),
    ),
    Group(
        "pedidos",
        "Pedidos",
        "cart",
        (
            Item(
                "orders",
                "Pedidos",
                "sales:list",
                ("sales.view_salesdocument",),
                "list",
                "Pedidos",
                2,
                keywords=("ventas", "órdenes"),
            ),
            Item(
                "returns",
                "Devoluciones",
                "sales:returns",
                ("sales.receive_return",),
                "return",
                "Devoluciones",
                7,
            ),
            Item(
                "quotes",
                "Presupuestos",
                "quotes:list",
                ("sales.view_quote",),
                "list",
                keywords=("cotización", "propuesta"),
            ),
            Item(
                "delivery_notes",
                "Remitos",
                "remitos:list",
                ("sales.view_deliverynote",),
                "truck",
                keywords=("entrega", "remito x"),
            ),
        ),
    ),
    Group(
        "preparacion",
        "Preparación y envío",
        "box",
        (
            Item(
                "prepare",
                "Preparar",
                "sales:prepare",
                ("sales.change_order_status",),
                "box",
                "Preparar",
                3,
                keywords=("picking", "armar"),
            ),
            Item(
                "batches",
                "Tandas de picking",
                "sales:batches",
                ("fulfillment.view_pickbatch",),
                "layers",
                "Tandas",
                4,
                keywords=("hoja",),
            ),
            Item(
                "dispatch",
                "Despacho",
                "sales:dispatch",
                ("sales.change_order_status",),
                "truck",
                "Despacho",
                5,
                keywords=("envío", "etiqueta", "rótulo"),
            ),
        ),
    ),
    Group(
        "ml",
        "Mercado Libre",
        "message",
        (
            Item(
                "questions",
                "Preguntas",
                "ml:questions",
                ("conversations.view_question",),
                "question",
                "Preguntas",
                ML_COUNTS_ORDER,
                count_key="questions",
            ),
            Item(
                "threads",
                "Mensajes",
                "ml:threads",
                ("conversations.view_message",),
                "message",
                "Mensajes",
                ML_COUNTS_ORDER + 1,
                count_key="threads",
                keywords=("postventa",),
            ),
            Item(
                "claims",
                "Reclamos",
                "ml:claims",
                ("conversations.view_claim",),
                "flag",
                "Reclamos",
                ML_COUNTS_ORDER + 2,
                count_key="claims",
                keywords=("mediación",),
            ),
            Item(
                "health",
                "Salud de publicaciones",
                "ml:health",
                ("catalog.view_listing_health",),
                "heart-pulse",
                "Salud",
                ML_COUNTS_ORDER + 3,
            ),
            Item(
                "ml_orders",
                "Pedidos de Mercado Libre",
                "sales:list",
                ("conversations.view_question", "catalog.view_listing_health"),
                "cart",
                keywords=("ventas de mercado libre", "meli"),
                query="?canal=mercadolibre",
            ),
            Item(
                "ml_replies",
                "Respuestas guardadas",
                "ml:saved_replies",
                ("conversations.manage_saved_replies",),
                "mail",
                keywords=("plantillas", "respuestas rápidas"),
            ),
            Item(
                "ml_connection",
                "Conexión de Mercado Libre",
                "integrations:status",
                ("integrations.view_status",),
                "plug",
                keywords=("meli", "token", "conectar"),
                query="#canal-mercadolibre",
            ),
        ),
    ),
    Group(
        "tiendanube",
        "Tiendanube",
        "store",
        (
            Item(
                "tn_orders",
                "Pedidos de Tiendanube",
                "sales:list",
                ("catalog.view_channel_stock",),
                "cart",
                keywords=("ventas de la tienda", "tn", "web"),
                query="?canal=tiendanube",
            ),
            Item(
                "tn_stock",
                "Stock y precios en la tienda",
                "catalog:channel_stock",
                ("catalog.view_channel_stock",),
                "tag",
                keywords=("tn", "publicado"),
            ),
            Item(
                "tn_unlinked",
                "Productos sin vincular",
                "catalog:unlinked",
                ("catalog.manage_links",),
                "link",
                keywords=("tn", "vincular"),
            ),
            Item(
                "tn_connection",
                "Conexión y sincronización",
                "integrations:status",
                ("integrations.view_status",),
                "plug",
                keywords=("tn", "tienda nube", "conectar", "webhooks"),
                query="#canal-tiendanube",
            ),
        ),
    ),
    Group(
        "catalogo",
        "Catálogo y stock",
        "tag",
        (
            Item(
                "catalog",
                "Catálogo",
                "catalog:list",
                ("catalog.view_variant",),
                "tag",
                "Catálogo",
                8,
                keywords=("productos", "sku"),
            ),
            Item(
                "warehouses",
                "Depósitos",
                "inventory:warehouses",
                ("inventory.manage_warehouses",),
                "box",
                keywords=("stock", "almacén"),
            ),
            Item(
                "stock_adjust",
                "Ajustes de stock",
                "inventory:adjust",
                ("inventory.adjust_stock",),
                "box",
                keywords=("inventario", "corregir stock"),
            ),
            Item(
                "stock_transfer",
                "Transferencias de stock",
                "inventory:transfer",
                ("inventory.transfer_stock",),
                "truck",
                keywords=("mover stock", "remito interno"),
            ),
            Item(
                "labels",
                "Etiquetas QR",
                "labeling:list",
                ("labeling.operate_labels",),
                "tag",
                keywords=("código de barras", "qr", "imprimir etiquetas", "escanear"),
            ),
            Item(
                "unlinked",
                "Productos sin vincular",
                "catalog:unlinked",
                ("catalog.manage_links",),
                "link",
                "Sin vincular",
                9,
            ),
            Item(
                "channel_stock",
                "Stock y precios por canal",
                "catalog:channel_stock",
                ("catalog.view_channel_stock",),
                "layers",
                "Stock y precios",
                10,
            ),
            Item(
                "quality",
                "Calidad de datos",
                "catalog:quality",
                ("catalog.view_quality",),
                "sparkle",
                "Calidad",
                11,
            ),
            Item(
                "rubros",
                "Rubros",
                "catalog:rubros",
                ("catalog.manage_rubros",),
                "tag",
                keywords=("subrubro", "categorías", "servicio"),
            ),
            Item(
                "costs",
                "Costos y rentabilidad",
                "pricing:costs",
                ("pricing.view_cost",),
                "layers",
                keywords=("costo", "margen", "precio", "rentabilidad"),
            ),
            Item(
                "price_lists",
                "Listas de precios",
                "pricing:lists",
                ("pricing.view_cost",),
                "tag",
                keywords=("lista automática", "mayorista", "minorista"),
            ),
            Item(
                "mass_update",
                "Aumento masivo",
                "pricing:mass_update",
                ("pricing.mass_update_prices",),
                "tag",
                keywords=("subir precios", "inflación", "actualizar precios"),
            ),
            Item(
                "customer_files",
                "Ficha de clientes",
                "customers:list",
                ("customers.view_customer",),
                "users",
                keywords=("cliente", "cuit", "vendedor", "descuento"),
            ),
        ),
    ),
    Group(
        "mayoristas",
        "Mayoristas",
        "users",
        (
            Item(
                "customers",
                "Clientes",
                "wholesale_customers:list",
                ("wholesale.view_customeraccount",),
                "users",
                "Mayoristas",
                16,
                keywords=("mayoristas", "aprobar"),
            ),
            Item(
                "invitations",
                "Invitaciones y solicitudes",
                "wholesale_customers:invitations",
                ("wholesale.manage_customers",),
                "mail",
            ),
            Item(
                "store_settings",
                "Tienda (configuración)",
                "store_admin:settings",
                ("wholesale.manage_store",),
                "store",
                "Mayoristas",
                16,  # en el menú de siempre era el mismo «Mayoristas» si no se ven los clientes
            ),
        ),
    ),
    Group(
        "contabilidad",
        "Contabilidad",
        "chart",
        (
            Item(
                "ledger",
                "Libro diario",
                "accounting:ledger",
                ("accounting.view_ledger",),
                "chart",
                keywords=("asientos", "contabilidad"),
            ),
            Item(
                "accounts",
                "Plan de cuentas",
                "accounting:accounts",
                ("accounting.view_ledger",),
                "chart",
                keywords=("cuentas",),
            ),
            Item(
                "accounting_pending",
                "Asientos pendientes",
                "accounting:pending",
                ("accounting.reprocess_entries",),
                "chart",
                keywords=("reprocesar",),
            ),
            Item(
                "cost_centers",
                "Centros de costo",
                "accounting:cost_centers",
                ("accounting.manage_cost_centers",),
                "chart",
            ),
            Item(
                "accounting_dates",
                "Fechas de cierre",
                "accounting:settings",
                ("accounting.close_period",),
                "chart",
                keywords=("restricción", "ejercicio"),
            ),
        ),
    ),
    Group(
        "tesoreria",
        "Tesorería",
        "wallet",
        (
            Item(
                "treasury_accounts",
                "Cajas y bancos",
                "treasury:accounts",
                ("treasury.view_movement",),
                "wallet",
                keywords=("tesorería", "caja", "banco", "billetera", "saldo"),
            ),
            Item(
                "treasury_movements",
                "Movimientos de caja y banco",
                "treasury:movements",
                ("treasury.view_movement",),
                "wallet",
                keywords=("ingreso", "egreso", "caja", "banco"),
            ),
            Item(
                "treasury_transfers",
                "Transferencias entre cuentas",
                "treasury:transfers",
                ("treasury.view_movement",),
                "wallet",
                keywords=("movimiento de fondos", "depositar"),
            ),
            Item(
                "treasury_balances",
                "Saldos de liquidez",
                "treasury:balances",
                ("treasury.view_movement",),
                "chart",
                keywords=("liquidez", "saldos"),
            ),
            Item(
                "treasury_statements",
                "Extractos bancarios",
                "treasury:statements",
                ("treasury.view_statementline",),
                "list",
                keywords=("importar", "csv", "banco"),
            ),
            Item(
                "treasury_reconcile",
                "Conciliación bancaria",
                "treasury:reconcile",
                ("treasury.reconcile_statement",),
                "check",
                keywords=("conciliar", "extracto"),
            ),
            Item(
                "treasury_rules",
                "Medios de cobro",
                "treasury:collection_rules",
                ("treasury.manage_accounts",),
                "settings",
                keywords=("cobros", "efectivo", "transferencia"),
            ),
            Item(
                "treasury_concepts",
                "Conceptos de tesorería",
                "treasury:concepts",
                ("treasury.manage_accounts",),
                "tag",
                keywords=("categorías", "comisiones"),
            ),
        ),
    ),
    Group(
        "compras",
        "Compras",
        "cart",
        (
            Item(
                "purchasing_suppliers",
                "Proveedores",
                "purchasing:suppliers",
                ("purchasing.view_supplier",),
                "users",
                keywords=("proveedor", "cuit", "saldo", "cuenta corriente de proveedores"),
            ),
            Item(
                "purchasing_purchases",
                "Compras",
                "purchasing:purchases",
                ("purchasing.view_purchase",),
                "cart",
                keywords=(
                    "comprobantes de compra",
                    "factura de compra",
                    "nota de crédito de compra",
                    "iva compras",
                ),
            ),
            Item(
                "purchasing_orders",
                "Órdenes de compra",
                "purchasing:orders",
                ("purchasing.view_purchaseorder",),
                "list",
                keywords=("oc", "pedido a proveedor"),
            ),
            Item(
                "purchasing_history",
                "Historial de compras",
                "purchasing:history",
                ("purchasing.view_purchase",),
                "chart",
                keywords=("costo de compra", "evolución del costo", "precio de compra"),
            ),
            Item(
                "purchasing_categories",
                "Categorías de compra",
                "purchasing:categories",
                ("purchasing.manage_purchase_categories",),
                "tag",
                keywords=("rubro", "categoría"),
            ),
        ),
    ),
    Group(
        "reportes",
        "Reportes",
        "chart",
        (
            Item(
                "reports",
                "Reportes",
                "reports:summary",
                ("reports.view_reports",),
                "chart",
                "Reportes",
                17,
            ),
        ),
    ),
    Group(
        "kei",
        "Soporte KEI",
        "shield",
        (
            Item(
                "platform",
                "Plataforma y rendimiento",
                "kei:dashboard",
                ("accounts.platform_admin",),
                "chart",
                keywords=("kei", "superadmin", "rendimiento", "salud"),
            ),
            Item(
                "platform_users",
                "Usuarios de todos los roles",
                "kei:users",
                ("accounts.platform_admin",),
                "users",
                keywords=("kei", "invitar", "credenciales", "enlace"),
            ),
        ),
    ),
    Group(
        "sistema",
        "Sistema",
        "settings",
        (
            Item(
                "integrations",
                "Integraciones",
                "integrations:status",
                ("integrations.view_status",),
                "plug",
                "Integraciones",
                19,
            ),
            Item(
                "users",
                "Usuarios y permisos",
                "accounts:user_list",
                ("accounts.manage_users",),
                "user",
                "Usuarios",
                20,
            ),
            Item(
                "audit",
                "Auditoría",
                "audit:list",
                ("audit.view_auditlog",),
                "shield",
                "Auditoría",
                21,
            ),
            Item(
                "carriers",
                "Expresos (transportes)",
                "sales:carriers",
                ("fulfillment.manage_carriers",),
                "truck",
                "Expresos",
                6,
            ),
            Item(
                "company",
                "Datos de la empresa",
                "core:company",
                ("core.change_company_settings",),
                "settings",
                keywords=("razón social", "cuit", "logo", "iva", "empresa"),
            ),
            Item(
                "usage",
                "Métricas de uso",
                "core:usage",
                ("core.view_usage_metrics",),
                "chart",
            ),
            Item(
                "style",
                "Sistema de diseño",
                "core:style",
                ("accounts.manage_users",),
                "sparkle",
            ),
            Item(
                "alerts",
                "Avisos",
                "alerts:list",
                ("alerts.view_alert",),
                "bell",
                "Avisos",
                18,
                in_sidebar=False,
            ),
        ),
    ),
)


def all_items() -> list[Item]:
    return [item for group in NAVIGATION for item in group.items]


def item_for_path(path: str) -> Item | None:
    """El ítem cuya URL es el prefijo más largo de `path` (Inicio solo si es exactamente «/»)."""
    best, best_len = None, -1
    for item in all_items():
        if item.query:  # atajos con filtro: la pantalla actual es la de su lista completa
            continue
        url = item.url
        if (url == "/" and path == "/") or (url != "/" and path.startswith(url)):
            if len(url) > best_len:
                best, best_len = item, len(url)
    return best


@dataclass
class NavGroup:
    group: Group
    items: list[Item]
    is_current: bool


class Navigation:
    """Navegación de un usuario en una página. Se arma una vez por pedido (perezosa)."""

    def __init__(self, user, path: str):
        self.user = user
        self.path = path
        self.current = item_for_path(path)
        visible = [i for i in all_items() if i.visible_for(user)]
        self.visible_keys = {i.key for i in visible}
        self.groups = []
        for group in NAVIGATION:
            items = [i for i in group.items if i.key in self.visible_keys and i.in_sidebar]
            if items:
                current = bool(self.current and self.current in group.items)
                self.groups.append(NavGroup(group, items, current))
        # Menú de siempre: mismo orden y etiquetas; si dos ítems comparten posición, va el primero visible.
        legacy, seen = [], set()
        for item in sorted((i for i in visible if i.legacy_order is not None), key=lambda i: i.legacy_order):
            if item.legacy_order not in seen:
                seen.add(item.legacy_order)
                legacy.append(item)
        self.legacy = legacy

    @property
    def legacy_before_ml(self):
        return [i for i in self.legacy if i.legacy_order < ML_COUNTS_ORDER]

    @property
    def legacy_ml(self):
        return [i for i in self.legacy if ML_COUNTS_ORDER <= i.legacy_order < ML_COUNTS_ORDER + 4]

    @property
    def legacy_after_ml(self):
        return [i for i in self.legacy if i.legacy_order >= ML_COUNTS_ORDER + 4]

    @property
    def has_ml_counts(self) -> bool:
        return any(i.count_key for i in self.legacy_ml)

    @property
    def current_key(self) -> str:
        return self.current.key if self.current else ""

    def shortcuts(self, query: str, limit: int = 5) -> list[Item]:
        """Pantallas que coinciden con lo buscado (para el buscador global)."""
        from .search import normalize

        q = normalize(query)
        if not q:
            return []
        hits = []
        for item in all_items():
            if item.key not in self.visible_keys:
                continue
            words = normalize(" ".join((item.label, item.legacy_label, *item.keywords)))
            if q in words:
                hits.append(item)
        return hits[:limit]
