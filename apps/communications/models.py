from django.db import models


class EmailLog(models.Model):
    """Registro de cada e-mail que o manifold tentou enviar.

    Guarda só destinatário, assunto e resultado: o corpo leva códigos de
    verificação e links de senha, que não podem ficar no banco.
    """

    class Status(models.TextChoices):
        SENT = "SENT", "Enviado"
        FAILED = "FAILED", "Falhou"

    recipient = models.CharField("destinatário", max_length=254, db_index=True)
    subject = models.CharField("assunto", max_length=255)
    status = models.CharField("situação", max_length=10, choices=Status.choices)
    error = models.TextField("erro", blank=True)
    provider = models.CharField("provedor", max_length=40, blank=True)
    created_at = models.DateTimeField("enviado em", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "e-mail enviado"
        verbose_name_plural = "e-mails enviados"

    def __str__(self) -> str:
        return f"{self.recipient} · {self.subject}"
