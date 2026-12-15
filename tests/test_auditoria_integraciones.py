"""Auditoría de integraciones (TN, ML, conversaciones, importador de Contabilium): una prueba por bug corregido.

Todo con API simulada (respx): ningún test toca un canal real.
"""

import io
import json
import zipfile
from datetime import timedelta
from decimal import Decimal
from unittest import mock

import httpx
import pytest
import respx
from cryptography.fernet import Fernet
from django.core.management import call_command
from django.db import connection
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.roles import VENTAS
from apps.alerts.models import Alert
from apps.catalog import contabilium_import as ci
from apps.catalog.models import Listing, Product, StoreCategory, Variant
from apps.conversations import health
from apps.conversations.models import Message, Question
from apps.customers.models import Customer
from apps.integrations import credentials, services
from apps.integrations.adapters.mercadolibre import auth as ml_auth
from apps.integrations.adapters.mercadolibre import claims, listings, messages, questions, shipments
from apps.integrations.adapters.mercadolibre import orders as ml_orders
from apps.integrations.adapters.mercadolibre.client import MLClient
from apps.integrations.adapters.tiendanube import catalog as tn_catalog
from apps.integrations.adapters.tiendanube import oauth as tn_oauth
from apps.integrations.adapters.tiendanube import orders as tn_orders
from apps.integrations.adapters.tiendanube import privacy
from apps.integrations.adapters.tiendanube.adapter import signature_is_valid
from apps.integrations.adapters.tiendanube.client import TiendanubeClient
from apps.integrations.checks import check_field_encryption_key
from apps.integrations.http import ChannelClient, ChannelHTTPError
from apps.integrations.models import Channel, ChannelCredential, InboundEvent, SyncRun
from apps.sales.models import Shipment
from tests import ml_samples as S
from tests import tn_samples

pytestmark = pytest.mark.django_db

TN_API = "https://api.tiendanube.com/2025-03/8434848"
ML_API = "https://api.mercadolibre.com"


# ── Fixtures ─────────────────────────────────────────────────────────────


@pytest.fixture
def tn_connected(db):
    credentials.save("tiendanube", {"access_token": "TN-TOKEN", "store_id": "8434848", "scope": ""})


@pytest.fixture
def tn_api(tn_connected):
    with respx.mock(base_url=TN_API, assert_all_called=False) as m:
        yield m


@pytest.fixture
def ml_connected(db):
    credentials.save(
        "mercadolibre",
        {
            "access_token": "ACCESS-1",
            "refresh_token": "REFRESH-1",
            "expires_at": (timezone.now() + timedelta(hours=5)).isoformat(),
            "user_id": S.SELLER,
            "scope": "x",
        },
    )


@pytest.fixture
def ml_api(ml_connected):
    with respx.mock(base_url=ML_API, assert_all_called=False) as m:
        yield m


@pytest.fixture
def ml(ml_connected):
    return MLClient(sleep=lambda s: None)


@pytest.fixture
def variants(db):
    p = Product.objects.create(name="Buzo")
    return [Variant.objects.create(product=p, sku=s) for s in ("BUZ-001-M-NEG", "BUZ-001-L-NEG", "GOR-010")]


def advisory_locks() -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND pid = pg_backend_pid()")
        return cursor.fetchone()[0]


# ── 1. Corridas con errores no mueven la ventana ─────────────────────────


def test_run_with_item_errors_does_not_advance_since(db):
    channel = Channel.objects.get(code="tiendanube")
    sinces = []

    def fn(since):
        sinces.append(since)
        return {"orders": 1, "errors": [{"id": 9, "error": "boom"}]}

    run1 = services.run_reconciliation("tiendanube", job="orders_x", fn=fn)
    run2 = services.run_reconciliation("tiendanube", job="orders_x", fn=fn)
    assert run1.status == SyncRun.Status.PARTIAL and run2.status == SyncRun.Status.PARTIAL
    assert sinces == [None, None]  # la segunda corrida repite la misma ventana
    # y una corrida limpia sí cuenta como OK y mueve la ventana
    ok = services.run_reconciliation("tiendanube", job="orders_x", fn=lambda since: {"orders": 2, "errors": []})
    nxt = []
    services.run_reconciliation("tiendanube", job="orders_x", fn=lambda since: nxt.append(since) or {})
    assert ok.status == SyncRun.Status.OK and nxt == [ok.started_at - timedelta(minutes=10)]
    assert channel.sync_runs.count() == 4


