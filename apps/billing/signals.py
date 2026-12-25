"""Conta de cobrança para cada usuário e equipe criados, e início do teste
quando a conta é ativada."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.accounts.models import Team, User
from apps.billing import accounts


@receiver(post_save, sender=User, dispatch_uid="billing_conta_do_usuario")
def user_saved(sender, instance, created, raw=False, update_fields=None, **kwargs):
    if raw:
        return
    if created:
        accounts.create_for_user(instance)
        return
    # Ativação (aceite do convite, confirmação do cadastro, admin): só
    # quando o is_active pode ter mudado, para o login não custar consulta.
    if instance.is_active and (update_fields is None or "is_active" in update_fields):
        accounts.start_pending_trial(instance)


@receiver(post_save, sender=Team, dispatch_uid="billing_conta_da_equipe")
def team_created(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        accounts.create_for_team(instance)
