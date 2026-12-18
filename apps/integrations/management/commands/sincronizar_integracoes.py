"""Sincroniza integrações, operações, endpoints técnicos e grupos.

É o mesmo processo de Integrações › Ambiente › Sincronizar integrações,
mas sem gerar token: pode rodar a cada deploy (deploy/vps/atualizar.sh)
sem nada a copiar para o .env. Usa os endereços gravados no admin; na
primeira vez, sem endereços gravados, eles saem de --manifold-url
(https://manifold.<domínio> → https://budget.<domínio> etc.) ou das
variáveis CONFIG_*_URL.

    python manage.py sincronizar_integracoes --manifold-url https://manifold.exemplo.com.br
"""

from django.core.management.base import BaseCommand, CommandError

from apps.integrations.services import environment_sync


class Command(BaseCommand):
    help = "Cria e atualiza integrações, operações, endpoints técnicos e grupos (sem gerar token)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--manifold-url",
            default=None,
            help="Endereço público do manifold, usado só se ainda não houver endereços gravados no admin.",
        )
        parser.add_argument("--verbose-log", action="store_true", help="Mostra cada operação sincronizada.")

    def handle(self, *args, manifold_url=None, verbose_log=False, **options):
        environment = environment_sync.current_settings(manifold_url)
        result = environment_sync.synchronize(environment, create_tokens=False)
        run = result.run
        lines = run.log.splitlines()
        if not verbose_log:
            lines = [line for line in lines if "[operação]" not in line and "[pode chamar]" not in line]
        for line in lines:
            self.stdout.write(line)
        if not run.success:
            raise CommandError(f"A sincronização falhou e nada foi alterado: {run.error}")
        self.stdout.write(self.style.SUCCESS(f"Integrações sincronizadas ({environment.manifold_url})."))
