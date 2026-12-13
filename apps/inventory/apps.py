from django.apps import AppConfig


class InventoryConfig(AppConfig):
    name = "apps.inventory"
    verbose_name = "Stock"

    def ready(self):
        from apps.sales.signals import order_placed, order_status_changed

        from . import orders

        order_status_changed.connect(orders.on_status_changed, dispatch_uid="inventory.on_status_changed")
        # weak=False: con la referencia débil por defecto, Python descarta la lambda enseguida y la reserva
        # de stock de los pedidos nuevos nunca se ejecutaba.
        order_placed.connect(
            lambda sender, document, **kw: orders.reserve(document),
            weak=False,
            dispatch_uid="inventory.on_placed",
        )
