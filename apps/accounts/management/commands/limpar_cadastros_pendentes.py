from django.core.management.base import BaseCommand

from apps.accounts.signup import PENDING_DAYS, purge_pending


class Command(BaseCommand):
    help = "Apaga os cadastros públicos não confirmados há mais de 7 dias (rodar pelo cron, uma vez por dia)."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=PENDING_DAYS)
        parser.add_argument("--simular", action="store_true", help="Só lista, sem apagar.")

    def handle(self, *args, **options):
        removed = purge_pending(options["dias"], dry_run=options["simular"])
        verb = "Seriam apagados" if options["simular"] else "Apagados"
        self.stdout.write(f"{verb} {len(removed)} cadastros não confirmados.")
