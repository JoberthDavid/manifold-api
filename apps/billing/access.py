"""Quais domínios de cobrança de um usuário estão liberados para escrita.

A situação vem das datas da conta, calculada na hora: o fim do teste ou da
carência não depende de tarefa agendada. Os motores recebem o resultado na
claim ``billing`` do JWT (docs/integracao-asaas.md, seção 6).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.billing import switch
from apps.billing.models import BillingAccount

Status = BillingAccount.Status


def trial_days() -> int:
    return int(getattr(settings, "BILLING_TRIAL_DAYS", 14))


def grace_days() -> int:
    return int(getattr(settings, "BILLING_GRACE_DAYS", 7))


def trial_end(account: BillingAccount, state: switch.State) -> datetime | None:
    """Fim efetivo do teste.

    Quem já existia antes da virada (primeira vez que o bloqueio foi
    ligado) ganha os dias de teste a partir dela. Teste pendente (conta
    ainda não ativada) não vale."""
    if account.trial_pending:
        return None
    end = account.trial_ends_at
    first = state.first_enforced_at
    if first and account.created_at and account.created_at < first:
        from_switch = first + timedelta(days=trial_days())
        end = from_switch if end is None else max(end, from_switch)
    return end


def valid_until(account: BillingAccount, state: switch.State) -> datetime | None:
    """Até quando a conta vale; None quando não vale."""
    if account.status == Status.TRIAL:
        return trial_end(account, state)
    if account.status in (Status.ACTIVE, Status.CANCELED):
        return account.paid_until
    if account.status == Status.PAST_DUE:
        return account.grace_until
    return None


def is_valid(account: BillingAccount | None, state: switch.State | None = None, now: datetime | None = None) -> bool:
    state = state or switch.current()
    if not state.enforcement:
        return True
    if account is None:
        return False
    until = valid_until(account, state)
    return until is not None and (now or timezone.now()) < until


def claims(user, team_ids: list[int]) -> dict:
    """Claim ``billing`` do JWT.

    Com o bloqueio desligado, só ``{"enforced": False}``, sem consulta."""
    state = switch.current()
    if not state.enforcement:
        return {"enforced": False}

    accounts = BillingAccount.objects.filter(Q(owner_user=user) | Q(owner_team_id__in=team_ids))
    by_domain = {}
    for account in accounts:
        key = str(account.owner_team_id) if account.owner_team_id else "personal"
        by_domain[key] = account

    now = timezone.now()
    privileged = bool(user.is_superuser or user.is_staff)
    domains = {}
    for key in ["personal", *(str(team_id) for team_id in team_ids)]:
        account = by_domain.get(key)
        until = valid_until(account, state) if account else None
        domains[key] = {
            "status": account.status if account else Status.NONE.value,
            "until": until.isoformat() if until else None,
            "valid": privileged or is_valid(account, state, now),
        }

    return {
        "enforced": True,
        "personal": domains["personal"]["valid"],
        "teams": [team_id for team_id in team_ids if domains[str(team_id)]["valid"]],
        "domains": {key: {"status": value["status"], "until": value["until"]} for key, value in domains.items()},
    }
