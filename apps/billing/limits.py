"""Limite de membros por equipe (docs/integracao-asaas.md, seção 10.1).

O plano define quantos membros a equipe pode ter, contando o
administrador e os convites pendentes (membros com a conta ainda inativa).
Só vale com o bloqueio ligado na chave da cobrança.
"""

from __future__ import annotations

from django.conf import settings

from apps.billing import switch
from apps.billing.models import BillingAccount

DEFAULT_PLAN_MEMBERS = {"mensal": 3}


class MemberLimitReached(Exception):
    def __init__(self, limit: int, current: int):
        self.limit = limit
        self.current = current
        super().__init__(
            f"O plano permite até {limit} membros por equipe, contando o administrador e os convites pendentes."
        )

    def as_response_data(self) -> dict:
        return {"detail": str(self), "code": "limite_de_membros", "limit": self.limit, "current": self.current}


def plan_members(plan: str) -> int | None:
    limits = getattr(settings, "BILLING_PLAN_MEMBERS", None) or DEFAULT_PLAN_MEMBERS
    value = limits.get(plan)
    return int(value) if value else None


def team_limit(team) -> int | None:
    """Limite de membros da equipe; None quando não há limite."""
    if not switch.enforcement_on():
        return None
    account = BillingAccount.objects.filter(owner_team=team).only("plan").first()
    plan = account.plan if account else "mensal"
    return plan_members(plan)


def check_can_add(team, adding: int = 1, *, user=None) -> int | None:
    """Levanta MemberLimitReached se não couber; devolve o limite (ou None)."""
    if user is not None and user.is_superuser:
        return None
    limit = team_limit(team)
    if limit is None:
        return None
    current = team.memberships.count()
    if current + adding > limit:
        raise MemberLimitReached(limit, current)
    return limit


def check_new_team(members: int, *, user=None) -> None:
    """Equipe nova com ``members`` membros (o criador incluído)."""
    if (user is not None and user.is_superuser) or not switch.enforcement_on():
        return
    limit = plan_members("mensal")
    if limit is not None and members > limit:
        raise MemberLimitReached(limit, members)
