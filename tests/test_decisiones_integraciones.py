"""Decisiones del dueño: token secreto en el webhook de Mercado Libre y /health sin detalles."""

import json
from unittest import mock

import pytest
from django.db import OperationalError
from django.test import Client, override_settings
from django.urls import reverse

from tests import ml_samples as S
from tests.test_auditoria_integraciones import ml_connected  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db

TOKEN = "token-de-test-ml-webhook"


def _payload():
    return {
        "resource": "/orders/1",
        "topic": "orders_v2",
        "application_id": 5555,
        "user_id": int(S.SELLER),
    }


def _post(path, payload=None):
    return Client().post(path, data=json.dumps(payload or _payload()), content_type="application/json")


def test_webhook_con_token_correcto_se_acepta(ml_connected):  # noqa: F811
    assert _post(f"/hooks/mercadolibre/{TOKEN}/").status_code == 200


def test_webhook_con_token_incorrecto_es_403(ml_connected):  # noqa: F811
    assert _post("/hooks/mercadolibre/otro-token/").status_code == 403


def test_ruta_vieja_sin_token_ya_no_sirve(ml_connected):  # noqa: F811
    assert _post("/hooks/mercadolibre/").status_code in (403, 404)


def test_sin_token_configurado_rechaza_todo(ml_connected):  # noqa: F811
    with override_settings(ML_WEBHOOK_TOKEN=""):
        assert _post(f"/hooks/mercadolibre/{TOKEN}/").status_code == 403
        assert _post("/hooks/mercadolibre/x/").status_code == 403


def test_token_correcto_pero_payload_ajeno_sigue_siendo_403(ml_connected):  # noqa: F811
    assert _post(f"/hooks/mercadolibre/{TOKEN}/", {**_payload(), "application_id": 1}).status_code == 403


def test_token_no_se_loguea(ml_connected, caplog):  # noqa: F811
    _post("/hooks/mercadolibre/token-secreto-equivocado/")
    assert "token-secreto-equivocado" not in caplog.text
    assert TOKEN not in caplog.text


def test_estado_avisa_que_falta_el_token_y_no_lo_muestra(admin_client):
    with override_settings(ML_WEBHOOK_TOKEN=""):
        response = admin_client.get(reverse("integrations:status"))
    assert response.context["ml"]["webhook_missing"] is True
    assert "ML_WEBHOOK_TOKEN" in response.context["ml"]["missing"]
    assert "Falta configurar: ML_WEBHOOK_TOKEN" in response.content.decode()


def test_estado_junta_el_token_con_las_demas_faltantes(admin_client):
    with override_settings(ML_WEBHOOK_TOKEN="", ML_APP_ID=""):
        content = admin_client.get(reverse("integrations:status")).content.decode()
    assert "Falta configurar: ML_APP_ID, ML_WEBHOOK_TOKEN" in content


def test_estado_muestra_la_url_sin_el_token(admin_client):
    content = admin_client.get(reverse("integrations:status")).content.decode()
    assert "/hooks/mercadolibre/&lt;TOKEN&gt;/" in content
    assert TOKEN not in content


def test_health_ok_es_solo_texto_ok(client):
    response = client.get("/health/")
    assert response.status_code == 200
    assert response.content == b"ok"


def test_health_con_base_caida_es_solo_error(client):
    with mock.patch("apps.core.views.connection.cursor", side_effect=OperationalError("secreto interno")):
        response = client.get("/health/")
    assert response.status_code == 503
    assert response.content == b"error"
