from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    JwtSigningKey,
    Service,
    ServiceCredential,
    TechnicalEndpoint,
    ServiceTechnicalEndpoint,
)
from .services.jwt_keys import JwtSigningKeyService
from .services.service_credentials import (
    ServiceCredentialError,
    ServiceCredentialService,
)


class ServiceCredentialAdminForm(forms.ModelForm):
    generate_token = forms.BooleanField(
        label="Gerar token de acesso",
        required=False,
        initial=True,
        help_text=(
            "Gera um token de acesso automaticamente. "
            "O token será exibido uma única vez após a criação "
            "e não poderá ser recuperado posteriormente."
        ),
    )

    class Meta:
        model = ServiceCredential
        fields = (
            "service",
            "name",
            "enabled",
            "expires_at",
            "generate_token",
        )


class TokenInspectForm(forms.Form):
    token = forms.CharField(
        label="Token",
        widget=forms.PasswordInput(render_value=False, attrs={"size": 70, "autocomplete": "off"}),
        help_text="Cole o token (com ou sem 'Bearer'). Ele não é guardado nem registrado.",
    )


@admin.register(JwtSigningKey)
class JwtSigningKeyAdmin(admin.ModelAdmin):
    """
    Chaves que assinam os JWT enviados às APIs de destino. A chave
    privada (cifrada no banco) nunca aparece nem pode ser editada aqui:
    gere uma nova pelo botão e aposente a antiga pela ação.
    """

    list_display = (
        "kid",
        "algorithm",
        "situacao",
        "retired_at",
        "created_at",
    )

    list_filter = (
        "algorithm",
        "enabled",
    )

    search_fields = (
        "kid",
    )

    readonly_fields = (
        "id",
        "kid",
        "algorithm",
        "public_key",
        "retired_at",
        "created_at",
        "no_jwks",
    )

    ordering = (
        "-created_at",
    )

    actions = ("retire_keys",)

    change_list_template = "admin/security/jwtsigningkey/change_list.html"

    fieldsets = (
        (
            "Identificação",
            {
                "fields": (
                    "id",
                    "kid",
                    "algorithm",
                )
            },
        ),
        (
            "Chave pública",
            {
                "fields": (
                    "public_key",
                    "no_jwks",
                ),
                "description": (
                    "A chave privada fica cifrada no banco e não é exibida."
                ),
            },
        ),
        (
            "Estado",
            {
                "fields": (
                    "enabled",
                    "retired_at",
                ),
            },
        ),
        (
            "Auditoria",
            {
                "fields": (
                    "created_at",
                ),
            },
        ),
    )

    def has_add_permission(self, request):
        return False

    def get_urls(self):
        custom = [
            path(
                "gerar/",
                self.admin_site.admin_view(self.generate_view),
                name="security_jwtsigningkey_generate",
            ),
        ]
        return custom + super().get_urls()

    def generate_view(self, request):
        if request.method != "POST":
            return redirect(reverse("admin:security_jwtsigningkey_changelist"))
        key = JwtSigningKeyService.generate()
        self.message_user(
            request,
            (
                f"Chave {key.kid} criada e já publicada no JWKS. "
                "As APIs de destino guardam o JWKS em cache por alguns "
                "minutos; aposente a chave antiga depois disso."
            ),
            messages.SUCCESS,
        )
        return redirect(reverse("admin:security_jwtsigningkey_changelist"))

    @admin.display(description="Situação")
    def situacao(self, obj):
        if obj.retired_at:
            return "Aposentada"
        return "Ativa (no JWKS)" if obj.enabled else "Desativada"

    @admin.display(description="Publicada no JWKS")
    def no_jwks(self, obj):
        published = obj.enabled and obj.retired_at is None
        url = reverse("jwks")
        return format_html(
            '{} — <a href="{}" target="_blank">ver JWKS público</a>',
            "sim" if published else "não",
            url,
        )

    @admin.action(description="Aposentar as chaves selecionadas")
    def retire_keys(self, request, queryset):
        active = JwtSigningKey.objects.filter(
            enabled=True,
            retired_at__isnull=True,
        )
        remaining = active.exclude(pk__in=queryset.values("pk")).count()
        if remaining == 0:
            self.message_user(
                request,
                (
                    "Nenhuma chave foi aposentada: sem uma chave ativa o "
                    "Manifold não consegue assinar tokens. Gere uma nova "
                    "chave antes."
                ),
                messages.ERROR,
            )
            return
        count = queryset.filter(retired_at__isnull=True).update(
            enabled=False,
            retired_at=timezone.now(),
        )
        self.message_user(request, f"{count} chave(s) aposentada(s).")


class ServiceCredentialInline(admin.TabularInline):
    """As credenciais do serviço (somente leitura; criar e trocar token pela tela de credenciais)."""

    model = ServiceCredential
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ("name", "token_prefix", "enabled", "expires_at", "last_used_at")
    readonly_fields = fields
    verbose_name_plural = "Credenciais (tokens) deste serviço"

    def has_add_permission(self, request, obj=None):
        return False


