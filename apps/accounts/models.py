from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, Permission, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("El email es obligatorio")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra)

    def get_by_natural_key(self, username):
        return self.get(email__iexact=username)


class User(AbstractBaseUser, PermissionsMixin):
    """Usuario interno. Se crea a mano desde el panel (sin autoregistro)."""

    email = models.EmailField("email", unique=True)
    full_name = models.CharField("nombre completo", max_length=150)
    is_active = models.BooleanField("activo", default=True)
    is_staff = models.BooleanField("acceso a /admin", default=False)
    date_joined = models.DateTimeField("alta", default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["full_name"]
        permissions = [("manage_users", "Puede administrar usuarios, roles y permisos")]

    def __str__(self) -> str:
        return self.full_name or self.email

    @property
    def role(self):
        return self.groups.first()

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name.split(" ")[0] if self.full_name else self.email


class UserPermissionDenial(models.Model):
    """Quita a un usuario un permiso que su rol le da, sin cambiarle el rol."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="permission_denials")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "permiso quitado"
        verbose_name_plural = "permisos quitados"
        constraints = [models.UniqueConstraint(fields=["user", "permission"], name="unique_user_denial")]


class UserPreference(models.Model):
    """Preferencias de presentación de cada usuario (M10-04 y M10-05). Solo cambian cómo se ve el panel."""

    class TextSize(models.TextChoices):
        NORMAL = "normal", "Normal"
        LARGE = "large", "Más grande"
        XLARGE = "xlarge", "Mucho más grande"

    class Density(models.TextChoices):
        COMFORTABLE = "comfortable", "Cómoda (filas altas)"
        NORMAL = "normal", "Normal"
        COMPACT = "compact", "Compacta (más filas en pantalla)"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="ui_preference")
    ui_v2 = models.BooleanField("usar el diseño nuevo", default=False)
    high_contrast = models.BooleanField("alto contraste", default=False)
    text_size = models.CharField(
        "tamaño de letra", max_length=10, choices=TextSize.choices, default=TextSize.NORMAL
    )
    density = models.CharField("densidad", max_length=12, choices=Density.choices, default=Density.NORMAL)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "preferencia de pantalla"
        verbose_name_plural = "preferencias de pantalla"

    def __str__(self) -> str:
        return f"Preferencias de {self.user}"


DEFAULT_PREFERENCE = UserPreference(ui_v2=False, high_contrast=False, text_size="normal", density="normal")


SESSION_KEY = "ui_pref"
PREF_FIELDS = ("ui_v2", "high_contrast", "text_size", "density")


def preference_for(user, session=None) -> UserPreference:
    """Preferencias del usuario sin crear la fila (las que no guardó valen por defecto).

    Se guardan en la sesión para no sumar una consulta por página (los presupuestos de rendimiento
    de tests/test_rendimiento.py cuentan consultas). Al iniciar sesión se leen de la base, así que
    se recuerdan al volver a entrar; al cambiarlas se actualiza la sesión (`remember_preference`).
    """
    if not getattr(user, "is_authenticated", False):
        return DEFAULT_PREFERENCE
    cached = getattr(user, "_ui_preference_cache", None)
    if cached is not None:
        return cached
    data = session.get(SESSION_KEY) if session is not None else None
    if isinstance(data, dict) and data.get("user") == user.pk:
        cached = UserPreference(user_id=user.pk, **{k: data[k] for k in PREF_FIELDS if k in data})
    else:
        cached = UserPreference.objects.filter(user=user).first() or DEFAULT_PREFERENCE
        if session is not None:
            remember_preference(session, user, cached)
    user._ui_preference_cache = cached
    return cached


def remember_preference(session, user, pref: UserPreference) -> None:
    session[SESSION_KEY] = {"user": user.pk, **{k: getattr(pref, k) for k in PREF_FIELDS}}
    user._ui_preference_cache = pref
