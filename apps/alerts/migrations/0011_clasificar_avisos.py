from django.db import migrations

# código: (nivel, dueño, acción esperada). Tabla de docs/ux/alertas.md; Deutsch la revisa y la puede
# cambiar desde la administración de tipos de aviso.
CLASSIFICATION = {
    "backup.failed": ("critical", "Administrador", "Revisar el backup y volver a correrlo hoy."),
    "catalog.unknown_sku": ("warning", "Ventas", "Vincular el SKU en Catálogo › Sin vincular."),
    "integration.disconnected": ("critical", "Administrador", "Reconectar el canal desde Integraciones."),
    "integration.event_failed": ("critical", "Administrador", "Reprocesar el evento o avisar a Maico."),
    "integration.sync_stale": ("warning", "Administrador", "Revisar que el canal esté sincronizando."),
    "integration.write_failed": ("critical", "Administrador", "Actualizar el pedido a mano en el canal."),
    "ml.claim_due": ("critical", "Ventas", "Responder el reclamo antes de que venza."),
    "ml.claim_opened": ("critical", "Ventas", "Responder el reclamo nuevo."),
    "ml.question_unanswered_long": ("critical", "Ventas", "Responder la pregunta."),
    "orders.cancelled_in_progress": (
        "warning",
        "Administrador",
        "Devolver a la estantería lo que ya estaba separado.",
    ),
    "orders.flex_due": ("critical", "Depósito", "Despachar el pedido antes del límite."),
    "orders.manual_pending": ("warning", "Ventas", "Cobrar y facturar el pedido."),
    "orders.new": ("info", "Depósito", "Ninguna por ahora: el pedido aparece en Preparar."),
    "orders.out_of_stock": (
        "critical",
        "Administrador",
        "Revisar el stock y avisar al cliente si no se puede cumplir.",
    ),
    "privacy.data_request": ("warning", "Administrador", "Responder el pedido dentro del plazo legal."),
    "returns.received_adjust_stock": (
        "warning",
        "Administrador",
        "Ajustar el stock en Contabilium y marcar la devolución.",
    ),
    "wholesale.contabilium_correction": ("warning", "Administrador", "Corregir el pedido en Contabilium."),
    "wholesale.data_change_requested": ("info", "Administrador", "Ninguna por ahora: revisar cuando haya tiempo."),
    "wholesale.email_failed": ("warning", "Administrador", "Revisar el email y reenviarlo."),
    "wholesale.order_expired": ("warning", "Administrador", "Avisar al cliente si hace falta."),
    "wholesale.receipt_uploaded": ("warning", "Administrador", "Confirmar el pago del pedido."),
    "wholesale.registration_new": ("warning", "Administrador", "Aprobar o rechazar al cliente."),
    "wholesale.shortage_reported": (
        "warning",
        "Administrador",
        "Resolver el faltante (saldo a favor o reintegro).",
    ),
}


def classify(apps, schema_editor):
    AlertType = apps.get_model("alerts", "AlertType")
    for code, (level, owner, action) in CLASSIFICATION.items():
        AlertType.objects.filter(code=code).update(severity=level, owner=owner, expected_action=action)


class Migration(migrations.Migration):
    dependencies = [("alerts", "0010_nivel_dueno_accion")]
    operations = [migrations.RunPython(classify, migrations.RunPython.noop)]
