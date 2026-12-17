from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.communications.email import EmailMessage
from apps.communications.services import EmailServiceFactory


class Command(BaseCommand):
    help = "Envia um e-mail de teste e mostra o erro do SMTP, se houver."

    def add_arguments(self, parser):
        parser.add_argument("destino", help="E-mail que recebe o teste.")

    def handle(self, *args, **options):
        self.stdout.write(
            f"SMTP: {settings.EMAIL_HOST or '(vazio)'}:{settings.EMAIL_PORT} "
            f"TLS={settings.EMAIL_USE_TLS} SSL={settings.EMAIL_USE_SSL} "
            f"usuário={settings.EMAIL_HOST_USER or '(vazio)'} remetente={settings.DEFAULT_FROM_EMAIL}"
        )
        result = EmailServiceFactory.create().send(
            EmailMessage(
                recipient=options["destino"],
                subject="Teste de e-mail — Orçamento Infra",
                body="Se você recebeu esta mensagem, o envio de e-mail do manifold está funcionando.",
            )
        )
        if not result.is_sent:
            raise CommandError(f"Falhou: {result.error}")
        self.stdout.write(self.style.SUCCESS(f"Enviado para {options['destino']}."))
