from django.contrib import admin, messages
from django.db.models import Count
from django.http import HttpResponseNotAllowed, HttpResponseRedirect
from django.urls import path, reverse
from django.utils import timezone

from apps.billing import access, limits, switch
from apps.billing.models import BillingAccount, BillingEvent, BillingSwitch


def switch_context():
    """Estado da chave para o painel do admin."""
    return {"billing_switch": BillingSwitch.load()}


class OverMemberLimitFilter(admin.SimpleListFilter):
    """Equipes com mais membros do que o plano permite (ex.: na virada)."""

    title = "limite de membros"
    parameter_name = "acima_do_limite"

    def lookups(self, request, model_admin):
        return (("sim", "acima do limite do plano"),)

    def queryset(self, request, queryset):
        if self.value() != "sim":
            return queryset
        over = []
        rows = queryset.filter(owner_team__isnull=False).annotate(members=Count("owner_team__memberships"))
        for account in rows:
            limit = limits.plan_members(account.plan)
            if limit is not None and account.members > limit:
                over.append(account.pk)
        return queryset.filter(pk__in=over)


@admin.register(BillingAccount)
class BillingAccountAdmin(admin.ModelAdmin):
    change_list_template = "admin/billing/billingaccount/change_list.html"
    list_display = ("domain", "status", "valid_now", "trial_end", "paid_until", "grace_until", "asaas_subscription_id")
    list_filter = ("status", ("owner_team", admin.EmptyFieldListFilter), OverMemberLimitFilter)
    search_fields = ("owner_user__email", "owner_team__name", "asaas_customer_id", "asaas_subscription_id")
    readonly_fields = ("owner_user", "owner_team", "asaas_customer_id", "asaas_subscription_id", "created_at", "updated_at")
    list_select_related = ("owner_user", "owner_team")

    def has_add_permission(self, request):
        return False

    @admin.display(description="domínio")
    def domain(self, obj):
        return obj.domain_label

    @admin.display(description="fim do teste")
    def trial_end(self, obj):
        if obj.status != BillingAccount.Status.TRIAL:
            return "—"
        if obj.trial_pending:
            return "na ativação da conta"
        end = access.trial_end(obj, switch.current())
        return timezone.localtime(end).strftime("%d/%m/%Y %H:%M") if end else "a partir da virada"

    @admin.display(description="válida agora", boolean=True)
    def valid_now(self, obj):
        state = switch.current()
        until = access.valid_until(obj, state)
        return until is not None and timezone.now() < until

    def get_urls(self):
        return [
            path("chave/", self.admin_site.admin_view(self.switch_view), name="billing_billingaccount_switch"),
            *super().get_urls(),
        ]

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {**(extra_context or {}), **switch_context()})

    def switch_view(self, request):
        """Botões da integração e do bloqueio (POST)."""
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        target = reverse("admin:billing_billingaccount_changelist")
        if not request.user.has_perm("billing.change_billingswitch") and not request.user.is_superuser:
            messages.error(request, "Sem permissão para alterar a chave da cobrança.")
            return HttpResponseRedirect(target)

        option = request.POST.get("opcao")
        on = request.POST.get("acao") == "ligar"
        try:
            if option == "integracao":
                switch.turn_integration(on, request.user.email)
                messages.success(request, "Integração com o Asaas " + ("ligada." if on else "desligada."))
            elif option == "cadastro":
                switch.turn_signup(on, request.user.email)
                messages.success(request, "Cadastro público " + ("aberto." if on else "fechado."))
            elif option == "bloqueio":
                switch.turn_enforcement(on, request.user.email)
                messages.success(
                    request,
                    "Bloqueio " + ("ligado" if on else "desligado") + ". Chega a todos os usuários em até 5 minutos.",
                )
            else:
                messages.error(request, "Opção desconhecida.")
        except switch.SwitchError as error:
            messages.error(request, str(error))
        return HttpResponseRedirect(target)


@admin.register(BillingEvent)
class BillingEventAdmin(admin.ModelAdmin):
    list_display = ("received_at", "event", "resource_id", "account", "processed_at", "error")
    list_filter = ("event", "received_at")
    search_fields = ("asaas_event_id", "resource_id")
    date_hierarchy = "received_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
