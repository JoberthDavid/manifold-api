import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0005_authenticationchallenge_consumed_at"),
    ]

    operations = [
        migrations.CreateModel(
            name="AdminApplication",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(unique=True, verbose_name="slug")),
                ("name", models.CharField(max_length=150, verbose_name="nome")),
                (
                    "login_url",
                    models.URLField(
                        help_text="Endereço que recebe o token no app, por exemplo http://127.0.0.1:8003/admin/sso/.",
                        verbose_name="URL de login integrado",
                    ),
                ),
                (
                    "audience",
                    models.CharField(
                        help_text=(
                            "Audience do JWT de login, igual à MANIFOLD_ADMIN_AUDIENCE do app "
                            "(por padrão <app>-admin, diferente da audience da API)."
                        ),
                        max_length=150,
                        verbose_name="audience",
                    ),
                ),
                ("enabled", models.BooleanField(default=True, verbose_name="ativo")),
            ],
            options={
                "verbose_name": "aplicação com admin",
                "verbose_name_plural": "aplicações com admin",
                "ordering": ("name",),
            },
        ),
        migrations.CreateModel(
            name="AdminApplicationAccess",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "is_admin",
                    models.BooleanField(
                        default=False,
                        help_text=(
                            "Entra como superusuário no admin do app; sem isso, entra com acesso "
                            "administrativo e as permissões de lá."
                        ),
                        verbose_name="administrador no app",
                    ),
                ),
                ("enabled", models.BooleanField(default=True, verbose_name="ativo")),
                (
                    "application",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="accesses",
                        to="accounts.adminapplication",
                        verbose_name="aplicação",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="application_accesses",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="usuário",
                    ),
                ),
            ],
            options={
                "verbose_name": "acesso a aplicação",
                "verbose_name_plural": "acessos a aplicações",
                "ordering": ("application__name",),
                "constraints": [
                    models.UniqueConstraint(fields=("user", "application"), name="unique_user_application_access")
                ],
            },
        ),
    ]
