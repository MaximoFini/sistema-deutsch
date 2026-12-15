"""OAuth de Mercado Libre y renovación atómica del token.

El access token dura ~6 h y el refresh token es de UN solo uso: cada renovación devuelve uno
nuevo y el anterior deja de servir. Por eso la renovación se hace con lock sobre la fila de la
credencial: dos workers nunca renuevan a la vez.
"""

import logging
import secrets
from datetime import timedelta
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.alerts import services as alerts
from apps.audit import services as audit
from apps.integrations import credentials
from apps.integrations.http import ChannelHTTPError
from apps.integrations.models import Channel, ChannelCredential

logger = logging.getLogger(__name__)

CHANNEL = "mercadolibre"
AUTH_URL = "https://auth.mercadolibre.com.ar/authorization"
TOKEN_URL = "https://api.mercadolibre.com/oauth/token"
REFRESH_MARGIN = timedelta(minutes=30)


class OAuthError(Exception):
    pass


NOT_CONFIGURED = "La app de Mercado Libre todavía no está configurada en el sistema. Avisale a Kei Software."
CODE_REJECTED = "La autorización venció o ya se usó: tocá Conectar de nuevo."
UNAVAILABLE = "Mercado Libre no responde. Probá en unos minutos."


class TokenRevoked(Exception):
    """El refresh token venció o fue revocado: hay que volver a autorizar."""


class TokenRefreshError(Exception):
    """Error transitorio al renovar (red, 5xx): se puede reintentar."""


def new_state() -> str:
    return secrets.token_urlsafe(24)


def authorize_url(state: str) -> str:
    if not (settings.ML_APP_ID and settings.ML_REDIRECT_URI):
        logger.warning("Falta ML_APP_ID o ML_REDIRECT_URI en la configuración")
        raise OAuthError(NOT_CONFIGURED)
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.ML_APP_ID,
            "redirect_uri": settings.ML_REDIRECT_URI,
            "state": state,
        }
    )
    return f"{AUTH_URL}?{query}"


def parse_return_url(url: str) -> tuple[str, str]:
    """Extrae (code, state) de la URL a la que volvió el navegador (modo sin servidor)."""
    query = parse_qs(urlparse(url.strip()).query)
    code = (query.get("code") or [""])[0]
    state = (query.get("state") or [""])[0]
    if not code:
        raise OAuthError(
            "La dirección que pegaste no es la correcta. Copiá la dirección completa de la página a la que "
            "volvió el navegador después de autorizar."
        )
    return code, state


def _token_request(data: dict) -> httpx.Response:
    payload = {"client_id": settings.ML_APP_ID, "client_secret": settings.ML_CLIENT_SECRET, **data}
    with httpx.Client(timeout=20) as client:
        return client.post(TOKEN_URL, data=payload, headers={"Accept": "application/json"})


def _to_credential(data: dict) -> dict:
    expires_at = timezone.now() + timedelta(seconds=int(data.get("expires_in", 21600)))
    return {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", ""),
        "expires_at": expires_at.isoformat(),
        "user_id": str(data["user_id"]),
        "scope": data.get("scope", ""),
    }


def exchange_code(code: str) -> dict:
    try:
        response = _token_request(
            {"grant_type": "authorization_code", "code": code, "redirect_uri": settings.ML_REDIRECT_URI}
        )
    except httpx.TransportError as exc:
        logger.warning("No se pudo contactar a Mercado Libre para el token: %s", exc)
        raise OAuthError(UNAVAILABLE) from exc
    if response.status_code >= 500:
        logger.warning("Mercado Libre respondió %s al pedir el token", response.status_code)
        raise OAuthError(UNAVAILABLE)
    if response.status_code != 200:
        detail = (
            response.json().get("message", "")
            if response.headers.get("content-type", "").startswith("application/json")
            else ""
        )
        logger.warning("Mercado Libre rechazó el código (%s): %s", response.status_code, detail)
        raise OAuthError(CODE_REJECTED)
    try:
        data = response.json()
    except ValueError as exc:
        logger.warning("Mercado Libre devolvió una respuesta que no es JSON al pedir el token")
        raise OAuthError(UNAVAILABLE) from exc
    if not isinstance(data, dict):
        raise OAuthError(UNAVAILABLE)
    return data


def _previous_user_id() -> str | None:
    try:
        return str(credentials.get(CHANNEL).get("user_id") or "") or None
    except credentials.CredentialsMissing:
        return None


def connect(*, code: str, actor, request=None) -> dict:
    try:
        return _connect(code=code, actor=actor, request=request)
    except OAuthError:
        raise
    except (ValueError, KeyError, TypeError, ChannelHTTPError) as exc:
        logger.warning("Respuesta inesperada de Mercado Libre al conectar: %s: %s", type(exc).__name__, exc)
        raise OAuthError(CODE_REJECTED) from exc


