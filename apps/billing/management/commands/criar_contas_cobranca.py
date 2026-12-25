from django.core.management.base import BaseCommand

from apps.billing.accounts import ensure_all


class Command(BaseCommand):
    help = "Cria a conta de cobrança dos usuários e equipes que ainda não têm (teste a partir da virada)."

    def handle(self, *args, **options):
        users, teams = ensure_all()
        self.stdout.write(f"Contas criadas: {users} de usuários, {teams} de equipes.")
