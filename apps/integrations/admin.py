from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path

from apps.integrations import admin_operation
from apps.integrations.admin_views import create_credential
from apps.integrations.services import environment_sync, technical_endpoints
from apps.integrations.models import (
    EnvironmentSettings,
    EnvironmentSyncRun,
    Integration,
    IntegrationCredential,
    IntegrationOperation,
)


class IntegrationCredentialInline(admin.TabularInline):
    model = IntegrationCredential
    extra = 0

    fields = (
        "name",
        "credential_type",
        "enabled",
        "expires_at",
        "created_at",
        "updated_at",
    )

    readonly_fields = fields
    can_delete = False
    show_change_link = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class IntegrationOperationInline(admin.TabularInline):
    model = IntegrationOperation
    form = admin_operation.IntegrationOperationAdminForm
    extra = 0

    fields = (
        "name",
        "slug",
        "http_method",
        "path",
        "request_schema",
        "enabled",
        "url_publica",
    )

    readonly_fields = (
        "slug",
        "url_publica",
    )

    show_change_link = True

    @admin.display(description="URL no Manifold")
    def url_publica(self, obj):
        return admin_operation.public_url(obj)


@admin.register(Integration)
class IntegrationAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "integration_type",
        "authentication_type",
        "base_url",
        "enabled",
        "timeout",
    )

    search_fields = (
        "name",
        "slug",
    )

    list_filter = (
        "integration_type",
        "authentication_type",
        "enabled",
    )

    inlines = (
        IntegrationOperationInline,
        IntegrationCredentialInline,
    )

    change_form_template = (
        "admin/integrations/integration/change_form.html"
    )

    actions = ("sync_technical_endpoints",)

    def save_model(self, request, obj, form, change):
        old_slug = None
        if change and "slug" in form.changed_data:
            old_slug = Integration.objects.filter(pk=obj.pk).values_list("slug", flat=True).first()
        super().save_model(request, obj, form, change)
        if old_slug and old_slug != obj.slug:
            count = technical_endpoints.rename_integration(obj, old_slug)
            self.message_user(
                request,
                (
                    f"Slug trocado de {old_slug!r} para {obj.slug!r}: os endpoints técnicos de "
                    f"{count} operação(ões) e as autorizações dos serviços passaram para "
                    f"/api/integrations/{obj.slug}/. Atualize os serviços que chamavam "
                    f"/api/integrations/{old_slug}/."
                ),
                messages.WARNING,
            )

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        if formset.model is IntegrationOperation:
            for operation in IntegrationOperation.objects.filter(integration=form.instance):
                technical_endpoints.sync(operation)

    @admin.action(description="Criar ou atualizar os endpoints técnicos das operações")
    def sync_technical_endpoints(self, request, queryset):
        created = updated = 0
        for operation in IntegrationOperation.objects.filter(integration__in=queryset):
            _, was_created = technical_endpoints.sync(operation)
            created += was_created
            updated += not was_created
        self.message_user(
            request,
            f"{created} endpoint(s) técnico(s) criado(s), {updated} já existia(m). "
            "Autorize os serviços em Services (inline de endpoints) ou em Service technical endpoints.",
        )

    def get_urls(self):
        urls = super().get_urls()

        custom_urls = [
            path(
                "<uuid:integration_id>/credentials/add/",
                self.admin_site.admin_view(create_credential),
                name="integrations_integration_credential_add",
            ),
        ]

        return custom_urls + urls