def test_status_card_shows_error_count(admin_client):
    channel = Channel.objects.get(code="tiendanube")
    SyncRun.objects.create(
        channel=channel, job="orders", status=SyncRun.Status.PARTIAL, stats={"errors": [{"id": 1}, {"id": 2}]}
    )
    response = admin_client.get(reverse("integrations:status"))
    card = next(c for c in response.context["cards"] if c["channel"].code == "tiendanube")
    assert card["partial_errors"] == 2
    assert "2 elementos con error" in response.content.decode()


# ── 2. Advisory lock en upsert_order ─────────────────────────────────────


def test_tn_upsert_order_takes_advisory_lock(db):
    assert advisory_locks() == 0
    tn_orders.upsert_order(tn_samples.order())
    assert advisory_locks() >= 1  # el lock de transacción queda tomado dentro de la transacción del test


def test_ml_upsert_order_takes_advisory_lock(variants):
    assert advisory_locks() == 0
    ml_orders.upsert_order(S.order())
    assert advisory_locks() >= 1


def test_lock_entity_is_called_with_channel_and_order_key(db):
    with mock.patch.object(tn_orders, "lock_entity") as lock:
        tn_orders.upsert_order(tn_samples.order(order_id=777))
    lock.assert_called_once_with("tiendanube", "order:777")


# ── 3. ML listings: no cerrar con errores o lista vacía ──────────────────


def test_listings_not_closed_when_multiget_fails(ml_api, ml, variants):
    Listing.objects.create(
        channel=Channel.objects.get(code="mercadolibre"), external_id="MLA-X", title="X", status="active"
    )
    ml_api.get(f"/users/{S.SELLER}/items/search").mock(
        return_value=httpx.Response(200, json={"results": ["MLA1001", "MLA-X"]})
    )
    ml_api.get("/items").mock(
        return_value=httpx.Response(
            200, json=[{"code": 200, "body": S.item()}, {"code": 500, "body": {"id": "MLA-X"}}]
        )
    )
    stats = listings.import_all(ml)
    assert stats["errors"] and stats["closed"] == 0
    assert Listing.objects.get(external_id="MLA-X").status == "active"


def test_listings_not_closed_when_list_is_empty(ml_api, ml, variants):
    Listing.objects.create(
        channel=Channel.objects.get(code="mercadolibre"), external_id="MLA-X", title="X", status="active"
    )
    ml_api.get(f"/users/{S.SELLER}/items/search").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    stats = listings.import_all(ml)
    assert stats["closed"] == 0 and stats["errors"]
    assert Listing.objects.get(external_id="MLA-X").status == "active"
    run = services.run_reconciliation("mercadolibre", job="listings_t", fn=lambda since: listings.import_all(ml))
    assert run.status == SyncRun.Status.PARTIAL


# ── 4. TN catálogo vacío ─────────────────────────────────────────────────


def test_tn_empty_catalog_aborts_instead_of_deactivating(tn_api, variants):
    tn_catalog.upsert_product(tn_samples.product())
    tn_api.get("/categories").mock(return_value=httpx.Response(200, json=[]))
    tn_api.get("/products").mock(return_value=httpx.Response(200, json=[]))
    client = TiendanubeClient.from_credentials(sleep=lambda s: None)
    with pytest.raises(tn_catalog.CatalogListingEmpty, match="vacío"):
        tn_catalog.import_all(client)
    assert Variant.objects.get(sku="BUZ-001-M-NEG").is_active
    assert Product.objects.filter(is_active=False).count() == 0


def test_tn_empty_category_list_keeps_existing_tree(tn_api):
    StoreCategory.objects.create(external_id="1", name="Buzos")
    tn_api.get("/categories").mock(return_value=httpx.Response(200, json=[]))
    client = TiendanubeClient.from_credentials(sleep=lambda s: None)
    assert tn_catalog.sync_categories(client) == 0
    assert StoreCategory.objects.filter(external_id="1").exists()


