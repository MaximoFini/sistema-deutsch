# ruff: noqa: F811
"""Decisiones del dueño sobre la tienda mayorista: límite de crédito, comprobante sin revisar,
cobros de pedidos cerrados con motivo y registro sin pistas."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.roles import ADMIN, VENDEDOR
from apps.alerts.models import Alert
from apps.audit.models import AuditLog
from apps.sales import manual, states
from apps.sales.models import SalesDocument
from apps.wholesale import checkout, payments
from apps.wholesale.access import Shopper
from apps.wholesale.models import CustomerAccount, WholesaleOrder
from tests.test_mayorista import make_cuit, registration_data, set_stock
from tests.test_mayorista_operacion import (  # noqa: F401  (fixtures y ayudas)
    _clear_cache,
    customer,
    login,
    malla,
    order_for,
    receipt_file,
    staff,
)

pytestmark = pytest.mark.django_db

ORDER_TOTAL = Decimal("24200.00")  # 2 × 10.000 neto + IVA


def enable_credit(account, limit, malla=None):
    if malla is not None:
        for variant in malla[1].values():
            set_stock(variant, 100)
    account.credit_enabled = True
    account.save(update_fields=["credit_enabled"])
    c = account.customer
    c.credit_enabled = True
    c.credit_limit = limit
    c.save()


def acting_shopper(account, user):
    return Shopper(account=account, user=user, acting=True)


# ── 1. Límite de crédito ─────────────────────────────────────────────────────


def test_credit_limit_blocks_with_clear_amounts(customer, malla):
    enable_credit(customer, Decimal("50000"), malla)
    first = order_for(customer, malla, payment="account")
    order_for(customer, malla, payment="account")
    assert first.total == ORDER_TOTAL
    with pytest.raises(checkout.CreditLimitExceeded) as exc:
        order_for(customer, malla, payment="account")
    text = str(exc.value)
    assert "límite" in text and "50.000" in text and "48.400" in text and "24.200" in text
    assert WholesaleOrder.objects.filter(payment_method="account").count() == 2


def test_credit_limit_empty_or_zero_means_no_limit(customer, malla):
    for limit in (None, Decimal("0")):
        enable_credit(customer, limit, malla)
        order_for(customer, malla, payment="account")
        order_for(customer, malla, payment="account")
    assert WholesaleOrder.objects.filter(payment_method="account").count() == 4


def test_credit_limit_ignores_cancelled_and_paid_orders(customer, malla):
    enable_credit(customer, Decimal("30000"), malla)
    doc = order_for(customer, malla, payment="account")
    with pytest.raises(checkout.CreditLimitExceeded):
        order_for(customer, malla, payment="account")
    SalesDocument.objects.filter(pk=doc.pk).update(status=states.CANCELLED)
    order_for(customer, malla, payment="account")  # el cancelado ya no cuenta


def test_credit_limit_admin_can_authorize_and_it_is_audited(customer, malla, staff):
    enable_credit(customer, Decimal("30000"), malla)
    order_for(customer, malla, payment="account")
    # un vendedor comprando en nombre del cliente no puede pasarse
    with pytest.raises(checkout.CreditLimitExceeded):
        order_for(
            customer,
            malla,
            payment="account",
            shopper=acting_shopper(customer, staff[VENDEDOR]),
            authorize_credit_excess=True,
        )
    # el cliente por su cuenta tampoco, aunque mande el parámetro
    with pytest.raises(checkout.CreditLimitExceeded):
        order_for(customer, malla, payment="account", authorize_credit_excess=True)
    doc = order_for(
        customer,
        malla,
        payment="account",
        shopper=acting_shopper(customer, staff[ADMIN]),
        authorize_credit_excess=True,
    )
    log = AuditLog.objects.get(action="wholesale.credit_limit_authorized")
    assert log.actor == staff[ADMIN] and log.object_id == str(doc.pk)
    assert log.after["limite"] == "30000.00" and log.after["queda_en"] == "48400.00"


def test_checkout_form_shows_authorization_only_to_admin_acting(customer, malla, staff):
    from apps.wholesale.forms import CheckoutForm

    assert "authorize_credit" not in CheckoutForm(payments=[]).fields
    assert "authorize_credit" in CheckoutForm(payments=[], can_authorize_credit=True).fields


# ── 2. Comprobante sin revisar ───────────────────────────────────────────────


def test_receipt_freezes_72h_then_alerts_then_cancels_24h_later(customer, malla):
    doc = order_for(customer, malla)
    payments.upload_receipt(doc, receipt_file(), user=customer.user)
    last = doc.receipts.get().created_at
    WholesaleOrder.objects.filter(document=doc).update(expires_at=last - timedelta(hours=1))

    def run(hours):
        return payments.expire_orders(now=last + timedelta(hours=hours))

    assert run(71) == {"expired": 0, "with_receipt": 1}
    assert not Alert.objects.filter(alert_type__code="wholesale.receipt_unreviewed").exists()

    assert run(73) == {"expired": 0, "with_receipt": 1}
    assert Alert.objects.filter(alert_type__code="wholesale.receipt_unreviewed").count() == 1
    assert run(74)["expired"] == 0 and run(80)["expired"] == 0  # el aviso no se repite ni cancela antes
    assert Alert.objects.filter(alert_type__code="wholesale.receipt_unreviewed").count() == 1
    doc.refresh_from_db()
    assert doc.status == states.AWAITING_PAYMENT

    notified = WholesaleOrder.objects.get(document=doc).receipt_review_notified_at
    assert payments.expire_orders(now=notified + timedelta(hours=25))["expired"] == 1
    doc.refresh_from_db()
    assert doc.status == states.CANCELLED
    assert WholesaleOrder.objects.get(document=doc).reservation_released_at is not None


def test_receipt_review_window_is_configurable(customer, malla, settings, monkeypatch):
    monkeypatch.setattr(payments, "RECEIPT_REVIEW_HOURS", 10)
    doc = order_for(customer, malla)
    payments.upload_receipt(doc, receipt_file(), user=customer.user)
    last = doc.receipts.get().created_at
    WholesaleOrder.objects.filter(document=doc).update(expires_at=last - timedelta(hours=1))
    payments.expire_orders(now=last + timedelta(hours=11))
    assert Alert.objects.filter(alert_type__code="wholesale.receipt_unreviewed").count() == 1


# ── 3. Cobros de pedidos cerrados ────────────────────────────────────────────


@pytest.mark.parametrize("status", [states.DELIVERED, states.CANCELLED])
def test_closed_order_payment_needs_reason_and_is_audited(customer, malla, staff, status):
    doc = order_for(customer, malla, payment="cash", delivery="pickup", carrier="")
    SalesDocument.objects.filter(pk=doc.pk).update(status=status)
    doc.refresh_from_db()
    with pytest.raises(manual.ManualOrderError):
        manual.update_payment(doc, paid=True, method="cash", user=staff[ADMIN])
    with pytest.raises(manual.ManualOrderError):
        manual.update_payment(doc, paid=True, method="cash", user=staff[ADMIN], reason="   ")
    with pytest.raises(manual.ManualOrderError):
        manual.update_payment(doc, paid=True, method="cash", user=staff[ADMIN], reason="x" * 301)
    assert not AuditLog.objects.filter(action="order.closed_payment_edited").exists()
    manual.update_payment(doc, paid=True, method="cash", user=staff[ADMIN], reason="Lo cobraron en mostrador")
    log = AuditLog.objects.get(action="order.closed_payment_edited")
    assert log.metadata["motivo"] == "Lo cobraron en mostrador"
    assert log.before["cobrado"] is False and log.after["cobrado"] is True


def test_open_order_payment_does_not_need_reason(customer, malla, staff):
    doc = order_for(customer, malla, payment="cash", delivery="pickup", carrier="")
    manual.update_payment(doc, paid=True, method="cash", user=staff[ADMIN])
    assert not AuditLog.objects.filter(action="order.closed_payment_edited").exists()


def test_closed_order_payment_view_requires_reason(customer, malla, staff):
    doc = order_for(customer, malla, payment="cash", delivery="pickup", carrier="")
    SalesDocument.objects.filter(pk=doc.pk).update(status=states.DELIVERED)
    client = login(staff[ADMIN])
    url = reverse("sales:manual_edit", args=[doc.pk, "cobro"])
    client.post(url, {"paid": "1", "payment_method": "cash"})
    assert not doc.payments.filter(status="confirmed").exists()
    client.post(url, {"paid": "1", "payment_method": "cash", "reason": "Error de carga"})
    assert doc.payments.filter(status="confirmed").exists()


# ── 4. Registro sin pistas ───────────────────────────────────────────────────


def test_register_same_answer_for_new_and_existing_cuit_or_email(client, customer):
    url = reverse("store:register")
    new = client.post(url, registration_data(cuit=make_cuit("30", "71234567"), email="nuevo@x.test"))
    same_cuit = client.post(url, registration_data(cuit=customer.cuit, email="otro@x.test"))
    same_email = client.post(
        url, registration_data(cuit=make_cuit("30", "70000001"), email=customer.user.email)
    )
    assert new.status_code == same_cuit.status_code == same_email.status_code == 302
    assert new.url == same_cuit.url == same_email.url == reverse("store:register_done")
    done = client.get(reverse("store:register_done")).content.decode()
    assert "Recibimos tu solicitud. Si podemos avanzar te escribimos por email." in done
    for body in (same_cuit, same_email):
        assert "ya tiene una cuenta" not in body.content.decode()
    assert CustomerAccount.objects.filter(user__email="otro@x.test").count() == 0
