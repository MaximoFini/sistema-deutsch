"""Roles del panel. Están definidos en código y se sincronizan después de cada migrate.

Cada módulo nuevo agrega acá los permisos que corresponden a cada rol. Los permisos
puntuales por usuario se gestionan desde la pantalla de Usuarios, no acá.
"""

ADMIN = "Administrador"
DEPOSITO = "Depósito"
VENTAS = "Ventas"
VENDEDOR = "Vendedor"

ROLE_PERMISSIONS: dict[str, list[str]] = {
    ADMIN: [
        "accounts.manage_users",
        "core.view_usage_metrics",
        "audit.view_auditlog",
        "alerts.view_alert",
        "alerts.change_alerttype",
        "integrations.view_status",
        "integrations.retry_event",
        "integrations.toggle_write_switch",
        "integrations.manage_connection",
        "conversations.view_question",
        "conversations.answer_question",
        "conversations.view_message",
        "conversations.send_message",
        "conversations.view_claim",
        "conversations.manage_saved_replies",
        "core.change_source_of_truth",
        "core.change_company_settings",
        "catalog.view_variant",
        "catalog.manage_links",
        "catalog.import_contabilium",
        "catalog.view_channel_stock",
        "catalog.view_quality",
        "catalog.view_listing_health",
        "inventory.manage_warehouses",
        "inventory.adjust_stock",
        "inventory.transfer_stock",
        "pricing.view_cost",
        "pricing.change_pricing",
        "pricing.mass_update_prices",
        "catalog.manage_rubros",
        "customers.view_customer",
        "customers.add_customer",
        "customers.change_customer",
        "accounting.view_ledger",
        "accounting.add_manual_entry",
        "accounting.delete_manual_entry",
        "accounting.change_posting_rules",
        "accounting.reprocess_entries",
        "accounting.close_period",
        "accounting.manage_cost_centers",
        "treasury.view_movement",
        "treasury.add_movement",
        "treasury.revert_movement",
        "treasury.add_fundstransfer",
        "treasury.manage_accounts",
        "treasury.view_statementline",
        "treasury.import_statement",
        "treasury.reconcile_statement",
        "purchasing.view_supplier",
        "purchasing.add_supplier",
        "purchasing.change_supplier",
        "purchasing.delete_supplier",
        "purchasing.import_suppliers",
        "purchasing.manage_purchase_categories",
        "purchasing.view_purchase",
        "purchasing.add_purchase",
        "purchasing.change_purchase",
        "purchasing.void_purchase",
        "purchasing.view_purchaseorder",
        "purchasing.add_purchaseorder",
        "purchasing.change_purchaseorder",
        "sales.view_salesdocument",
        "sales.view_quote",
        "sales.add_quote",
        "sales.change_quote",
        "sales.approve_quote",
        "sales.view_deliverynote",
        "sales.add_deliverynote",
        "sales.change_deliverynote",
        "sales.void_deliverynote",
        "sales.change_order_status",
        "sales.cancel_manual_order",
        "sales.add_manual_order",
        "sales.receive_return",
        "sales.mark_return_adjusted",
        "fulfillment.view_pickbatch",
        "fulfillment.manage_carriers",
        "reports.view_reports",
        "wholesale.view_customeraccount",
        "wholesale.manage_customers",
        "wholesale.confirm_payment",
        "wholesale.order_on_behalf",
        "wholesale.report_shortage",
        "wholesale.resolve_shortage",
        "wholesale.manage_store",
    ],
    DEPOSITO: [
        "alerts.view_alert",
        "catalog.view_variant",
        "inventory.adjust_stock",
        "inventory.transfer_stock",
        "sales.view_salesdocument",
        "sales.view_deliverynote",
        "sales.add_deliverynote",
        "sales.change_order_status",
        "sales.receive_return",
        "fulfillment.view_pickbatch",
        "wholesale.report_shortage",
    ],
    VENTAS: [
        "alerts.view_alert",
        "conversations.view_question",
        "conversations.answer_question",
        "conversations.view_message",
        "conversations.send_message",
        "conversations.view_claim",
        "conversations.manage_saved_replies",
        "catalog.view_variant",
        "catalog.manage_links",
        "catalog.view_channel_stock",
        "catalog.view_quality",
        "catalog.view_listing_health",
        "customers.view_customer",
        "customers.add_customer",
        "customers.change_customer",
        "sales.view_salesdocument",
        "sales.view_quote",
        "sales.add_quote",
        "sales.change_quote",
        "sales.approve_quote",
        "sales.view_deliverynote",
        "sales.add_deliverynote",
        "sales.change_deliverynote",
        "sales.change_order_status",
        "sales.cancel_manual_order",
        "sales.add_manual_order",
        "sales.receive_return",
        "fulfillment.view_pickbatch",
        "wholesale.view_customeraccount",
        "wholesale.report_shortage",
    ],
    VENDEDOR: [
        "alerts.view_alert",
        "catalog.view_variant",
        "customers.view_customer",
        "sales.view_salesdocument",
        "sales.view_quote",
        "sales.add_quote",
        "sales.change_quote",
        "sales.view_deliverynote",
        "conversations.view_question",
        "conversations.answer_question",
        "conversations.view_message",
        "conversations.send_message",
        "wholesale.view_customeraccount",
        "wholesale.order_on_behalf",
    ],
}

