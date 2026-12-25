"""Usuários do teste de carga (docs/teste-de-carga.md).

criar: cria N usuários ativos (carga-01@teste-carga.invalid, ...), sem
senha, inclui todos na equipe indicada, dá os grupos de acesso e abre uma
sessão curta para cada um. Imprime só o JSON com o endereço e os tokens,
para redirecionar a um arquivo:

    python manage.py teste_carga criar --equipe "Teste de carga" > tokens.json

remover: revoga as sessões e apaga os usuários do teste (com as contas de
cobrança e os vínculos de equipe deles).

As sessões são criadas direto, sem login nem 2FA, por isso duram pouco
(padrão 3 horas) e o comando só roda no servidor.
"""

import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Team, TeamMembership, User
from apps.accounts.services import SessionService

DOMAIN = "teste-carga.invalid"


def load_test_users():
    return User.objects.filter(email__endswith=f"@{DOMAIN}")


class Command(BaseCommand):
    help = "Cria (com tokens de sessão) ou remove os usuários do teste de carga."

    def add_arguments(self, parser):
        sub = parser.add_subparsers(dest="acao", required=True)

        create = sub.add_parser("criar", help="Cria os usuários e imprime o JSON com os tokens.")
        create.add_argument("--equipe", required=True, help="Nome da equipe dona dos projetos do teste.")
        create.add_argument("--usuarios", type=int, default=30, help="Quantos usuários (padrão: 30).")
        create.add_argument("--horas", type=float, default=3, help="Validade das sessões, em horas (padrão: 3).")
        create.add_argument(
            "--grupo",
            action="append",
            help="Grupo de acesso (pode repetir). Padrão: os de MANIFOLD_SIGNUP_GROUPS.",
        )
        create.add_argument(
            "--url",
            default=getattr(settings, "MANIFOLD_PUBLIC_URL", "") or "https://manifold.orcamentoinfra.com.br",
            help="Endereço público do manifold, gravado no JSON.",
        )

        sub.add_parser("remover", help="Revoga as sessões e apaga os usuários do teste.")

    def handle(self, *args, **options):
        if options["acao"] == "remover":
            return self._remove()
        return self._create(options)

    def _create(self, options):
        count = options["usuarios"]
        if not 1 <= count <= 500:
            raise CommandError("Use de 1 a 500 usuários.")
        if options["horas"] <= 0 or options["horas"] > 24:
            raise CommandError("A validade das sessões vai de algumas horas até 24.")

        team = Team.objects.filter(name=options["equipe"]).first()
        if team is None:
            raise CommandError(f"Equipe não encontrada: {options['equipe']!r}.")

        names = options["grupo"] or list(getattr(settings, "MANIFOLD_SIGNUP_GROUPS", []) or [])
        groups = list(Group.objects.filter(name__in=names))
        missing = set(names) - {group.name for group in groups}
        if missing:
            raise CommandError(f"Grupo não encontrado: {', '.join(sorted(missing))}.")
        if not groups:
            raise CommandError("Informe ao menos um --grupo com acesso às operações do orçamento.")

        duration = timedelta(hours=options["horas"])
        tokens = []
        with transaction.atomic():
            for index in range(1, count + 1):
                email = f"carga-{index:03d}@{DOMAIN}"
                user = User.objects.filter(email=email).first()
                if user is None:
                    user = User(email=email, first_name=f"Carga {index:03d}", is_active=True)
                    user.set_unusable_password()
                    user.save()
                user.groups.add(*groups)
                TeamMembership.objects.get_or_create(team=team, user=user)
                _, token = SessionService.create_session(user, duration=duration, user_agent="teste-de-carga")
                tokens.append(token)

        self.stdout.write(
            json.dumps(
                {"url": options["url"].rstrip("/"), "team_id": team.pk, "hours": options["horas"], "tokens": tokens},
                indent=2,
            )
        )
        self.stderr.write(
            f"{count} usuários prontos na equipe {team.name!r}; sessões valem {options['horas']:g} h. "
            "Depois do teste: python manage.py teste_carga remover"
        )

    def _remove(self):
        users = load_test_users()
        revoked = sum(SessionService.revoke_active_sessions(user) for user in users)
        removed, _ = users.delete()
        self.stdout.write(f"Sessões revogadas: {revoked}. Registros apagados: {removed}.")