@admin.register(IntegrationOperation)
class IntegrationOperationAdmin(admin.ModelAdmin):
    form = admin_operation.IntegrationOperationAdminForm
    change_form_template = "admin/integrations/integrationoperation/change_form.html"

    list_display = (
        "name",
        "slug",
        "integration",
        "http_method",
        "path",
        "url_publica",
        "enabled",
    )

    list_filter = (
        "integration",
        "http_method",
        "enabled",
    )

    search_fields = (
        "name",
        "slug",
        "integration__name",
        "integration__slug",
    )

    readonly_fields = (
        "slug",
        "url_publica",
    )

    @admin.display(description="URL no Manifold")
    def url_publica(self, obj):
        return admin_operation.public_url(obj)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        _, created = technical_endpoints.sync(obj)
        if created:
            self.message_user(
                request,
                "Endpoint técnico criado para esta operação. Autorize os serviços que podem chamá-la "
                "(Services › endpoints que este serviço pode chamar).",
                messages.INFO,
            )

    def get_urls(self):
        custom = [
            path(
                "<uuid:operation_id>/testar/",
                self.admin_site.admin_view(self.test_view),
                name="integrations_integrationoperation_test",
            ),
        ]
        return custom + super().get_urls()

    def test_view(self, request, operation_id):
        operation = get_object_or_404(
            IntegrationOperation.objects.select_related("integration"),
            pk=operation_id,
        )
        result = None
        if request.method == "POST":
            form = admin_operation.OperationTestForm(request.POST)
            if form.is_valid():
                result = admin_operation.run_test(
                    operation,
                    form.cleaned_data["parameters"],
                    subject=f"user:{request.user.pk}",
                )
        else:
            import json

            form = admin_operation.OperationTestForm(
                initial={
                    "parameters": json.dumps(
                        admin_operation.example_parameters(operation), ensure_ascii=False, indent=2
                    )
                }
            )
        context = {
            **self.admin_site.each_context(request),
            "title": f"Testar operação: {operation}",
            "opts": self.model._meta,
            "operation": operation,
            "form": form,
            "result": result,
            "problems": admin_operation.schema_problems(
                operation.integration.authentication_type, operation.request_schema or {}
            ),
        }
        return TemplateResponse(request, "admin/integrations/integrationoperation/test.html", context)


@admin.register(IntegrationCredential)
class IntegrationCredentialAdmin(admin.ModelAdmin):
    list_display = (
        "integration",
        "name",
        "credential_type",
        "enabled",
        "expires_at",
    )

    list_filter = (
        "credential_type",
        "enabled",
    )

    search_fields = (
        "integration__name",
        "integration__slug",
        "name",
    )

    exclude = (
        "encrypted_value",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(EnvironmentSettings)
class EnvironmentSettingsAdmin(admin.ModelAdmin):
    """Endereços dos serviços (uma linha) e o botão Sincronizar integrações.

    A sincronização faz o mesmo que scripts/configurar_ambiente_local.py,
    só para superusuário, com confirmação. Não há comando livre: o admin só
    dispara esse processo, com os endereços gravados aqui.
    """

    fields = ("manifold_url", "pricebook_url", "composition_engine_url", "budget_engine_url", "updated_at")
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        environment = environment_sync.current_settings(request.build_absolute_uri("/"))
        return redirect("admin:integrations_environmentsettings_change", environment.pk)

    def get_urls(self):
        custom = [
            path(
                "sincronizar/",
                self.admin_site.admin_view(self.sync_view),
                name="integrations_environmentsettings_sync",
            ),
        ]
        return custom + super().get_urls()

    def sync_view(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied("Só superusuário sincroniza as integrações.")
        environment = environment_sync.current_settings(request.build_absolute_uri("/"))
        result = None
        if request.method == "POST":
            result = environment_sync.synchronize(environment, user=request.user)
            if result.run.success:
                messages.success(request, "Integrações sincronizadas.")
            else:
                messages.error(request, f"A sincronização falhou e nada foi alterado: {result.run.error}")
        context = {
            **self.admin_site.each_context(request),
            "title": "Sincronizar integrações",
            "opts": self.model._meta,
            "environment": environment,
            "result": result,
            "last_runs": EnvironmentSyncRun.objects.select_related("user")[:5],
        }
        response = TemplateResponse(request, "admin/integrations/environmentsettings/sync.html", context)
        # Pode ter tokens: nada de cache no navegador ou em proxies.
        response["Cache-Control"] = "no-store"
        return response


@admin.register(EnvironmentSyncRun)
class EnvironmentSyncRunAdmin(admin.ModelAdmin):
    list_display = ("started_at", "user", "success", "new_tokens_for")
    list_filter = ("success",)
    readonly_fields = ("started_at", "finished_at", "user", "success", "urls", "new_tokens_for", "error", "log")
    fields = readonly_fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