class ServiceTechnicalEndpointInline(admin.TabularInline):
    """Os endpoints que o serviço pode chamar."""

    model = ServiceTechnicalEndpoint
    extra = 0
    fields = ("endpoint", "enabled")
    autocomplete_fields = ("endpoint",)
    verbose_name_plural = "Endpoints que este serviço pode chamar"


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "enabled",
        "created_at",
        "updated_at",
    )

    list_filter = (
        "enabled",
    )

    search_fields = (
        "name",
        "slug",
    )

    readonly_fields = (
        "id",
        "slug",
        "created_at",
        "updated_at",
    )

    ordering = (
        "name",
    )

    inlines = (
        ServiceCredentialInline,
        ServiceTechnicalEndpointInline,
    )


@admin.register(ServiceCredential)
class ServiceCredentialAdmin(admin.ModelAdmin):
    form = ServiceCredentialAdminForm

    list_display = (
        "name",
        "service",
        "inicio_token",
        "enabled",
        "expires_at",
        "last_used_at",
        "created_at",
    )

    actions = ("rotate_token",)

    change_list_template = "admin/security/servicecredential/change_list.html"

    list_filter = (
        "enabled",
        "service",
    )

    search_fields = (
        "name",
        "service__name",
        "service__slug",
    )

    readonly_fields = (
        "id",
        "token_hash",
        "token_prefix",
        "last_used_at",
        "created_at",
    )

    autocomplete_fields = (
        "service",
    )

    ordering = (
        "service__name",
        "name",
    )

    fieldsets = (
        (
            "Credencial",
            {
                "fields": (
                    "id",
                    "service",
                    "name",
                ),
            },
        ),
        (
            "Segurança",
            {
                "fields": (
                    "token_prefix",
                    "token_hash",
                    "generate_token",
                    "enabled",
                    "expires_at",
                ),
                "description": (
                    "O token original não é armazenado. "
                    "Somente o hash SHA-256 é persistido."
                ),
            },
        ),
        (
            "Uso",
            {
                "fields": (
                    "last_used_at",
                ),
            },
        ),
        (
            "Auditoria",
            {
                "fields": (
                    "created_at",
                ),
            },
        ),
    )

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)

        if obj is not None:
            fieldsets = tuple(
                (
                    title,
                    {
                        **options,
                        "fields": tuple(
                            field
                            for field in options["fields"]
                            if field != "generate_token"
                        ),
                    },
                )
                for title, options in fieldsets
            )

        return fieldsets

    def save_model(self, request, obj, form, change):
        """
        Cria a ServiceCredential através do serviço de domínio.

        O plaintext do token nunca é persistido.
        Quando solicitado, ele permanece apenas no objeto request
        durante esta requisição HTTP.
        """
        if change:
            super().save_model(request, obj, form, change)
            return

        generate_token = form.cleaned_data.get(
            "generate_token",
            True,
        )

        credential, token = ServiceCredentialService.create(
            name=obj.name,
            service=obj.service,
            expires_at=obj.expires_at,
        )

        if credential.enabled != obj.enabled:
            credential.enabled = obj.enabled
            credential.save(update_fields=("enabled",))

        if generate_token:
            request._generated_service_credential_token = token

        request._created_service_credential = credential

        obj.pk = credential.pk

    def response_add(self, request, obj, post_url_continue=None):
        """
        Após a criação, exibe o token diretamente na resposta.

        O token não é colocado em:
        - banco de dados;
        - sessão;
        - URL;
        - cookie;
        - campo do model.

        Ele existe somente durante esta requisição.
        """
        token = getattr(
            request,
            "_generated_service_credential_token",
            None,
        )

        credential = getattr(
            request,
            "_created_service_credential",
            None,
        )

        if token and credential:
            return self._render_token_page(
                request=request,
                credential=credential,
                token=token,
            )

        return super().response_add(
            request,
            obj,
            post_url_continue=post_url_continue,
        )

    def _render_token_page(self, request, credential, token, replaced=None):
        context = {
            **self.admin_site.each_context(request),
            "title": "Token de acesso gerado",
            "credential": credential,
            "token": token,
            "replaced": replaced,
            "opts": self.model._meta,
        }

        return TemplateResponse(
            request,
            "admin/security/servicecredential/token.html",
            context,
        )

    def get_urls(self):
        custom = [
            path(
                "verificar/",
                self.admin_site.admin_view(self.inspect_view),
                name="security_servicecredential_inspect",
            ),
        ]
        return custom + super().get_urls()

    @admin.display(description="Início do token")
    def inicio_token(self, obj):
        return f"{obj.token_prefix}…" if obj.token_prefix else "-"

    @admin.action(description="Trocar token (desativa esta e gera outra)")
    def rotate_token(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(
                request,
                "Selecione uma credencial por vez para trocar o token.",
                messages.WARNING,
            )
            return None
        credential = queryset.get()
        try:
            new_credential, token = ServiceCredentialService.rotate(credential)
        except ServiceCredentialError as error:
            self.message_user(request, str(error), messages.ERROR)
            return None
        return self._render_token_page(
            request=request,
            credential=new_credential,
            token=token,
            replaced=credential,
        )

    def inspect_view(self, request):
        """Diz de qual credencial é um token (de um .env, por exemplo), sem registrar uso."""
        form = TokenInspectForm(request.POST or None)
        credential = None
        checked = False
        if request.method == "POST" and form.is_valid():
            checked = True
            credential = ServiceCredentialService.inspect(form.cleaned_data["token"])
        expired = bool(
            credential
            and credential.expires_at
            and credential.expires_at <= timezone.now()
        )
        authorized = (
            credential.service.technical_endpoints.select_related("endpoint").filter(enabled=True)
            if credential
            else []
        )
        context = {
            **self.admin_site.each_context(request),
            "title": "Verificar token",
            "opts": self.model._meta,
            "form": TokenInspectForm(),
            "checked": checked,
            "credential": credential,
            "expired": expired,
            "authorized": authorized,
        }
        return TemplateResponse(
            request,
            "admin/security/servicecredential/inspect.html",
            context,
        )


@admin.register(TechnicalEndpoint)
class TechnicalEndpointAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "http_method",
        "path",
        "slug",
        "enabled",
        "created_at",
        "updated_at",
    )

    list_filter = (
        "http_method",
        "enabled",
    )

    search_fields = (
        "name",
        "slug",
        "path",
        "description",
    )

    readonly_fields = (
        "id",
        "slug",
        "created_at",
        "updated_at",
    )

    ordering = (
        "path",
        "http_method",
    )

    fieldsets = (
        (
            "Endpoint",
            {
                "fields": (
                    "id",
                    "name",
                    "slug",
                    "http_method",
                    "path",
                ),
            },
        ),
        (
            "Descrição",
            {
                "fields": (
                    "description",
                ),
            },
        ),
        (
            "Estado",
            {
                "fields": (
                    "enabled",
                ),
            },
        ),
        (
            "Auditoria",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                ),
            },
        ),
    )