# ── 7. Los POST no se reintentan ─────────────────────────────────────────


@respx.mock(base_url="https://api.fake")
def test_post_is_not_retried_on_5xx_or_network_error(respx_mock, db):
    route = respx_mock.post("/x").mock(return_value=httpx.Response(503))
    client = ChannelClient("fake", base_url="https://api.fake", sleep=lambda s: None, max_retries=3)
    with pytest.raises(ChannelHTTPError):
        client.post("/x", json={})
    assert route.call_count == 1
    route.mock(side_effect=httpx.ConnectError("caído"))
    with pytest.raises(ChannelHTTPError):
        client.post("/x", json={})
    assert route.call_count == 2  # un solo intento más, sin reintentos


@respx.mock(base_url="https://api.fake")
def test_post_is_retried_on_429_and_get_still_retries(respx_mock, db):
    route = respx_mock.post("/x").mock(side_effect=[httpx.Response(429), httpx.Response(200, json={"ok": 1})])
    client = ChannelClient("fake", base_url="https://api.fake", sleep=lambda s: None)
    assert client.post("/x", json={}).json() == {"ok": 1} and route.call_count == 2
    get_route = respx_mock.get("/y").mock(side_effect=[httpx.Response(503), httpx.Response(200, json={})])
    client.get("/y")
    assert get_route.call_count == 2


def test_send_message_does_not_retry_on_server_error(ml_api, ml, users_by_role, variants):
    doc, _ = ml_orders.upsert_order(S.order())
    route = ml_api.post(f"/messages/packs/2000001/sellers/{S.SELLER}").mock(return_value=httpx.Response(502))
    with pytest.raises(messages.MessagingBlocked):
        messages.send(ml, doc, "hola", user=users_by_role[VENTAS])
    assert route.call_count == 1 and not Message.objects.exists()


# ── 8. Rechazo de respuesta: errores de red no son "texto inválido" ──────


@pytest.mark.parametrize("status", [403, 429, 500, 503])
def test_answer_transient_errors_do_not_mark_text_invalid(ml_api, ml, users_by_role, status):
    q = questions.upsert_question(S.question())
    ml_api.post("/answers").mock(return_value=httpx.Response(status, json={}))
    with pytest.raises(ChannelHTTPError):
        questions.answer(ml, q, "Hola", user=users_by_role[VENTAS])
    q.refresh_from_db()
    assert q.status == Question.Status.UNANSWERED and q.answer_error == "" and q.draft_answer == "Hola"


def test_answer_without_response_reraises_network_error(ml_api, ml, users_by_role):
    q = questions.upsert_question(S.question())
    ml_api.post("/answers").mock(side_effect=httpx.ConnectError("boom"))
    with pytest.raises(ChannelHTTPError):
        questions.answer(ml, q, "Hola", user=users_by_role[VENTAS])
    q.refresh_from_db()
    assert q.status == Question.Status.UNANSWERED and "inválido" not in q.answer_error


def test_answer_400_is_still_text_rejection(ml_api, ml, users_by_role):
    q = questions.upsert_question(S.question())
    ml_api.post("/answers").mock(return_value=httpx.Response(400, json={"message": "bad text"}))
    with pytest.raises(questions.AnswerRejected):
        questions.answer(ml, q, "Hola", user=users_by_role[VENTAS])
    q.refresh_from_db()
    assert q.status == Question.Status.ERROR


# ── 9. Mensaje enviado sin id: se sincroniza el hilo, sin duplicar ───────


def test_send_without_id_syncs_thread_and_does_not_duplicate(ml_api, ml, users_by_role, variants):
    doc, _ = ml_orders.upsert_order(S.order())
    ml_api.post(f"/messages/packs/2000001/sellers/{S.SELLER}").mock(return_value=httpx.Response(201, json={}))
    real = S.message(mid="real-1", from_seller=True, text="Te llega mañana")
    real["message_date"]["created"] = timezone.now().isoformat()
    ml_api.get(f"/messages/packs/2000001/sellers/{S.SELLER}").mock(
        return_value=httpx.Response(200, json={"messages": [real]})
    )
    sent = messages.send(ml, doc, "Te llega mañana", user=users_by_role[VENTAS])
    assert sent.external_id == "real-1" and sent.sent_by == users_by_role[VENTAS]
    messages.upsert_message(real, S.SELLER)  # llega también por aviso de ML
    assert Message.objects.count() == 1 and not Message.objects.filter(external_id__startswith="local-").exists()


