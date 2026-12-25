import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("accounts", "0007_tabela_do_cache"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BillingSwitch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("integration_enabled", models.BooleanField(default=False, verbose_name="integração ligada")),
                ("enforcement_enabled", models.BooleanField(default=False, verbose_name="bloqueio ligado")),
                (
                    "first_enforced_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="bloqueio ligado pela primeira vez em"),
                ),
                ("changed_by", models.CharField(blank=True, max_length=254, verbose_name="alterada por")),
                ("changed_at", models.DateTimeField(auto_now=True, verbose_name="alterada em")),
            ],
            options={
                "verbose_name": "chave da cobrança",
                "verbose_name_plural": "chave da cobrança",
                "db_table": "billing_switch",
            },
        ),
        migrations.CreateModel(
            name="BillingAccount",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("plan", models.CharField(default="mensal", max_length=40, verbose_name="plano")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("trial", "teste grátis"),
                            ("none", "sem assinatura"),
                            ("active", "em dia"),
                            ("past_due", "pagamento pendente"),
                            ("canceled", "cancelada"),
                            ("blocked", "bloqueada"),
                        ],
                        default="trial",
                        max_length=20,
                        verbose_name="situação",
                    ),
                ),
                ("trial_ends_at", models.DateTimeField(blank=True, null=True, verbose_name="fim do teste")),
                ("paid_until", models.DateTimeField(blank=True, null=True, verbose_name="pago até")),
                ("grace_until", models.DateTimeField(blank=True, null=True, verbose_name="fim da carência")),
                ("asaas_customer_id", models.CharField(blank=True, max_length=60, verbose_name="cliente no Asaas")),
                (
                    "asaas_subscription_id",
                    models.CharField(blank=True, db_index=True, max_length=60, verbose_name="assinatura no Asaas"),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="criada em")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="alterada em")),
                (
                    "owner_team",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="billing_account",
                        to="accounts.team",
                        verbose_name="equipe",
                    ),
                ),
                (
                    "owner_user",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="billing_account",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="usuário",
                    ),
                ),
            ],
            options={
                "verbose_name": "conta de cobrança",
                "verbose_name_plural": "contas de cobrança",
                "db_table": "billing_account",
                "ordering": ("-created_at",),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("owner_team__isnull", True), ("owner_user__isnull", False)),
                            models.Q(("owner_team__isnull", False), ("owner_user__isnull", True)),
                            _connector="OR",
                        ),
                        name="billing_account_um_dono",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="BillingEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("asaas_event_id", models.CharField(max_length=80, unique=True, verbose_name="id do evento")),
                ("event", models.CharField(db_index=True, max_length=60, verbose_name="evento")),
                ("resource_id", models.CharField(blank=True, max_length=60, verbose_name="cobrança ou assinatura")),
                ("received_at", models.DateTimeField(auto_now_add=True, verbose_name="recebido em")),
                ("processed_at", models.DateTimeField(blank=True, null=True, verbose_name="processado em")),
                ("error", models.CharField(blank=True, max_length=500, verbose_name="erro")),
                (
                    "account",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="events",
                        to="billing.billingaccount",
                        verbose_name="conta",
                    ),
                ),
            ],
            options={
                "verbose_name": "evento do Asaas",
                "verbose_name_plural": "eventos do Asaas",
                "db_table": "billing_event",
                "ordering": ("-received_at",),
            },
        ),
    ]
