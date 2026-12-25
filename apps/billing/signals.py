"""Conta de cobrança para cada usuário e equipe criados."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.accounts.models import Team, User
from apps.billing import accounts


@receiver(post_save, sender=User, dispatch_uid="billing_conta_do_usuario")
def user_created(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        accounts.create_for_user(instance)


@receiver(post_save, sender=Team, dispatch_uid="billing_conta_da_equipe")
def team_created(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        accounts.create_for_team(instance)