def test_local_message_is_adopted_by_the_real_one(ml_api, ml, users_by_role, variants):
    doc, _ = ml_orders.upsert_order(S.order())
    ml_api.post(f"/messages/packs/2000001/sellers/{S.SELLER}").mock(return_value=httpx.Response(201, json={}))
    ml_api.get(f"/messages/packs/2000001/sellers/{S.SELLER}").mock(
        return_value=httpx.Response(200, json={"messages": []})  # ML todavía no lo lista
    )
    sent = messages.send(ml, doc, "Hola", user=users_by_role[VENTAS])
    assert sent.external_id.startswith("local-")
    messages.upsert_message(S.message(mid="real-2", from_seller=True, text="Hola"), S.SELLER)
    assert Message.objects.count() == 1
    only = Message.objects.get()
    assert only.external_id == "real-2" and only.sent_by == users_by_role[VENTAS]


# ── 10. Conexión: respuestas raras → OAuthError, webhooks fallidos → aviso ──


def test_tn_exchange_code_with_html_response_is_oauth_error():
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="<html>no es json</html>"))
    with pytest.raises(tn_oauth.OAuthError):
        tn_oauth.exchange_code("code", transport=transport)


def test_tn_connect_with_incomplete_token_is_oauth_error(db, admin_user):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"access_token": "A"}))
    with pytest.raises(tn_oauth.OAuthError):
        tn_oauth.connect(code="c", actor=admin_user, transport=transport)
    assert not ChannelCredential.objects.filter(channel__code="tiendanube").exists()


def test_tn_connect_survives_webhook_registration_failure(db, admin_user):
    def handler(request):
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "A", "user_id": 8434848, "scope": "read_products"})
        return httpx.Response(500)

    with override_settings(TN_WEBHOOKS_BASE_URL="https://sistema.example.com"):
        report = tn_oauth.connect(
            code="c", actor=admin_user, transport=httpx.MockTransport(handler)
        )
    assert report["webhooks"]["mode"] == "error"
    assert ChannelCredential.objects.filter(channel__code="tiendanube").exists()


def test_ml_exchange_and_connect_bad_responses_are_oauth_error(db, admin_user):
    with mock.patch.object(ml_auth, "_token_request", return_value=httpx.Response(200, text="<html>")):
        with pytest.raises(ml_auth.OAuthError):
            ml_auth.exchange_code("c")
    with mock.patch.object(ml_auth, "_token_request", return_value=httpx.Response(200, json={})):
        with pytest.raises(ml_auth.OAuthError):
            ml_auth.connect(code="c", actor=admin_user)
    with mock.patch.object(
        ml_auth,
        "_token_request",
        return_value=httpx.Response(200, json={"access_token": "A", "user_id": 1, "expires_in": "x"}),
    ):
        with pytest.raises(ml_auth.OAuthError):
            ml_auth.connect(code="c", actor=admin_user)


# ── 11. Privacidad: el match por email solo con ExternalRef de TN ────────


def test_privacy_email_match_requires_tn_external_ref(db):
    local = Customer.objects.create(kind="retail", legal_name="Del local", email="ana@example.com")
    assert privacy.find_customer({"email": "ana@example.com"}) is None
    from apps.integrations.services import link_external

    link_external("tiendanube", local, "55")
    assert privacy.find_customer({"email": "ANA@example.com"}) == local
    result = privacy.handle("customers_redact", {"customer": {"email": "otro@example.com"}})
    assert result == "sin cliente"


# ── 12. Alerta de desconexión de TN con fecha ────────────────────────────


