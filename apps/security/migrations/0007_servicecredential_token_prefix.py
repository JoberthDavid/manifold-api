from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("security", "0006_alter_jwtsigningkey_id_alter_servicecredential_id_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="servicecredential",
            name="token_prefix",
            field=models.CharField(
                blank=True,
                default="",
                help_text=(
                    "Os primeiros caracteres do token, para reconhecer qual "
                    "credencial está num .env. Não permite reconstruir o token."
                ),
                max_length=8,
                verbose_name="início do token",
            ),
        ),
    ]
