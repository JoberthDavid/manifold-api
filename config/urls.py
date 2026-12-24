"""
URL configuration for config project.
"""

from django.contrib import admin
from django.urls import include, path

from config.health import health


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("api/auth/", include("apps.accounts.api.urls")),
    path(
        "",
        include("apps.security.urls"),
    ),
    path(
        "api/integrations/",
        include("apps.integrations.api.urls"),
    ),
    # Medição de desempenho (apps/perf): o eng-app manda o tempo visto.
    path("api/perf/", include("apps.perf.urls")),
]