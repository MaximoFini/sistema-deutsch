from django.apps import AppConfig


class TreasuryConfig(AppConfig):
    name = "apps.treasury"
    verbose_name = "Tesorería"

    def ready(self):
        from apps.sales.signals import payment_confirmed, payment_reverted

        from . import payments

        # weak=False: con la referencia débil por defecto, la función se descartaría (ver apps/inventory/apps.py).
        payment_confirmed.connect(
            payments.on_payment_confirmed, weak=False, dispatch_uid="treasury.on_payment_confirmed"
        )
        payment_reverted.connect(
            payments.on_payment_reverted, weak=False, dispatch_uid="treasury.on_payment_reverted"
        )
