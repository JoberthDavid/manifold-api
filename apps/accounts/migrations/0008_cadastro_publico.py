from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0007_tabela_do_cache")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="terms_accepted_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="termos aceitos em"),
        ),
        migrations.AddField(
            model_name="user",
            name="terms_version",
            field=models.CharField(blank=True, max_length=20, verbose_name="versão dos termos"),
        ),
        migrations.AlterField(
            model_name="authenticationchallenge",
            name="challenge_type",
            field=models.CharField(
                choices=[
                    ("EMAIL_OTP", "Código por e-mail"),
                    ("INVITE", "Convite"),
                    ("PASSWORD_RESET", "Redefinição de senha"),
                    ("SIGNUP", "Confirmação de cadastro"),
                ],
                max_length=32,
                verbose_name="tipo",
            ),
        ),
    ]
