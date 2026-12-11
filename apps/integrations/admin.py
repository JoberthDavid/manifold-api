from django.contrib import admin, messages
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path

from apps.integrations import admin_operation
from apps.integrations.admin_views import create_credential
from apps.integrations.services import technical_endpoints
from apps.integrations.models import (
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