def _connect(*, code: str, actor, request=None) -> dict:
    data = exchange_code(code)
    cred = _to_credential(data)
    previous = _previous_user_id()
    cred_changed = bool(previous and previous != cred["user_id"])
    with transaction.atomic():
        credentials.save(CHANNEL, cred, expires_at=cred["expires_at"])
        Channel.objects.filter(code=CHANNEL).update(is_active=True)
        audit.record(
            actor,
            "integration.connected",
            Channel.objects.get(code=CHANNEL),
            request=request,
            after={"user_id": cred["user_id"], "previous_user_id": previous, "scope": cred["scope"]},
        )
    if cred_changed:
        # No se bloquea la reconexión, pero queda a la vista: pasó a otra cuenta de vendedor.
        alerts.emit(
            "integration.disconnected",
            title="Mercado Libre se reconectó con OTRA cuenta",
            body=(
                f"Antes estaba el vendedor {previous} y ahora el {cred['user_id']}. Si no era lo esperado, "
                "reconectá con la cuenta correcta desde Integraciones."
            ),
            link_url="/integraciones/",
            dedupe_key=f"ml-account-changed:{previous}->{cred['user_id']}:{timezone.localdate():%Y%m%d}",
        )
    return {**cred, "account_changed": cred_changed}


def _remaining(data: dict) -> timedelta:
    from django.utils.dateparse import parse_datetime

    expires = parse_datetime(data.get("expires_at") or "")
    return (expires - timezone.now()) if expires else timedelta(0)


def get_credentials() -> dict:
    return credentials.get(CHANNEL)


def get_access_token() -> str:
    data = get_credentials()
    if _remaining(data) > REFRESH_MARGIN:
        return data["access_token"]
    return _refresh(stale_token=data["access_token"], margin=REFRESH_MARGIN)


def force_refresh(stale_token: str) -> str:
    """Renueva aunque no esté por vencer (la API dijo 401). Si otro worker ya renovó, usa ese."""
    return _refresh(stale_token=stale_token, margin=None)


def _refresh(stale_token: str, margin: timedelta | None) -> str:
    revoked = False
    with transaction.atomic():
        row = ChannelCredential.objects.select_for_update().get(channel__code=CHANNEL)
        data = credentials.decrypt(row.data_encrypted)
        if data["access_token"] != stale_token:
            return data["access_token"]  # otro worker renovó mientras esperábamos el lock
        if margin is not None and _remaining(data) > margin:
            return data["access_token"]
        try:
            response = _token_request({"grant_type": "refresh_token", "refresh_token": data["refresh_token"]})
        except httpx.TransportError as exc:
            raise TokenRefreshError(str(exc)) from exc
        if response.status_code == 200:
            new = _to_credential(response.json())
            row.data_encrypted = credentials.encrypt(new)
            row.expires_at = new["expires_at"]
            row.save(update_fields=["data_encrypted", "expires_at", "updated_at"])
            return new["access_token"]
        body = response.json() if "json" in response.headers.get("content-type", "") else {}
        if response.status_code in (400, 401) and body.get("error") in (
            "invalid_grant",
            "invalid_token",
            "unauthorized_client",
        ):
            revoked = True
        else:
            raise TokenRefreshError(f"Mercado Libre respondió {response.status_code} al renovar el token.")
    if revoked:
        disconnect("Mercado Libre rechazó la renovación del token (vencido o revocado).")
        raise TokenRevoked("Hay que volver a autorizar Mercado Libre.")
    raise TokenRefreshError("Renovación sin resultado")  # pragma: no cover


def refresh_if_needed(min_remaining: timedelta = timedelta(minutes=60)) -> bool:
    """Para la tarea periódica: renueva si faltan menos de `min_remaining`. Devuelve si renovó."""
    data = get_credentials()
    if _remaining(data) > min_remaining:
        return False
    _refresh(stale_token=data["access_token"], margin=min_remaining)
    return True


def disconnect(reason: str) -> None:
    with transaction.atomic():
        ChannelCredential.objects.filter(channel__code=CHANNEL).delete()
        audit.record(
            None, "integration.disconnected", Channel.objects.get(code=CHANNEL), after={"reason": reason}
        )
    alerts.emit(
        "integration.disconnected",
        title="Mercado Libre se desconectó del sistema",
        body=(
            f"{reason} Las ventas, preguntas y mensajes de Mercado Libre dejan de entrar. "
            "Hay que reconectar desde Integraciones: la autorización la tiene que hacer el dueño de la cuenta."
        ),
        link_url="/integraciones/",
        dedupe_key=f"ml-disconnected:{timezone.now():%Y%m%d}",
    )
