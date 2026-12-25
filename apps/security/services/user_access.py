"""O que um usuário (pessoa) pode fazer pelo gateway.

- superusuário: todas as operações;
- demais: as operações liberadas para algum grupo dele
  (GroupTechnicalEndpoint), com o endpoint técnico ativo.

Os motores recebem no JWT, além do assunto (user:<id>), as equipes do
usuário e se ele é superusuário: o budget-engine filtra os projetos por
dono e equipe com isso.
"""

from __future__ import annotations

from apps.security.models import GroupTechnicalEndpoint, TechnicalEndpoint

PREFIX = "/api/integrations/"


def operation_key(endpoint: TechnicalEndpoint) -> str:
    """'/api/integrations/budget-engine/criar-projeto/' → 'budget-engine/criar-projeto'."""
    return endpoint.path.removeprefix(PREFIX).strip("/")


def can_use(user, endpoint: TechnicalEndpoint) -> bool:
    if not user or not user.is_active:
        return False
    if user.is_superuser:
        return True
    return GroupTechnicalEndpoint.objects.filter(
        endpoint=endpoint,
        endpoint__enabled=True,
        group__in=user.groups.all(),
    ).exists()


def allowed_operations(user) -> list[str]:
    endpoints = TechnicalEndpoint.objects.filter(enabled=True)
    if not user.is_superuser:
        endpoints = endpoints.filter(authorized_groups__group__in=user.groups.all()).distinct()
    return sorted(operation_key(endpoint) for endpoint in endpoints)


def team_ids(user) -> list[int]:
    return sorted(user.team_memberships.values_list("team_id", flat=True))


def jwt_claims(user) -> dict:
    from apps.billing.access import claims as billing_claims

    teams = team_ids(user)
    return {
        "email": user.email,
        "teams": teams,
        "superuser": bool(user.is_superuser),
        "billing": billing_claims(user, teams),
    }
