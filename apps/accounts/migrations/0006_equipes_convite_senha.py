import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0005_authenticationchallenge_consumed_at"),
    ]

    operations = [
        migrations.AlterField(
            model_name="authenticationchallenge",
            name="challenge_type",
            field=models.CharField(
                choices=[
                    ("EMAIL_OTP", "Código por e-mail"),
                    ("INVITE", "Convite"),
                    ("PASSWORD_RESET", "Redefinição de senha"),
                ],
                max_length=32,
                verbose_name="tipo",
            ),
        ),
        migrations.CreateModel(
            name="Team",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, verbose_name="nome")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="data de criação")),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="criada por",
                    ),
                ),
            ],
            options={"verbose_name": "equipe", "verbose_name_plural": "equipes", "ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="TeamMembership",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("is_admin", models.BooleanField(default=False, verbose_name="administra a equipe")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="data de inclusão")),
                (
                    "team",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="memberships",
                        to="accounts.team",
                        verbose_name="equipe",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="team_memberships",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="usuário",
                    ),
                ),
            ],
            options={
                "verbose_name": "membro da equipe",
                "verbose_name_plural": "membros da equipe",
                "constraints": [models.UniqueConstraint(fields=("team", "user"), name="unique_team_member")],
            },
        ),
    ]