def test_tn_disconnect_alert_dedupe_includes_date(tn_connected, users_by_role):
    tn_oauth.disconnect("La app fue desinstalada.")
    key = Alert.objects.get(alert_type__code="integration.disconnected").dedupe_key
    assert f"{timezone.localdate():%Y%m%d}" in key
    credentials.save("tiendanube", {"access_token": "T2", "store_id": "1"})
    with mock.patch.object(tn_oauth.timezone, "localdate", return_value=timezone.localdate() + timedelta(days=1)):
        tn_oauth.disconnect("La app fue desinstalada.")
    assert Alert.objects.filter(alert_type__code="integration.disconnected").count() == 2


# ── 13. TN conserva los datos locales del envío ──────────────────────────


def test_tn_update_keeps_local_shipment_fields(db):
    doc = tn_orders.upsert_order(tn_samples.order())
    shipment = doc.shipments.get()
    shipment.packages = 3
    shipment.label_printed_at = timezone.now()
    shipment.label_print_count = 2
    shipment.save()
    tn_orders.upsert_order(tn_samples.order(updated_at="2026-11-13T10:00:00+0000", shipping_status="shipped"))
    again = Shipment.objects.get(document=doc)
    assert again.pk == shipment.pk and again.packages == 3 and again.label_print_count == 2
    assert again.label_printed_at is not None and again.status == "shipped"


# ── 14. Dedupe de un minuto: se puede reencolar si ya terminó ────────────


def test_dedupe_requeues_when_previous_event_is_done_or_failed(db, in_memory_queue):
    event, created = services.receive_event("tiendanube", "order/updated", "k", {"id": 1, "event": "x"}, {})
    assert created
    InboundEvent.objects.filter(pk=event.pk).update(status="done")
    again, created2 = services.receive_event("tiendanube", "order/updated", "k", {"id": 1, "event": "x"}, {})
    assert again.pk == event.pk and created2
    assert InboundEvent.objects.get().status == "pending"
    # si sigue pendiente, no se vuelve a encolar
    _, created3 = services.receive_event("tiendanube", "order/updated", "k", {"id": 1, "event": "x"}, {})
    assert not created3
    InboundEvent.objects.update(status="failed", attempts=5)
    _, created4 = services.receive_event("tiendanube", "order/updated", "k", {"id": 1, "event": "x"}, {})
    assert created4 and InboundEvent.objects.get().attempts == 0
    assert len(in_memory_queue.jobs) == 3


# ── 15. PROCESSING solo si está viejo ────────────────────────────────────


def test_processing_event_is_taken_only_when_stale(db, in_memory_queue):
    from apps.integrations.tasks import process_event  # noqa: F401

    channel = Channel.objects.get(code="tiendanube")
    event = InboundEvent.objects.create(
        channel=channel, topic="sin-handler", dedupe_key="p1", payload={}, status="processing"
    )
    services.process(event.pk)  # recién cambió: lo tiene otro worker
    event.refresh_from_db()
    assert event.status == "processing" and event.attempts == 0
    InboundEvent.objects.filter(pk=event.pk).update(updated_at=timezone.now() - services.STUCK_AFTER * 2)
    services.process(event.pk)
    event.refresh_from_db()
    assert event.status == "ignored" and event.attempts == 1


def test_requeue_stuck_returns_processing_to_pending(db, in_memory_queue):
    channel = Channel.objects.get(code="tiendanube")
    event = InboundEvent.objects.create(
        channel=channel, topic="sin-handler", dedupe_key="p2", payload={}, status="processing"
    )
    InboundEvent.objects.filter(pk=event.pk).update(updated_at=timezone.now() - services.STUCK_AFTER * 2)
    assert services.requeue_stuck() == 1
    event.refresh_from_db()
    assert event.status == "pending"
    services.process(event.pk)  # y ahora sí se procesa
    event.refresh_from_db()
    assert event.status == "ignored"


# ── 16. Reclamos: hora local en la alerta ────────────────────────────────


def test_claim_alert_uses_local_time(ml_api, ml, users_by_role, variants):
    ml_orders.upsert_order(S.order())
    claims.upsert_claim(ml, S.claim(due="2026-11-15T15:00:00.000+00:00"))  # 12:00 en Argentina
    alert = Alert.objects.get(alert_type__code="ml.claim_opened")
    assert "15/11 12:00" in alert.body


# ── 17. HMAC no ASCII y payloads que no son objetos ──────────────────────


