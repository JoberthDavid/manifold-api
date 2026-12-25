"""Cobrança por assinatura no Asaas (docs/integracao-asaas.md).

Cada domínio de cobrança tem uma conta: o pessoal de um usuário
(owner_user) ou o de uma equipe (owner_team). O manifold guarda só os ids
do Asaas e a situação; nenhum dado do pagador.
"""

import uuid

from django.db import models

from apps.accounts.models import Team, User


class BillingSwitch(models.Model):
    """Chave da cobrança, ligada e desligada pelo admin (uma linha só)."""

    integration_enabled = models.BooleanField("integração ligada", default=False)
    enforcement_enabled = models.BooleanField("bloqueio ligado", default=False)
    signup_enabled = models.BooleanField("cadastro público ligado", default=False)
    first_enforced_at = models.DateTimeField("bloqueio ligado pela primeira vez em", null=True, blank=True)
    changed_by = models.CharField("alterada por", max_length=254, blank=True)
    changed_at = models.DateTimeField("alterada em", auto_now=True)

    class Meta:
        db_table = "billing_switch"
        verbose_name = "chave da cobrança"
        verbose_name_plural = "chave da cobrança"

    def __str__(self) -> str:
        integration = "ligada" if self.integration_enabled else "desligada"
        enforcement = "ligado" if self.enforcement_enabled else "desligado"
        return f"integração {integration}, bloqueio {enforcement}"

    @classmethod
    def load(cls) -> "BillingSwitch":
        switch, _ = cls.objects.get_or_create(pk=1)
        return switch


class BillingAccount(models.Model):
    class Status(models.TextChoices):
        TRIAL = "trial", "teste grátis"
        NONE = "none", "sem assinatura"
        ACTIVE = "active", "em dia"
        PAST_DUE = "past_due", "pagamento pendente"
        CANCELED = "canceled", "cancelada"
        BLOCKED = "blocked", "bloqueada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="billing_account",
        verbose_name="usuário",
    )
    owner_team = models.OneToOneField(
        Team,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="billing_account",
        verbose_name="equipe",
    )
    plan = models.CharField("plano", max_length=40, default="mensal")
    status = models.CharField("situação", max_length=20, choices=Status.choices, default=Status.TRIAL)
    trial_ends_at = models.DateTimeField("fim do teste", null=True, blank=True)
    trial_pending = models.BooleanField("teste começa na ativação", default=False)
    paid_until = models.DateTimeField("pago até", null=True, blank=True)
    grace_until = models.DateTimeField("fim da carência", null=True, blank=True)
    asaas_customer_id = models.CharField("cliente no Asaas", max_length=60, blank=True)
    asaas_subscription_id = models.CharField("assinatura no Asaas", max_length=60, blank=True, db_index=True)
    created_at = models.DateTimeField("criada em", auto_now_add=True)
    updated_at = models.DateTimeField("alterada em", auto_now=True)

    class Meta:
        db_table = "billing_account"
        verbose_name = "conta de cobrança"
        verbose_name_plural = "contas de cobrança"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(owner_user__isnull=False, owner_team__isnull=True)
                    | models.Q(owner_user__isnull=True, owner_team__isnull=False)
                ),
                name="billing_account_um_dono",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.domain_label} ({self.get_status_display()})"

    @property
    def domain_label(self) -> str:
        if self.owner_team_id:
            return f"equipe {self.owner_team}"
        return f"pessoal de {self.owner_user}"


class BillingEvent(models.Model):
    """Webhook recebido do Asaas. Sem o conteúdo, que traz dados do pagador."""

    asaas_event_id = models.CharField("id do evento", max_length=80, unique=True)
    event = models.CharField("evento", max_length=60, db_index=True)
    resource_id = models.CharField("cobrança ou assinatura", max_length=60, blank=True)
    account = models.ForeignKey(
        BillingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
        verbose_name="conta",
    )
    received_at = models.DateTimeField("recebido em", auto_now_add=True)
    processed_at = models.DateTimeField("processado em", null=True, blank=True)
    error = models.CharField("erro", max_length=500, blank=True)

    class Meta:
        db_table = "billing_event"
        verbose_name = "evento do Asaas"
        verbose_name_plural = "eventos do Asaas"
        ordering = ("-received_at",)

    def __str__(self) -> str:
        return f"{self.event} {self.asaas_event_id}"
