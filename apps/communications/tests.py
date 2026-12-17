from django.core import mail
from django.test import TestCase, override_settings

from .email import (
    EmailDeliveryStatus,
    EmailMessage,
)
from .services import (
    DjangoEmailProvider,
    EmailService,
    EmailServiceFactory,
)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Manifold <noreply@manifold.local>",
)
class DjangoEmailProviderTests(TestCase):
    def setUp(self):
        self.message = EmailMessage(
            recipient="user@example.com",
            subject="Teste de e-mail",
            body="Esta é uma mensagem de teste.",
        )

    def test_send_email_successfully(self):
        provider = DjangoEmailProvider()

        result = provider.send(self.message)

        self.assertEqual(
            result.status,
            EmailDeliveryStatus.SENT,
        )
        self.assertTrue(result.is_sent)
        self.assertIsNone(result.error)

        self.assertEqual(len(mail.outbox), 1)

        sent_email = mail.outbox[0]

        self.assertEqual(
            sent_email.subject,
            "Teste de e-mail",
        )
        self.assertEqual(
            sent_email.body,
            "Esta é uma mensagem de teste.",
        )
        self.assertEqual(
            sent_email.to,
            ["user@example.com"],
        )
        self.assertEqual(
            sent_email.from_email,
            "Manifold <noreply@manifold.local>",
        )

    def test_send_email_with_custom_sender(self):
        message = EmailMessage(
            recipient="user@example.com",
            subject="Teste",
            body="Mensagem",
            sender="Sistema <system@example.com>",
        )

        provider = DjangoEmailProvider()

        result = provider.send(message)

        self.assertEqual(
            result.status,
            EmailDeliveryStatus.SENT,
        )

        self.assertEqual(len(mail.outbox), 1)

        sent_email = mail.outbox[0]

        self.assertEqual(
            sent_email.from_email,
            "Sistema <system@example.com>",
        )

    def test_send_email_with_reply_to(self):
        message = EmailMessage(
            recipient="user@example.com",
            subject="Teste",
            body="Mensagem",
            reply_to="support@example.com",
        )

        provider = DjangoEmailProvider()

        result = provider.send(message)

        self.assertEqual(
            result.status,
            EmailDeliveryStatus.SENT,
        )

        self.assertEqual(len(mail.outbox), 1)

        sent_email = mail.outbox[0]

        self.assertEqual(
            sent_email.reply_to,
            ["support@example.com"],
        )


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Manifold <noreply@manifold.local>",
)
class EmailServiceTests(TestCase):
    def test_service_delegates_to_provider(self):
        provider = DjangoEmailProvider()
        service = EmailService(provider=provider)

        message = EmailMessage(
            recipient="user@example.com",
            subject="Teste do serviço",
            body="Mensagem enviada pelo EmailService.",
        )

        result = service.send(message)

        self.assertEqual(
            result.status,
            EmailDeliveryStatus.SENT,
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_factory_creates_email_service(self):
        service = EmailServiceFactory.create()

        self.assertIsInstance(
            service,
            EmailService,
        )

        self.assertIsInstance(
            service.provider,
            DjangoEmailProvider,
        )

class EmailLogTests(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_registra_envio(self):
        from .models import EmailLog

        EmailServiceFactory.create().send(EmailMessage(recipient="a@example.com", subject="Oi", body="segredo 123"))
        log = EmailLog.objects.get()
        self.assertEqual((log.recipient, log.subject, log.status), ("a@example.com", "Oi", "SENT"))

    @override_settings(EMAIL_BACKEND="apps.communications.tests.BrokenBackend")
    def test_registra_falha(self):
        from .models import EmailLog

        result = EmailServiceFactory.create().send(EmailMessage(recipient="a@example.com", subject="Oi", body="x"))
        self.assertFalse(result.is_sent)
        log = EmailLog.objects.get()
        self.assertEqual(log.status, "FAILED")
        self.assertIn("SMTP fora", log.error)


from django.core.mail.backends.base import BaseEmailBackend  # noqa: E402


class BrokenBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise OSError("SMTP fora do ar")


class SmtpConfigurationTests(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="")
    def test_sem_host_explica_o_que_falta(self):
        result = DjangoEmailProvider().send(EmailMessage(recipient="a@example.com", subject="Oi", body="x"))
        self.assertFalse(result.is_sent)
        self.assertIn("SMTP não configurado", result.error)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend",
        EMAIL_HOST="smtp.example.com", EMAIL_USE_TLS=True, EMAIL_USE_SSL=True,
    )
    def test_tls_e_ssl_juntos(self):
        result = DjangoEmailProvider().send(EmailMessage(recipient="a@example.com", subject="Oi", body="x"))
        self.assertIn("não podem estar ligados juntos", result.error)