def test_tn_non_ascii_signature_is_forbidden_not_500(client):
    body = json.dumps({"event": "order/created", "id": 1}).encode()
    assert not signature_is_valid(body, "firmá-inválida-ñ")
    response = client.post(
        "/hooks/tiendanube/", data=body, content_type="application/json",
        HTTP_X_LINKEDSTORE_HMAC_SHA256="firmá-inválida-ñ",
    )
    assert response.status_code == 403


def sign(body: bytes) -> str:
    import hashlib
    import hmac

    return hmac.new(b"secreto-de-test", body, hashlib.sha256).hexdigest()


@pytest.mark.parametrize("body", [b"[1, 2]", b'"hola"', b"\xff\xfe", b"123"])
def test_tn_webhook_non_object_payload_is_400(client, body):
    response = client.post(
        "/hooks/tiendanube/", data=body, content_type="application/json",
        HTTP_X_LINKEDSTORE_HMAC_SHA256=sign(body),
    )
    assert response.status_code == 400


@pytest.mark.parametrize("body", [b"[1, 2]", b"\xff\xfe", b"null"])
def test_tn_privacy_webhook_bad_payload_is_400(client, body):
    url = reverse("tn_privacy:privacy", args=["customers_redact"])
    response = client.post(
        url, data=body, content_type="application/json", HTTP_X_LINKEDSTORE_HMAC_SHA256=sign(body)
    )
    assert response.status_code == 400
    non_ascii = client.post(
        url, data=b"{}", content_type="application/json", HTTP_X_LINKEDSTORE_HMAC_SHA256="ñandú"
    )
    assert non_ascii.status_code == 403


@pytest.mark.parametrize("body", [b"[1, 2]", b"\xff\xfe", b'"x"', b"7"])
def test_ml_webhook_non_object_payload_is_403_not_500(ml_connected, body):
    response = Client().post("/hooks/mercadolibre/token-de-test-ml-webhook/", data=body, content_type="application/json")
    assert response.status_code == 403


# ── 18. "Configurado" incluye los secretos; chequeo de la clave ──────────


def test_status_says_exactly_which_variable_is_missing(admin_client):
    with override_settings(ML_APP_ID="", ML_CLIENT_SECRET="", TN_CLIENT_SECRET=""):
        response = admin_client.get(reverse("integrations:status"))
    content = response.content.decode()
    assert response.context["ml"]["missing"] == ["ML_APP_ID", "ML_CLIENT_SECRET"]
    assert response.context["tn"]["missing"] == ["TN_CLIENT_SECRET"]
    assert "Falta configurar: ML_APP_ID, ML_CLIENT_SECRET" in content
    assert "Falta configurar: TN_CLIENT_SECRET" in content
    assert not response.context["ml"]["configured"] and not response.context["tn"]["configured"]
    assert "ml-secreto-de-test" not in content


def test_status_configured_when_all_present(admin_client):
    response = admin_client.get(reverse("integrations:status"))
    assert response.context["ml"]["configured"] and response.context["tn"]["configured"]


def test_system_check_warns_about_bad_encryption_key():
    with override_settings(FIELD_ENCRYPTION_KEYS=["esto-no-es-una-clave"]):
        warnings = check_field_encryption_key(None)
    assert [w.id for w in warnings] == ["integrations.W002"]
    assert "esto-no-es-una-clave" not in warnings[0].msg
    with override_settings(FIELD_ENCRYPTION_KEYS=[""]):
        assert [w.id for w in check_field_encryption_key(None)] == ["integrations.W001"]
    with override_settings(FIELD_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        assert check_field_encryption_key(None) == []


def test_manage_check_registers_the_check():
    call_command("check")  # no explota con la configuración de test


def test_decrypt_with_wrong_key_is_credentials_missing(db):
    credentials.save("tiendanube", {"access_token": "x"})
    with override_settings(FIELD_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        with pytest.raises(credentials.CredentialsMissing):
            credentials.get("tiendanube")


# ── 20. Reconexión con otra cuenta ───────────────────────────────────────


def test_tn_reconnect_with_other_store_leaves_alert_and_reconnects(tn_connected, admin_user):
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, json={"access_token": "N", "user_id": 999, "scope": "read_products"})
    )
    report = tn_oauth.connect(code="c", actor=admin_user, transport=transport)
    assert report["account_changed"] is True
    assert credentials.get("tiendanube")["store_id"] == "999"  # no se bloquea
    assert Alert.objects.filter(title__contains="OTRA tienda").count() == 1


