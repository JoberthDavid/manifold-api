from django.contrib import admin, messages
from django.http import HttpResponseNotAllowed, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone

from apps.perf import switch, timing
from apps.perf.models import PerfSample, PerfSwitch
from apps.perf.summary import CATEGORIES, PARTS, summarize

DURATIONS = (("1", "1 hora"), ("4", "4 horas"), ("24", "24 horas"), ("", "até desligar"))


def switch_context():
    """Estado da chave para os templates."""
    current = PerfSwitch.load()
    on = timing.ENABLED or switch._read()
    return {
        "perf_on": on,
        "perf_forced": timing.ENABLED,
        "perf_switch": current,
        "perf_durations": DURATIONS,
        "perf_expired": current.enabled and not on,
    }


def _ms(value):
    return "—" if value is None else f"{value:.0f}"


@admin.register(PerfSample)
class PerfSampleAdmin(admin.ModelAdmin):
    change_list_template = "admin/perf/perfsample/change_list.html"
    list_display = (
        "created_at", "source", "operation", "status", "seen", "total", "manifold", "engines", "net", "queries",
    )
    list_filter = ("source", "status", "created_at")
    search_fields = ("operation", "path", "user_email")
    date_hierarchy = "created_at"
    actions = ("delete_selected",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="navegador (ms)")
    def seen(self, obj):
        return _ms(obj.client_ms)

    @admin.display(description="manifold (ms)", ordering="total_ms")
    def total(self, obj):
        return _ms(obj.total_ms)

    @admin.display(description="manifold: Python / banco")
    def manifold(self, obj):
        return f"{obj.app_ms:.0f} / {obj.db_ms:.0f}"

    @admin.display(description="motores: Python / banco")
    def engines(self, obj):
        return f"{obj.engines_app_ms:.0f} / {obj.engines_db_ms:.0f}"

    @admin.display(description="rede: navegador / interna")
    def net(self, obj):
        return f"{_ms(obj.browser_net_ms)} / {obj.deep_net_ms:.0f}"

    @admin.display(description="consultas")
    def queries(self, obj):
        return obj.deep_queries

    def get_urls(self):
        return [
            path("resumo/", self.admin_site.admin_view(self.summary_view), name="perf_perfsample_summary"),
            path("chave/", self.admin_site.admin_view(self.switch_view), name="perf_perfsample_switch"),
            *super().get_urls(),
        ]

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {**(extra_context or {}), **switch_context()})

    def switch_view(self, request):
        """Botões Ligar/Desligar (POST), com volta para a tela de onde veio."""
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not request.user.has_perm("perf.change_perfswitch") and not request.user.is_superuser:
            messages.error(request, "Sem permissão para ligar ou desligar a medição.")
        else:
            on = request.POST.get("acao") == "ligar"
            try:
                hours = float(request.POST.get("horas") or 0) or None
            except ValueError:
                hours = None
            current = switch.turn(on, hours, request.user.email)
            if not on:
                messages.success(request, "Medição desligada.")
            elif current.until:
                until = timezone.localtime(current.until).strftime("%d/%m %H:%M")
                messages.success(request, f"Medição ligada até {until}. Os motores passam a medir junto.")
            else:
                messages.success(request, "Medição ligada até desligar. Os motores passam a medir junto.")
        target = request.POST.get("voltar") or reverse("admin:perf_perfsample_changelist")
        if not target.startswith("/"):
            target = reverse("admin:perf_perfsample_changelist")
        return HttpResponseRedirect(target)

    def summary_view(self, request):
        try:
            days = float(request.GET.get("dias", "1").replace(",", "."))
        except ValueError:
            days = 1.0
        source = request.GET.get("origem") or None
        operation = request.GET.get("operacao") or None
        rows = summarize(days=days, source=source, operation=operation)
        context = {
            **self.admin_site.each_context(request),
            "title": "Resumo de desempenho",
            "opts": self.model._meta,
            "rows": rows,
            "parts": [label for _, label, _ in PARTS],
            "categories": CATEGORIES,
            "days": request.GET.get("dias", "1"),
            "source": source or "",
            "operation": operation or "",
            "sources": PerfSample.Source.choices,
            **switch_context(),
        }
        return TemplateResponse(request, "admin/perf/summary.html", context)
