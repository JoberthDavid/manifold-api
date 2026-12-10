"""
Login integrado: do admin do Manifold para o admin de outro app.

O usuário clica em "Abrir <app>" (página inicial do admin). O Manifold
confere o acesso dele ao app (AdminApplicationAccess; superusuário do
Manifold sempre pode, como administrador), emite um JWT de uso único,
válido por TOKEN_TTL_SECONDS, com a audience de login do app, e envia o
navegador ao app por um formulário POST (o token não fica na URL nem no
histórico). O app confere o JWT pelo JWKS do Manifold, cria ou atualiza
o usuário pelo e-mail e abre a sessão.

Claims além das padrão: email, given_name, family_name e app_admin
(entra como superusuário no app). Scope: admin:login.
"""

from __future__ import annotations

from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse

from apps.accounts.models import AdminApplication, AdminApplicationAccess
from apps.security.services.jwt_tokens import JwtTokenService

TOKEN_TTL_SECONDS = 60
SCOPE = "admin:login"


def applications_for(user) -> list[AdminApplication]:
    """Os apps que o usuário pode abrir pelo Manifold."""
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return []
    applications = AdminApplication.objects.filter(enabled=True)
    if not user.is_superuser:
        applications = applications.filter(accesses__user=user, accesses__enabled=True)
    return list(applications.distinct())


def access_level(user, application: AdminApplication) -> bool | None:
    """None: sem acesso; True: entra como administrador; False: entra sem ser superusuário."""
    access = AdminApplicationAccess.objects.filter(user=user, application=application, enabled=True).first()
    if access is not None:
        return access.is_admin
    return True if user.is_superuser else None


def login_token(user, application: AdminApplication, is_admin: bool) -> str:
    return JwtTokenService.issue(
        subject=f"user:{user.pk}",
        audience=application.audience,
        scopes=[SCOPE],
        ttl_seconds=TOKEN_TTL_SECONDS,
        extra_claims={
            "email": user.email,
            "given_name": user.first_name,
            "family_name": user.last_name,
            "app_admin": bool(is_admin),
        },
    )


def open_application(request, slug):
    application = get_object_or_404(AdminApplication, slug=slug, enabled=True)
    is_admin = access_level(request.user, application)
    if is_admin is None:
        return HttpResponseForbidden(
            f"Seu usuário não tem acesso ao admin de {application.name}. "
            "Peça a um administrador do Manifold (Usuários › acessos a aplicações)."
        )
    return TemplateResponse(
        request,
        "admin/accounts/open_application.html",
        {
            "application": application,
            "token": login_token(request.user, application, is_admin),
        },
    )