def test_tn_reconnect_same_store_has_no_alert(tn_connected, admin_user):
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, json={"access_token": "N", "user_id": 8434848, "scope": "read_products"})
    )
    assert tn_oauth.connect(code="c", actor=admin_user, transport=transport)["account_changed"] is False
    assert not Alert.objects.filter(title__contains="OTRA").exists()


def test_ml_reconnect_with_other_account_leaves_alert(ml_connected, admin_user):
    response = httpx.Response(
        200, json={"access_token": "N", "refresh_token": "R", "expires_in": 21600, "user_id": 424242}
    )
    with mock.patch.object(ml_auth, "_token_request", return_value=response):
        cred = ml_auth.connect(code="c", actor=admin_user)
    assert cred["account_changed"] is True and credentials.get("mercadolibre")["user_id"] == "424242"
    assert Alert.objects.filter(title__contains="OTRA cuenta").count() == 1


# ── 22. Adjuntos de ML ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("content_type", "disposition"),
    [("image/png", "inline"), ("application/pdf", "inline"), ("text/html", "attachment"), ("image/svg+xml", "attachment")],
)
def test_attachment_served_inline_only_for_pdf_and_photos(
    client, users_by_role, variants, ml_api, content_type, disposition
):
    ml_orders.upsert_order(S.order())
    msg = messages.upsert_message(S.message(), S.SELLER)
    msg.attachments = [{"filename": "x_adj", "original_filename": "adj"}]
    msg.save()
    ml_api.get("/messages/attachments/x_adj").mock(
        return_value=httpx.Response(200, content=b"<script>1</script>", headers={"content-type": content_type})
    )
    client.force_login(users_by_role[VENTAS])
    response = client.get(reverse("ml:attachment", args=["2000001", "x_adj"]))
    assert response["Content-Disposition"].startswith(disposition)
    assert response["X-Content-Type-Options"] == "nosniff"
    if disposition == "attachment":
        assert response["Content-Type"] == "application/octet-stream"


# ── 23. Etiqueta: ZIP vacío ──────────────────────────────────────────────


def test_label_empty_zip_is_clear_error(ml_api, ml, variants):
    ml_orders.upsert_order(S.order())
    ml_api.get("/shipments/40001").mock(return_value=httpx.Response(200, json=S.shipment()))
    ml_api.get("/shipments/40001/sla").mock(return_value=httpx.Response(404))
    ml_api.get("/orders/2000001/billing_info").mock(return_value=httpx.Response(404))
    shipment = shipments.refresh(ml, 40001)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("carpeta/", "")
    ml_api.get("/shipment_labels").mock(return_value=httpx.Response(200, content=buf.getvalue()))
    with pytest.raises(shipments.LabelNotReady, match="vacío"):
        shipments.get_label(ml, shipment, "pdf")
    ml_api.get("/shipment_labels").mock(return_value=httpx.Response(200, content=b"PK\x03\x04roto"))
    with pytest.raises(shipments.LabelNotReady, match="dañado"):
        shipments.get_label(ml, shipment, "pdf")


# ── 24. TN get_all valida la lista ───────────────────────────────────────


def test_tn_get_all_rejects_non_list(tn_api):
    tn_api.get("/products").mock(return_value=httpx.Response(200, json={"error": "algo"}))
    client = TiendanubeClient.from_credentials(sleep=lambda s: None)
    with pytest.raises(ChannelHTTPError, match="lista"):
        list(client.get_all("/products"))


# ── 25. health.size_chart: merge sin pisar datos ─────────────────────────