@admin.register(ServiceTechnicalEndpoint)
class ServiceTechnicalEndpointAdmin(admin.ModelAdmin):
    list_display = (
        "service",
        "endpoint",
        "enabled",
        "created_at",
        "updated_at",
    )

    list_filter = (
        "enabled",
        "service",
        "endpoint__http_method",
    )

    search_fields = (
        "service__name",
        "service__slug",
        "endpoint__name",
        "endpoint__slug",
        "endpoint__path",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )

    autocomplete_fields = (
        "service",
        "endpoint",
    )

    ordering = (
        "service__name",
        "endpoint__path",
    )

    fieldsets = (
        (
            "Autorização",
            {
                "fields": (
                    "id",
                    "service",
                    "endpoint",
                    "enabled",
                ),
            },
        ),
        (
            "Auditoria",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                ),
            },
        ),
    )

# ---------------------------------------------------------------------
# Grupos de usuários: as operações do gateway liberadas para cada grupo.
# ---------------------------------------------------------------------

from django.contrib.admin.widgets import FilteredSelectMultiple  # noqa: E402
from django.contrib.auth.admin import GroupAdmin as DjangoGroupAdmin  # noqa: E402
from django.contrib.auth.models import Group  # noqa: E402

from .models import GroupTechnicalEndpoint  # noqa: E402
from .services.user_access import operation_key  # noqa: E402


class OperationChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, endpoint):
        return f"{operation_key(endpoint)} ({endpoint.http_method})"


class GroupOperationsForm(forms.ModelForm):
    operations = OperationChoiceField(
        label="Operações do gateway",
        queryset=TechnicalEndpoint.objects.filter(path__startswith="/api/integrations/").order_by("path"),
        required=False,
        widget=FilteredSelectMultiple("operações", is_stacked=False),
        help_text=(
            "O que os usuários do grupo podem chamar pelo manifold. Superusuário pode tudo. "
            "A sincronização das integrações acrescenta aqui as operações novas dos grupos "
            "Orçamentista, Revisor e Cotador."
        ),
    )

    class Meta:
        model = Group
        fields = ("name", "operations")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["operations"].initial = TechnicalEndpoint.objects.filter(
                authorized_groups__group=self.instance
            )


admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(DjangoGroupAdmin):
    form = GroupOperationsForm
    fields = ("name", "operations")
    list_display = ("name", "operation_count", "user_count")

    @admin.display(description="Operações")
    def operation_count(self, group):
        return group.technical_endpoints.count()

    @admin.display(description="Usuários")
    def user_count(self, group):
        return group.user_set.count()

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        group = form.instance
        chosen = set(form.cleaned_data.get("operations") or [])
        current = {link.endpoint: link for link in GroupTechnicalEndpoint.objects.filter(group=group)}
        for endpoint, link in current.items():
            if endpoint not in chosen:
                link.delete()
        for endpoint in chosen - set(current):
            GroupTechnicalEndpoint.objects.create(group=group, endpoint=endpoint)
