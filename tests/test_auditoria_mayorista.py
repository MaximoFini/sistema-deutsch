# ruff: noqa: F811
"""Auditoría de la tienda mayorista: login de internos, IP real, vinculación por CUIT, vencimiento, comprobantes."""

from datetime import timedelta
from unittest import mock

import pytest
from django.core import mail as djmail
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.accounts.roles import ADMIN
from apps.customers.models import Customer
from apps.sales import states
from apps.sales.models import SalesDocument
from apps.wholesale import accounts, invitations, payments
from apps.wholesale.models import CustomerAccount, OutboundEmail, PaymentReceipt, WholesaleOrder
from apps.wholesale.views import client_ip
from tests.test_mayorista import PASSWORD, registration_data
from tests.test_mayorista_operacion import (  # noqa: F401  (fixtures)
    _clear_cache,
    customer,
    login,
    malla,
    order_for,
    receipt_file,
    staff,
)

pytestmark = pytest.mark.django_db


# ── 1. Un usuario interno no entra por la tienda ─────────────────────────────


def test_internal_user_cannot_log_in_through_the_store(staff):
    response = Client().post(
        reverse("store:login"), {"username": staff[ADMIN].email, "password": "clave-de-test-123"}
    )
    assert response.status_code == 200
    assert "El email o la contraseña no son correctos" in response.content.decode()
    assert "_auth_user_id" not in response.wsgi_request.session


def test_store_customer_still_logs_in(customer):
    client = Client()
    response = client.post(reverse("store:login"), {"username": customer.user.email, "password": PASSWORD})
    assert response.status_code == 302
    assert "_auth_user_id" in client.session


# ── 2. IP real detrás del proxy ──────────────────────────────────────────────


def test_client_ip_ignores_forwarded_for_by_default(settings):
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6")
    assert client_ip(request) == "10.0.0.1"
    settings.TRUSTED_PROXY_COUNT = 0
    assert client_ip(request) == "10.0.0.1"


def test_client_ip_uses_last_trusted_entry(settings):
    settings.TRUSTED_PROXY_COUNT = 1
    spoofed = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9")
    assert client_ip(spoofed) == "203.0.113.9"  # lo que agregó el proxy, no lo que escribió el cliente
    bare = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1")
    assert client_ip(bare) == "10.0.0.1"


def test_prod_settings_define_proxy_trust():
    from pathlib import Path

    text = (Path(__file__).resolve().parent.parent / "config/settings/prod.py").read_text(encoding="utf-8")
    for needle in ("TRUSTED_PROXY_COUNT", "AXES_IPWARE_PROXY_COUNT", "AXES_IPWARE_META_PRECEDENCE_ORDER"):
        assert needle in text
    assert "SECURE_REDIRECT_EXEMPT" in text and "health" in text


# ── 3. Vinculación por CUIT solo con el mismo email ──────────────────────────


def _existing_and_registration(customer_email, register_email="compras@natatorio.test"):
    data = registration_data(email=register_email)
    existing = Customer.objects.create(
        kind=Customer.Kind.WHOLESALE,
        legal_name="Natatorio SRL",
        tax_id_type="CUIT",
        tax_id=data["cuit"],
        email=customer_email,
    )
    account = accounts.register(data=data, password=PASSWORD)
    return existing, account


def test_plan_links_registration_only_when_email_matches():
    existing, account = _existing_and_registration("Compras@Natatorio.test")
    row = next(d for d in invitations.plan() if d.customer.pk == existing.pk)
    assert row.action == invitations.LINK and not row.excluded


def test_plan_excludes_registration_with_other_email_for_manual_review():
    existing, account = _existing_and_registration("duenio@natatorio.test")
    row = next(d for d in invitations.plan() if d.customer.pk == existing.pk)
    assert row.excluded and row.reason == invitations.EMAIL_MISMATCH
    assert "duenio@natatorio.test" in row.detail and account.user.email in row.detail
    report = invitations.prepare()
    assert report.linked == 0
    account.refresh_from_db()
    assert account.customer_id is None and account.status == CustomerAccount.Status.PENDING


def test_approve_refuses_mismatched_email_until_confirmed(staff):
    existing, account = _existing_and_registration("duenio@natatorio.test")
    with pytest.raises(accounts.AccountError, match="otro email"):
        accounts.approve(account, user=staff[ADMIN])
    account.refresh_from_db()
    assert account.status == CustomerAccount.Status.PENDING and account.customer_id is None
    assert accounts.approve(account, user=staff[ADMIN], confirm_link=True).pk == existing.pk


