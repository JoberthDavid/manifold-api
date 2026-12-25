"""Criação das contas de cobrança.

- usuário novo ativo: conta pessoal em teste por BILLING_TRIAL_DAYS;
- usuário novo inativo (cadastro ou convite ainda não aceito): o teste fica
  pendente e começa na ativação da conta (``start_pending_trial``);
- convidado pelo administrador de uma equipe: conta pessoal sem teste
  (``without_trial``), porque trabalha pela assinatura da equipe;
- equipe nova: teste só se for a primeira equipe criada por aquele usuário
  (ou criada sem dono, pelo admin); as seguintes começam sem assinatura;
- usuários e equipes que já existiam: ``ensure_all`` cria as contas em
  teste sem data, e o teste conta a partir da virada (access.trial_end).
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import Team, User
from apps.billing.access import trial_days
from apps.billing.models import BillingAccount

Status = BillingAccount.Status


def _trial_from_now() -> dict:
    return {"status": Status.TRIAL, "trial_ends_at": timezone.now() + timedelta(days=trial_days())}


def create_for_user(user: User) -> BillingAccount:
    if user.is_active:
        defaults = _trial_from_now()
    else:
        defaults = {"status": Status.TRIAL, "trial_pending": True}
    account, _ = BillingAccount.objects.get_or_create(owner_user=user, defaults=defaults)
    return account


def start_pending_trial(user: User) -> bool:
    """Conta ativada: o teste pendente começa agora."""
    updated = BillingAccount.objects.filter(owner_user=user, trial_pending=True).update(
        trial_pending=False, **_trial_from_now()
    )
    return bool(updated)


def without_trial(user: User) -> None:
    """Convidado por uma equipe: a conta pessoal fica sem assinatura e sem teste."""
    BillingAccount.objects.filter(owner_user=user, status=Status.TRIAL).update(
        status=Status.NONE, trial_pending=False, trial_ends_at=None
    )


def team_gets_trial(team: Team) -> bool:
    if team.created_by_id is None:
        return True
    return not Team.objects.filter(created_by_id=team.created_by_id).exclude(pk=team.pk).exists()


def create_for_team(team: Team) -> BillingAccount:
    defaults = _trial_from_now() if team_gets_trial(team) else {"status": Status.NONE}
    account, _ = BillingAccount.objects.get_or_create(owner_team=team, defaults=defaults)
    return account


def ensure_all() -> tuple[int, int]:
    """Cria a conta de quem ainda não tem. Devolve (usuários, equipes)."""
    users = User.objects.filter(billing_account__isnull=True)
    teams = Team.objects.filter(billing_account__isnull=True)
    new_users = BillingAccount.objects.bulk_create(
        [BillingAccount(owner_user=user, status=Status.TRIAL) for user in users]
    )
    new_teams = BillingAccount.objects.bulk_create(
        [BillingAccount(owner_team=team, status=Status.TRIAL) for team in teams]
    )
    return len(new_users), len(new_teams)
