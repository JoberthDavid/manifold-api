"""Conta de cobrança para os usuários e equipes que já existem.

Em teste sem data: o teste passa a contar da virada (primeira vez que o
bloqueio for ligado no admin). Ver apps/billing/access.trial_end.
"""

from django.db import migrations


def create_accounts(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Team = apps.get_model("accounts", "Team")
    BillingAccount = apps.get_model("billing", "BillingAccount")
    BillingAccount.objects.bulk_create(
        [BillingAccount(owner_user_id=pk, status="trial") for pk in User.objects.values_list("pk", flat=True)]
    )
    BillingAccount.objects.bulk_create(
        [BillingAccount(owner_team_id=pk, status="trial") for pk in Team.objects.values_list("pk", flat=True)]
    )


class Migration(migrations.Migration):
    dependencies = [("billing", "0001_initial")]

    operations = [migrations.RunPython(create_accounts, migrations.RunPython.noop)]
