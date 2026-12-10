from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.conf import settings
import uuid


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("O usuário deve possuir um e-mail.")

        email = self.normalize_email(email)

        user = self.model(
            email=email,
            **extra_fields,
        )

        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.save(using=self._db)

        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superusuário deve possuir is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superusuário deve possuir is_superuser=True.")

        return self.create_user(
            email=email,
            password=password,
            **extra_fields,
        )


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(
        unique=True,
        verbose_name="e-mail",
    )

    first_name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="nome",
    )

    last_name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="sobrenome",
    )

    is_staff = models.BooleanField(
        default=False,
        verbose_name="acesso administrativo",
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="ativo",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="data de criação",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="data de atualização",
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class Session(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        verbose_name="identificador",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sessions",
        verbose_name="usuário",
    )
    token_hash = models.CharField(
        max_length=64,
        unique=True,
        verbose_name="hash do token",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="data de criação",
    )
    expires_at = models.DateTimeField(
        verbose_name="data de expiração",
    )
    last_seen_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="último acesso",
    )
    revoked_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="data de revogação",
    )
    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name="endereço IP",
    )
    user_agent = models.TextField(
        blank=True,
        verbose_name="user agent",
    )

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "sessão"
        verbose_name_plural = "sessões"
        indexes = [
            models.Index(
                fields=("user", "revoked_at"),
                name="session_user_active_idx",
            ),
            models.Index(
                fields=("expires_at",),
                name="accounts_session_expires_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("user",),
                condition=models.Q(revoked_at__isnull=True),
                name="session_one_active_per_user",
            ),
        ]

    def __str__(self):
        return f"{self.user.email} — {self.created_at:%d/%m/%Y %H:%M}"


class AuthenticationChallenge(models.Model):
    class ChallengeType(models.TextChoices):
        EMAIL_OTP = "EMAIL_OTP", "Código por e-mail"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
        verbose_name="identificador",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="authentication_challenges",
        verbose_name="usuário",
    )
    challenge_type = models.CharField(
        max_length=32,
        choices=ChallengeType.choices,
        verbose_name="tipo",
    )
    token_hash = models.CharField(
        max_length=64,
        verbose_name="hash do código",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="data de criação",
    )
    expires_at = models.DateTimeField(
        verbose_name="data de expiração",
    )
    verified_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="data de validação",
    )
    consumed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="data de consumo",
    )
    revoked_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="data de revogação",
    )
    attempts = models.PositiveSmallIntegerField(
        default=0,
        verbose_name="tentativas",
    )
    max_attempts = models.PositiveSmallIntegerField(
        default=5,
        verbose_name="máximo de tentativas",
    )

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "desafio de autenticação"
        verbose_name_plural = "desafios de autenticação"
        indexes = [
            models.Index(
                fields=("user", "revoked_at"),
                name="challenge_user_active_idx",
            ),
            models.Index(
                fields=("expires_at",),
                name="challenge_expires_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.user.email} — "
            f"{self.get_challenge_type_display()} — "
            f"{self.created_at:%d/%m/%Y %H:%M}"
        )

class AdminApplication(models.Model):
    """
    Um app com admin Django que aceita login pelo Manifold (pricebook-engine,
    budget-engine...). O Manifold emite um JWT de uso único, com audience
    própria, e o app abre a sessão do usuário.
    """

    slug = models.SlugField(
        unique=True,
        verbose_name="slug",
    )
    name = models.CharField(
        max_length=150,
        verbose_name="nome",
    )
    login_url = models.URLField(
        verbose_name="URL de login integrado",
        help_text="Endereço que recebe o token no app, por exemplo http://127.0.0.1:8003/admin/sso/.",
    )
    audience = models.CharField(
        max_length=150,
        verbose_name="audience",
        help_text=(
            "Audience do JWT de login, igual à MANIFOLD_ADMIN_AUDIENCE do app "
            "(por padrão <app>-admin, diferente da audience da API)."
        ),
    )
    enabled = models.BooleanField(
        default=True,
        verbose_name="ativo",
    )

    class Meta:
        ordering = ("name",)
        verbose_name = "aplicação com admin"
        verbose_name_plural = "aplicações com admin"

    def __str__(self):
        return self.name


class AdminApplicationAccess(models.Model):
    """Quem pode abrir o admin de cada aplicação, e se entra como administrador (superusuário) lá."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="application_accesses",
        verbose_name="usuário",
    )
    application = models.ForeignKey(
        AdminApplication,
        on_delete=models.CASCADE,
        related_name="accesses",
        verbose_name="aplicação",
    )
    is_admin = models.BooleanField(
        default=False,
        verbose_name="administrador no app",
        help_text="Entra como superusuário no admin do app; sem isso, entra com acesso administrativo e as permissões de lá.",
    )
    enabled = models.BooleanField(
        default=True,
        verbose_name="ativo",
    )

    class Meta:
        ordering = ("application__name",)
        verbose_name = "acesso a aplicação"
        verbose_name_plural = "acessos a aplicações"
        constraints = [
            models.UniqueConstraint(fields=("user", "application"), name="unique_user_application_access"),
        ]

    def __str__(self):
        return f"{self.user} → {self.application}"
