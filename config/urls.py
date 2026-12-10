"""
URL configuration for config project.
"""

from django.contrib import admin
from django.urls import include, path

from apps.accounts.admin_sso import open_application

urlpatterns = [
    # Login integrado: abre o admin de outro app com o usuário do Manifold.
    path(
        "admin/abrir/<slug:slug>/",
        admin.site.admin_view(open_application),
        name="admin_open_application",
    ),
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.api.urls")),
    path(
        "",
        include("apps.security.urls"),
    ),
    path(
        "api/integrations/",
        include("apps.integrations.api.urls"),
    ),
]