def test_size_chart_merge_does_not_overwrite_concurrent_changes(ml_api, variants):
    listing = Listing.objects.create(
        channel=Channel.objects.get(code="mercadolibre"),
        external_id="MLA9",
        title="X",
        status="active",
        data={"size_grid_id": "G1"},
    )
    stale = Listing.objects.get(pk=listing.pk)  # copia en memoria con data vieja
    Listing.objects.filter(pk=listing.pk).update(data={"size_grid_id": "G1", "sub_status": ["paused_x"]})
    ml_api.get("/catalog/charts/G1").mock(
        return_value=httpx.Response(
            200,
            json={
                "main_attribute": {"attributes": [{"id": "SIZE"}]},
                "rows": [{"attributes": [{"id": "SIZE", "name": "Talle", "values": [{"name": "M"}]}]}],
            },
        )
    )
    chart = health.size_chart(stale, client=MLClient(sleep=lambda s: None))
    data = Listing.objects.get(pk=listing.pk).data
    assert chart and data["size_chart"]["grid_id"] == "G1"
    assert data["sub_status"] == ["paused_x"]  # lo que cambió en paralelo se conserva


# ── Contabilium: archivo sin filas válidas, números, csv, tamaño ─────────


def test_contabilium_file_without_valid_rows_is_rejected(admin_user):
    with pytest.raises(ci.ImportFileError, match="ninguna fila válida"):
        ci.create_preview(filename="p.csv", content=b"codigo;nombre;stock\n", user=admin_user)
    with pytest.raises(ci.ImportFileError, match="ninguna fila válida"):
        ci.create_preview(
            filename="p.csv", content=b"codigo;nombre;stock\nA1;x;NaN\nA2;y;abc\n", user=admin_user
        )


def test_contabilium_preview_counts_missing_and_apply_keeps_error_rows(admin_user):
    csv = b"codigo;nombre;stock\nA1;Uno;3\nA2;Dos;1\n"
    ci.apply_import(ci.create_preview(filename="p.csv", content=csv, user=admin_user), user=admin_user)
    preview = ci.create_preview(
        filename="q.csv", content=b"codigo;nombre;stock\nA1;Uno;4\nA2;Dos;NaN\nB9;Otro;2\n", user=admin_user
    )
    assert preview.summary["missing"] == 0  # A2 trae error pero el código vino: no es "faltante"
    preview2 = ci.create_preview(filename="r.csv", content=b"codigo;nombre;stock\nB9;Otro;2\n", user=admin_user)
    assert preview2.summary["missing"] == 2
    stats = ci.apply_import(preview, user=admin_user)
    assert stats["missing"] == 0
    assert Listing.objects.get(channel__code="contabilium", external_id="A2").status == "active"


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "1e30", "9999999999999", float("nan"), float("inf")])
def test_parse_number_rejects_nan_infinity_and_huge(value):
    with pytest.raises(ValueError):
        ci.parse_number(value)


def test_parse_number_accepts_normal_values():
    assert ci.parse_number("$ 1.234,56") == Decimal("1234.56")
    assert ci.parse_number(10**12) == Decimal(10**12)
    assert ci.parse_number("") is None


def test_contabilium_csv_error_becomes_import_file_error(admin_user):
    with mock.patch.object(ci.csv, "reader", side_effect=ci.csv.Error("field larger than field limit")):
        with pytest.raises(ci.ImportFileError, match="CSV"):
            ci.create_preview(filename="p.csv", content=b"codigo\nA1\n", user=admin_user)


def test_contabilium_size_checked_before_reading_everything(admin_user, settings):
    settings.CONTABILIUM_MAX_FILE_MB = 1

    class Upload:
        size = 2 * 1024 * 1024
        read_calls = 0

        def read(self, n=-1):
            Upload.read_calls += 1
            return b""

    with pytest.raises(ci.ImportFileError, match="supera"):
        ci.parse_file("p.csv", Upload())
    assert Upload.read_calls == 0  # ni siquiera lo leyó
    with pytest.raises(ci.ImportFileError, match="supera"):
        ci.parse_file("p.csv", b"x" * (1024 * 1024 + 1))
    stream = io.BytesIO(b"codigo\n" + b"A\n" * (600 * 1024))  # más de 1 MB sin atributo .size
    with pytest.raises(ci.ImportFileError, match="supera"):
        ci.parse_file("p.csv", stream)
    assert stream.tell() <= 1024 * 1024 + 1  # leyó como mucho el límite + 1