ROLE_NAMES = list(ROLE_PERMISSIONS)

# Nombre que ve el administrador en la pantalla de Usuarios (los permisos por defecto de
# Django vienen en inglés: "Can view ...").
PERMISSION_LABELS: dict[str, str] = {
    "accounts.manage_users": "Administrar usuarios, roles y permisos",
    "audit.view_auditlog": "Ver la auditoría",
    "core.view_usage_metrics": "Ver las métricas de uso del panel",
    "alerts.view_alert": "Ver avisos",
    "alerts.change_alerttype": "Configurar tipos de alerta (destinatarios y email)",
    "integrations.view_status": "Ver el estado de las integraciones",
    "integrations.retry_event": "Reprocesar eventos de integración fallidos",
    "integrations.toggle_write_switch": "Encender o apagar la escritura de stock/precio a un canal",
    "core.change_source_of_truth": "Cambiar la fuente de verdad de un dato",
    "core.change_company_settings": "Cambiar los datos de la empresa (razón social, CUIT, IVA, logo)",
    "integrations.manage_connection": "Conectar o reconectar un canal de venta",
    "conversations.view_question": "Ver las preguntas de Mercado Libre",
    "conversations.answer_question": "Responder preguntas de Mercado Libre",
    "conversations.view_message": "Ver los mensajes postventa de Mercado Libre",
    "conversations.send_message": "Enviar mensajes postventa",
    "conversations.view_claim": "Ver reclamos y devoluciones",
    "conversations.manage_saved_replies": "Crear y editar respuestas guardadas",
    "catalog.view_variant": "Ver el catálogo",
    "catalog.manage_links": "Vincular publicaciones y códigos con SKU",
    "catalog.import_contabilium": "Importar el archivo de productos de Contabilium",
    "catalog.view_channel_stock": "Ver stock y precio por canal",
    "catalog.view_quality": "Ver el panel de calidad de datos",
    "catalog.view_listing_health": "Ver la salud de las publicaciones de Mercado Libre",
    "sales.view_salesdocument": "Ver pedidos",
    "sales.change_order_status": "Cambiar el estado de los pedidos",
    "sales.cancel_manual_order": "Cancelar pedidos manuales",
    "sales.add_manual_order": "Cargar y editar pedidos manuales",
    "sales.receive_return": "Registrar devoluciones",
    "sales.mark_return_adjusted": "Marcar devoluciones como ajustadas en Contabilium",
    "sales.view_quote": "Ver presupuestos",
    "sales.add_quote": "Crear presupuestos",
    "sales.change_quote": "Editar y enviar presupuestos",
    "sales.approve_quote": "Aprobar, rechazar y convertir presupuestos",
    "sales.view_deliverynote": "Ver remitos",
    "sales.add_deliverynote": "Emitir remitos",
    "sales.change_deliverynote": "Editar remitos",
    "sales.void_deliverynote": "Anular remitos",
    "fulfillment.view_pickbatch": "Ver las tandas de preparación y su hoja de picking",
    "fulfillment.manage_carriers": "Editar la lista de expresos (transportes)",
    "inventory.manage_warehouses": "Crear, editar e inactivar depósitos",
    "inventory.adjust_stock": "Ajustar el stock de un depósito (reemplazar o modificar)",
    "inventory.transfer_stock": "Transferir stock entre depósitos",
    "pricing.view_cost": "Ver costos, rentabilidad y listas de precios",
    "pricing.change_pricing": "Cambiar costos, rentabilidad y listas de precios",
    "pricing.mass_update_prices": "Hacer aumentos masivos de precios y costos",
    "catalog.manage_rubros": "Administrar rubros y tipo de producto",
    "customers.view_customer": "Ver la ficha de los clientes",
    "customers.add_customer": "Crear clientes",
    "customers.change_customer": "Editar la ficha de los clientes",
    "accounting.view_ledger": "Ver el diario, el mayor, los balances y los reportes contables",
    "accounting.add_manual_entry": "Cargar asientos manuales",
    "accounting.delete_manual_entry": "Borrar asientos manuales",
    "accounting.change_posting_rules": "Cambiar el plan de cuentas y las cuentas por rol",
    "accounting.reprocess_entries": "Reprocesar asientos pendientes",
    "accounting.close_period": "Cambiar la fecha de restricción de carga y cerrar el ejercicio",
    "accounting.manage_cost_centers": "Administrar los centros de costo",
    "treasury.view_movement": "Ver cuentas, movimientos, transferencias y saldos de tesorería",
    "treasury.add_movement": "Cargar movimientos de caja y banco",
    "treasury.revert_movement": "Revertir movimientos y transferencias de tesorería",
    "treasury.add_fundstransfer": "Transferir plata entre cajas, bancos y billeteras",
    "treasury.manage_accounts": "Administrar cuentas, conceptos y medios de cobro de tesorería",
    "treasury.view_statementline": "Ver los extractos bancarios importados",
    "treasury.import_statement": "Importar extractos bancarios",
    "treasury.reconcile_statement": "Conciliar los movimientos contra el extracto del banco",
    "purchasing.view_supplier": "Ver los proveedores y su saldo",
    "purchasing.add_supplier": "Crear proveedores",
    "purchasing.change_supplier": "Editar la ficha de los proveedores",
    "purchasing.delete_supplier": "Borrar proveedores sin compras",
    "purchasing.import_suppliers": "Importar proveedores desde un archivo",
    "purchasing.manage_purchase_categories": "Administrar las categorías de compra",
    "purchasing.view_purchase": "Ver los comprobantes de compra y el historial de compras",
    "purchasing.add_purchase": "Cargar comprobantes de compra",
    "purchasing.change_purchase": "Editar comprobantes de compra",
    "purchasing.void_purchase": "Anular y borrar comprobantes de compra",
    "purchasing.view_purchaseorder": "Ver las órdenes de compra",
    "purchasing.add_purchaseorder": "Crear órdenes de compra",
    "purchasing.change_purchaseorder": "Editar y cancelar órdenes de compra",
    "reports.view_reports": "Ver reportes",
    "wholesale.view_customeraccount": "Ver clientes mayoristas y sus pedidos",
    "wholesale.manage_customers": "Aprobar, rechazar y suspender clientes mayoristas; habilitar cuenta corriente",
    "wholesale.confirm_payment": "Confirmar pagos de pedidos mayoristas",
    "wholesale.order_on_behalf": "Armar pedidos en la tienda mayorista en nombre de un cliente",
    "wholesale.report_shortage": "Marcar faltantes en pedidos mayoristas",
    "wholesale.resolve_shortage": "Ajustar pedidos mayoristas con faltantes (saldo a favor o reintegro)",
    "wholesale.manage_store": "Configurar la tienda mayorista (mínimo, datos bancarios, textos y emails)",
}


def sync_roles(using="default"):
    from django.contrib.auth.models import Group, Permission

    for role, perm_names in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.using(using).get_or_create(name=role)
        perms = []
        for name in perm_names:
            app_label, codename = name.split(".")
            perm = (
                Permission.objects.using(using)
                .filter(content_type__app_label=app_label, codename=codename)
                .first()
            )
            if perm is not None:  # si la app aún no migró, se completa en el próximo migrate
                perms.append(perm)
        group.permissions.set(perms)


def _last_project_app_label() -> str:
    from django.apps import apps

    labels = [c.label for c in apps.get_app_configs() if c.name.startswith("apps.")]
    return labels[-1]


def sync_roles_signal(sender, using="default", **kwargs):
    # La señal llega una vez por app, en el orden de INSTALLED_APPS; sincronizamos con la última
    # app propia (hoy `reports`, después de `wholesale`), así ya existen los permisos de todas las apps en el primer migrate.
    if getattr(sender, "label", None) != _last_project_app_label():
        return
    sync_roles(using=using)
