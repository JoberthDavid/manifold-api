"""Criação das contas de cobrança.

- usuário novo: conta pessoal em teste por BILLING_TRIAL_DAYS;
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


def create_for_user(user: User) -> BillingAccount:
    account, _ = BillingAccount.objects.get_or_create(
        owner_user=user,
        defaults={"status": Status.TRIAL, "trial_ends_at": timezone.now() + timedelta(days=trial_days())},
    )
    return account


def team_gets_trial(team: Team) -> bool:
    if team.created_by_id is None:
        return True
    return not Team.objects.filter(created_by_id=team.created_by_id).exclude(pk=team.pk).exists()


def create_for_team(team: Team) -> BillingAccount:
    if team_gets_trial(team):
        defaults = {"status": Status.TRIAL, "trial_ends_at": timezone.now() + timedelta(days=trial_days())}
    else:
        defaults = {"status": Status.NONE}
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
