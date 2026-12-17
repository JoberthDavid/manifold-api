import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("integrations", "0003_alter_integration_slug"),
    ]

    operations = [
        migrations.CreateModel(
            name="EnvironmentSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("manifold_url", models.URLField(max_length=255, verbose_name="manifold-api")),
                ("pricebook_url", models.URLField(max_length=255, verbose_name="pricebook-engine")),
                ("composition_engine_url", models.URLField(max_length=255, verbose_name="composition-engine")),
                ("budget_engine_url", models.URLField(max_length=255, verbose_name="budget-engine")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Atualizado em")),
            ],
            options={
                "verbose_name": "Ambiente",
                "verbose_name_plural": "Ambiente (endereços e sincronização)",
            },
        ),
        migrations.CreateModel(
            name="EnvironmentSyncRun",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("started_at", models.DateTimeField(auto_now_add=True, verbose_name="Início")),
                ("finished_at", models.DateTimeField(blank=True, null=True, verbose_name="Fim")),
                ("success", models.BooleanField(default=False, verbose_name="Concluída")),
                ("urls", models.JSONField(default=dict, verbose_name="Endereços usados")),
                (
                    "new_tokens_for",
                    models.JSONField(
                        default=list,
                        help_text="Serviços que ganharam token nesta execução. O token em si não é gravado.",
                        verbose_name="Tokens gerados para",
                    ),
                ),
                ("log", models.TextField(blank=True, default="", verbose_name="Registro")),
                ("error", models.TextField(blank=True, default="", verbose_name="Erro")),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Usuário",
                    ),
                ),
            ],
            options={
                "verbose_name": "Sincronização de integrações",
                "verbose_name_plural": "Sincronizações de integrações",
                "ordering": ["-started_at"],
            },
        ),
    ]