def test_approve_screen_shows_email_comparison(staff):
    existing, account = _existing_and_registration("duenio@natatorio.test")
    html = login(staff[ADMIN]).get(reverse("wholesale_customers:detail", args=[account.pk])).content.decode()
    assert "duenio@natatorio.test" in html and account.user.email in html
    assert "Confirmo que es el mismo cliente" in html
    # el POST sin confirmar no aprueba
    login(staff[ADMIN]).post(
        reverse("wholesale_customers:action", args=[account.pk]), {"action": "approve"}, follow=True
    )
    account.refresh_from_db()
    assert account.status == CustomerAccount.Status.PENDING
    login(staff[ADMIN]).post(
        reverse("wholesale_customers:action", args=[account.pk]),
        {"action": "approve", "confirm_link": "1"},
    )
    account.refresh_from_db()
    assert account.status == CustomerAccount.Status.APPROVED and account.customer_id == existing.pk


# ── 6. El vencimiento no cancela lo que cambió mientras tanto ────────────────


def test_expire_orders_rechecks_status_under_lock(customer, malla):
    doc = order_for(customer, malla)
    order = WholesaleOrder.objects.get(document=doc)
    real = payments._awaiting_transfers
    stale = list(
        real()
        .filter(expires_at__lte=order.expires_at + timedelta(hours=1))
        .select_related("document__customer")
    )
    assert stale
    # entre la lista y el bloqueo, el pedido pasó a «nuevo» (ya pagado y confirmado)
    SalesDocument.objects.filter(pk=doc.pk).update(status=states.NEW)

    class Fake:
        def filter(self, *a, **k):
            return self

        def select_related(self, *a, **k):
            return stale

    with mock.patch.object(payments, "_awaiting_transfers", lambda: Fake()):
        result = payments.expire_orders(now=order.expires_at + timedelta(hours=1))
    assert result["expired"] == 0
    doc.refresh_from_db()
    assert doc.status == states.NEW


# ── 9 y 13. Comprobantes: máximo por pedido y pedido vencido ─────────────────


def test_receipts_are_capped_per_order(customer, malla):
    doc = order_for(customer, malla)
    for _ in range(payments.MAX_RECEIPTS_PER_ORDER):
        payments.upload_receipt(doc, receipt_file(), user=customer.user)
    with pytest.raises(payments.PaymentError, match="máximo"):
        payments.upload_receipt(doc, receipt_file(), user=customer.user)
    assert PaymentReceipt.objects.filter(document=doc).count() == payments.MAX_RECEIPTS_PER_ORDER


def test_upload_receipt_rejected_when_order_expired(customer, malla):
    doc = order_for(customer, malla)
    WholesaleOrder.objects.filter(document=doc).update(expires_at=timezone.now() - timedelta(minutes=1))
    with pytest.raises(payments.PaymentError, match="venció"):
        payments.upload_receipt(doc, receipt_file(), user=customer.user)
    assert not PaymentReceipt.objects.exists()


# ── 11. Tope a la recuperación de contraseña ─────────────────────────────────


def test_password_reset_is_rate_limited(customer, settings):
    settings.STORE_PASSWORD_RESETS_PER_HOUR = 2
    djmail.outbox.clear()
    client = Client()
    for _ in range(4):
        response = client.post(reverse("store:password_reset"), {"email": customer.user.email})
        assert response.status_code == 302 and response.url == reverse("store:password_reset_done")
    assert len(djmail.outbox) == 2  # el resto responde igual pero no manda nada


# ── 14. Se purga el enlace de los emails de invitación ───────────────────────


def _invitation_email(status, body="Entrá a /invitacion/abcdefghijklmnopqrstuvwxyz0123456789/"):
    return OutboundEmail.objects.create(
        to="a@b.test",
        template_code="invitation",
        subject="Invitación",
        body_text=body,
        body_html=body,
        status=status,
    )


def test_purge_invitation_email_bodies():
    sent = _invitation_email(OutboundEmail.Status.SENT)
    expired = _invitation_email(OutboundEmail.Status.EXPIRED)
    pending = _invitation_email(OutboundEmail.Status.PENDING)
    other = OutboundEmail.objects.create(
        to="a@b.test",
        template_code="order_expired",
        subject="x",
        body_text="hola",
        body_html="hola",
        status=OutboundEmail.Status.SENT,
    )
    assert invitations.purge_sent_bodies() == 2
    for row in (sent, expired):
        row.refresh_from_db()
        assert "abcdefghijkl" not in row.body_text and row.body_html == ""
    pending.refresh_from_db()
    other.refresh_from_db()
    assert "abcdefghijkl" in pending.body_text and other.body_text == "hola"
    assert invitations.purge_sent_bodies() == 0  # idempotente


def test_purge_task_registered():
    from apps.wholesale import tasks

    assert tasks.purge_invitation_bodies(0) == {"purged": 0}


# ── 17. El buscador «en nombre de» no explota con dígitos raros ──────────────


def test_acting_pick_post_with_superscript_digit(staff):
    response = login(staff[ADMIN]).post(reverse("store:acting"), {"account": "²"}, follow=True)
    assert response.status_code == 200
    assert "No encontramos ese cliente" in response.content.decode()
    big = login(staff[ADMIN]).post(reverse("store:acting"), {"account": "9" * 30}, follow=True)
    assert big.status_code == 200
