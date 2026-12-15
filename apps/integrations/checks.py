"""Chequeos de `manage.py check` para las integraciones."""

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.checks import Warning, register  # noqa: A004


@register()
def check_field_encryption_key(app_configs, **kwargs):
    """FIELD_ENCRYPTION_KEY cifra los tokens de los canales: tiene que ser una clave Fernet válida
    (44 caracteres base64 url-safe). Nunca se muestra su valor."""
    keys = [k.strip() for k in (getattr(settings, "FIELD_ENCRYPTION_KEYS", None) or []) if k and k.strip()]
    if not keys:
        return [
            Warning(
                "Falta FIELD_ENCRYPTION_KEY: no se pueden guardar ni leer las credenciales de los canales.",
                hint="Generá una con: python -c \"from cryptography.fernet import Fernet; "
                'print(Fernet.generate_key().decode())" y cargala en el entorno.',
                id="integrations.W001",
            )
        ]
    warnings = []
    for position, key in enumerate(keys, start=1):
        try:
            Fernet(key.encode())
        except (ValueError, TypeError):
            warnings.append(
                Warning(
                    f"FIELD_ENCRYPTION_KEY (clave n.º {position}) no es una clave Fernet válida: "
                    "las credenciales de los canales no se van a poder descifrar.",
                    hint="Tiene que ser una clave de 32 bytes en base64 url-safe (44 caracteres). "
                    "Generá una nueva y reconectá los canales.",
                    id="integrations.W002",
                )
            )
    return warnings
