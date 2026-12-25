from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("billing", "0002_contas_existentes")]

    operations = [
        migrations.AddField(
            model_name="billingswitch",
            name="signup_enabled",
            field=models.BooleanField(default=False, verbose_name="cadastro público ligado"),
        ),
        migrations.AddField(
            model_name="billingaccount",
            name="trial_pending",
            field=models.BooleanField(default=False, verbose_name="teste começa na ativação"),
        ),
    ]
