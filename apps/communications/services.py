import logging

from django.conf import settings
from django.core.mail import EmailMessage as DjangoEmailMessage

from .email import (
    EmailDeliveryResult,
    EmailDeliveryStatus,
    EmailMessage,
    EmailProvider,
)


SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"


def smtp_configuration_problem() -> str | None:
    """Explica o que falta no SMTP; None quando está configurado.

    Sem EMAIL_HOST o smtplib não conecta e responde só "please run
    connect() first", que não diz nada a quem lê.
    """
    if settings.EMAIL_BACKEND != SMTP_BACKEND:
        return None
    if not settings.EMAIL_HOST:
        return (
            "SMTP não configurado: defina EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER e "
            "EMAIL_HOST_PASSWORD no .env da VPS e rode docker compose up -d."
        )
    if settings.EMAIL_USE_TLS and settings.EMAIL_USE_SSL:
        return "EMAIL_USE_TLS e EMAIL_USE_SSL não podem estar ligados juntos (587: TLS; 465: SSL)."
    return None


class DjangoEmailProvider:
    """
    Implementação de EmailProvider utilizando o backend
    de e-mail configurado pelo Django.
    """

    name = "django"

    def send(self, message: EmailMessage) -> EmailDeliveryResult:
        sender = message.sender or settings.DEFAULT_FROM_EMAIL

        problem = smtp_configuration_problem()
        if problem:
            return EmailDeliveryResult(
                status=EmailDeliveryStatus.FAILED,
                message=message,
                error=problem,
            )

        email = DjangoEmailMessage(
            subject=message.subject,
            body=message.body,
            from_email=sender,
            to=[message.recipient],
            reply_to=[message.reply_to] if message.reply_to else None,
        )

        try:
            email.send(fail_silently=False)
        except Exception as exc:
            return EmailDeliveryResult(
                status=EmailDeliveryStatus.FAILED,
                message=message,
                error=str(exc),
            )

        return EmailDeliveryResult(
            status=EmailDeliveryStatus.SENT,
            message=message,
        )


class EmailService:
    """
    Serviço de aplicação responsável pelo envio de mensagens
    de e-mail através de um provider configurado.
    """

    def __init__(self, provider: EmailProvider):
        self.provider = provider

    def send(self, message: EmailMessage) -> EmailDeliveryResult:
        result = self.provider.send(message)
        _record(self.provider, result)
        return result


logger = logging.getLogger(__name__)


def _record(provider, result: EmailDeliveryResult) -> None:
    """Registra o envio (admin › E-mails enviados) e loga a falha.

    Nunca derruba quem enviou: um erro aqui não pode impedir o login.
    """
    if not result.is_sent:
        logger.warning(
            "Falha ao enviar e-mail para %s (%s): %s",
            result.message.recipient, result.message.subject, result.error,
        )
    try:
        from .models import EmailLog

        EmailLog.objects.create(
            recipient=result.message.recipient[:254],
            subject=result.message.subject[:255],
            status=EmailLog.Status.SENT if result.is_sent else EmailLog.Status.FAILED,
            error=result.error or "",
            provider=str(getattr(provider, "name", ""))[:40],
        )
    except Exception:  # noqa: BLE001
        logger.exception("Não foi possível registrar o envio de e-mail.")


class EmailServiceFactory:
    """
    Factory responsável por construir a implementação padrão
    do serviço de e-mail da aplicação.
    """

    @classmethod
    def create(cls) -> EmailService:
        provider = DjangoEmailProvider()
        return EmailService(provider=provider)