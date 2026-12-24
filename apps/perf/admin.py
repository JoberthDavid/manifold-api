from django.conf import settings
from django.contrib import admin
from django.template.response import TemplateResponse
from django.urls import path

from apps.perf.models import PerfSample
from apps.perf.summary import CATEGORIES, PARTS, summarize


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
            *super().get_urls(),
        ]

    def changelist_view(self, request, extra_context=None):
        extra_context = {**(extra_context or {}), "perf_enabled": getattr(settings, "PERF_ENABLED", False)}
        return super().changelist_view(request, extra_context)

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
            "perf_enabled": getattr(settings, "PERF_ENABLED", False),
        }
        return TemplateResponse(request, "admin/perf/summary.html", context)
