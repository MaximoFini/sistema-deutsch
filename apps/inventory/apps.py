from django.apps import AppConfig


class InventoryConfig(AppConfig):
    name = "apps.inventory"
    verbose_name = "Stock"

    def ready(self):
        from apps.sales.signals import order_placed, order_status_changed

        from . import orders

        order_status_changed.connect(orders.on_status_changed, dispatch_uid="inventory.on_status_changed")
        order_placed.connect(
            lambda sender, document, **kw: orders.reserve(document), dispatch_uid="inventory.on_placed"
        )
