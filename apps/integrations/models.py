import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify

from apps.integrations.validators import ServiceURLValidator


class IntegrationType(models.TextChoices):
    REST_API = "REST_API", "API REST"


class AuthenticationType(models.TextChoices):
    NONE = "NONE", "Sem autenticação"
    API_KEY = "API_KEY", "API Key"
    BEARER_TOKEN = "BEARER_TOKEN", "Bearer Token"
    BASIC_AUTH = "BASIC_AUTH", "Basic Auth"
    OAUTH2 = "OAUTH2", "OAuth 2.0"
    MANIFOLD_JWT = "MANIFOLD_JWT", "JWT interno do Manifold"


class CredentialType(models.TextChoices):
    API_KEY = "API_KEY", "API Key"
    BEARER_TOKEN = "BEARER_TOKEN", "Bearer Token"
    BASIC_AUTH = "BASIC_AUTH", "Basic Auth"
    OAUTH2 = "OAUTH2", "OAuth 2.0"


class HttpMethod(models.TextChoices):
    GET = "GET", "GET"
    POST = "POST", "POST"
    PUT = "PUT", "PUT"
    PATCH = "PATCH", "PATCH"
    DELETE = "DELETE", "DELETE"


class Integration(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    name = models.CharField(
        max_length=200,
        verbose_name="nome",
    )
    slug = models.SlugField(
        max_length=200,
        unique=True,
        blank=True,
        verbose_name="slug",
        help_text=(
            "Parte da URL no Manifold: /api/integrations/<slug>/<operação>/. "
            "Vazio, é gerado a partir do nome. Trocar o slug muda a URL das "
            "operações: os endpoints técnicos e as autorizações acompanham, "
            "mas quem chama (o código dos serviços) precisa usar o novo."
        ),
    )
    integration_type = models.CharField(
        max_length=30,
        choices=IntegrationType.choices,
        default=IntegrationType.REST_API,
        verbose_name="tipo",
    )
    authentication_type = models.CharField(
        max_length=30,
        choices=AuthenticationType.choices,
        default=AuthenticationType.NONE,
        verbose_name="autenticação",
    )
    base_url = models.CharField(
        max_length=500,
        validators=[ServiceURLValidator()],
        verbose_name="URL base",
        help_text="Público (https://budget.exemplo.com.br) ou interno do Docker (http://budget-engine:8000).",
    )
    enabled = models.BooleanField(
        default=True,
        verbose_name="ativa",
    )
    timeout = models.PositiveIntegerField(
        default=10,
        verbose_name="timeout",
        help_text="Tempo máximo da requisição em segundos.",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="criada em",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="atualizada em",
    )

    class Meta:
        ordering = ("name",)
        verbose_name = "integração"
        verbose_name_plural = "integrações"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._generate_unique_slug()

        super().save(*args, **kwargs)

    def _generate_unique_slug(self):
        base_slug = slugify(self.name)

        if not base_slug:
            base_slug = "integration"

        slug = base_slug
        counter = 2

        while (
            Integration.objects
            .filter(slug=slug)
            .exclude(pk=self.pk)
            .exists()
        ):
            slug = f"{base_slug}-{counter}"
            counter += 1

        return slug

    def __str__(self):
        return self.name


class IntegrationCredential(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    integration = models.ForeignKey(
        Integration,
        on_delete=models.CASCADE,
        related_name="credentials",
        verbose_name="integração",
    )
    name = models.CharField(
        max_length=200,
        verbose_name="nome",
    )
    credential_type = models.CharField(
        max_length=30,
        choices=CredentialType.choices,
        verbose_name="tipo",
    )
    encrypted_value = models.TextField(
        verbose_name="valor criptografado",
    )
    fingerprint = models.CharField(
        max_length=64,
        unique=True,
        verbose_name="fingerprint",
        help_text="Identificador SHA-256 da credencial.",
    )
    enabled = models.BooleanField(
        default=True,
        verbose_name="ativa",
    )
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="expira em",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="criada em",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="atualizada em",
    )

    class Meta:
        ordering = ("integration", "name")
        verbose_name = "credencial de integração"
        verbose_name_plural = "credenciais de integração"

    def __str__(self):
        return f"{self.integration.name} — {self.name}"


class IntegrationOperation(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    integration = models.ForeignKey(
        Integration,
        on_delete=models.CASCADE,
        related_name="operations",
        verbose_name="integração",
    )
    name = models.CharField(
        max_length=200,
        verbose_name="nome",
    )
    slug = models.SlugField(
        max_length=200,
        verbose_name="slug",
    )
    http_method = models.CharField(
        max_length=10,
        choices=HttpMethod.choices,
        verbose_name="método HTTP",
    )
    path = models.CharField(
        max_length=500,
        verbose_name="caminho",
        help_text=(
            "Caminho relativo à URL base. "
            "Pode conter variáveis entre chaves."
        ),
    )
    request_schema = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="schema da requisição",
        help_text=(
            "Configuração declarativa da requisição em JSON. "
            "Utilize as chaves 'authentication', 'path', 'query', "
            "'headers' e 'body'. Os valores devem indicar os nomes "
            "dos parâmetros fornecidos ao Gateway. Para autenticação "
            "MANIFOLD_JWT, informe 'authentication.audience' e "
            "'authentication.scopes'. Exemplo: "
            '{"authentication":{"audience":"composition-engine",'
            '"scopes":["composition:explosion"]},'
            '"path":{"composition_code":"composition_code"},'
            '"query":{"source_file_uf":"source_file_uf",'
            '"type_system":"type_system",'
            '"methodology":"methodology",'
            '"monetary_base_date":"monetary_base_date",'
            '"reference_base_date":"reference_base_date"}}'
        ),
    )
    enabled = models.BooleanField(
        default=True,
        verbose_name="ativa",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="criada em",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="atualizada em",
    )

    class Meta:
        ordering = ("integration", "name")
        constraints = (
            models.UniqueConstraint(
                fields=("integration", "slug"),
                name="uq_integration_operation_slug",
            ),
        )
        verbose_name = "operação de integração"
        verbose_name_plural = "operações de integração"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._generate_unique_slug()

        super().save(*args, **kwargs)

    def _generate_unique_slug(self):
        base_slug = slugify(self.name)

        if not base_slug:
            base_slug = "operation"

        slug = base_slug
        counter = 2

        while (
            IntegrationOperation.objects
            .filter(
                integration=self.integration,
                slug=slug,
            )
            .exclude(pk=self.pk)
            .exists()
        ):
            slug = f"{base_slug}-{counter}"
            counter += 1

        return slug

    def __str__(self):
        return f"{self.integration.name} — {self.name}"

class EnvironmentSettings(models.Model):
    """Endereços públicos dos serviços, usados ao sincronizar as integrações.

    Uma linha só (pk 1). Sem ela, o admin cria a partir do endereço em que
    o próprio admin foi aberto (manifold.<domínio> → pricebook.<domínio>...).
    """

    manifold_url = models.CharField("manifold-api", max_length=255, validators=[ServiceURLValidator()])
    pricebook_url = models.CharField("pricebook-engine", max_length=255, validators=[ServiceURLValidator()])
    composition_engine_url = models.CharField("composition-engine", max_length=255, validators=[ServiceURLValidator()])
    budget_engine_url = models.CharField("budget-engine", max_length=255, validators=[ServiceURLValidator()])
    updated_at = models.DateTimeField("Atualizado em", auto_now=True)

    class Meta:
        verbose_name = "Ambiente"
        verbose_name_plural = "Ambiente (endereços e sincronização)"

    def __str__(self):
        return "Endereços dos serviços"

    def save(self, *args, **kwargs):
        self.pk = 1
        for name in ("manifold_url", "pricebook_url", "composition_engine_url", "budget_engine_url"):
            setattr(self, name, (getattr(self, name) or "").strip().rstrip("/"))
        super().save(*args, **kwargs)

    def urls(self):
        from apps.integrations.environment_setup import EnvironmentUrls

        return EnvironmentUrls(
            manifold=self.manifold_url,
            pricebook=self.pricebook_url,
            composition_engine=self.composition_engine_url,
            budget_engine=self.budget_engine_url,
        )


class EnvironmentSyncRun(models.Model):
    """Uma execução da sincronização das integrações (sem tokens)."""

    started_at = models.DateTimeField("Início", auto_now_add=True)
    finished_at = models.DateTimeField("Fim", null=True, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="Usuário",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    success = models.BooleanField("Concluída", default=False)
    urls = models.JSONField("Endereços usados", default=dict)
    new_tokens_for = models.JSONField(
        "Tokens gerados para",
        default=list,
        help_text="Serviços que ganharam token nesta execução. O token em si não é gravado.",
    )
    log = models.TextField("Registro", blank=True, default="")
    error = models.TextField("Erro", blank=True, default="")

    class Meta:
        verbose_name = "Sincronização de integrações"
        verbose_name_plural = "Sincronizações de integrações"
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.started_at:%d/%m/%Y %H:%M} - {'concluída' if self.success else 'com erro'}"
