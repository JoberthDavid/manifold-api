"""Benchmark: chama cada operação de leitura de cada serviço e mede.

Exemplo:
    python manage.py medir_desempenho --param budget_id=3 --param project_id=1

Só operações GET (leitura) entram, para não alterar dados. Operação cujo
caminho pede um parâmetro não informado (ex.: {budget_id}) é pulada e
listada no fim. Cada chamada vira uma medição de origem "Benchmark" no
admin (Desempenho › Medições › Resumo por operação).

Para separar rede de código nos motores, ligue PERF_ENABLED=True neles
também; sem isso, o tempo deles aparece como "serviço sem medição".
"""

import re
import time

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.integrations.gateway import IntegrationGateway
from apps.integrations.models import Integration, IntegrationOperation
from apps.perf import timing
from apps.perf.models import PerfSample
from apps.perf.summary import OperationSummary
from apps.security.services import user_access

PLACEHOLDER = re.compile(r"{(\w+)}")


class Command(BaseCommand):
    help = "Chama cada operação de leitura dos serviços do manifold e mede banco, Python e rede."

    def add_arguments(self, parser):
        parser.add_argument("--repeticoes", type=int, default=3, help="Chamadas por operação (padrão: 3).")
        parser.add_argument(
            "--param", action="append", default=[], metavar="NOME=VALOR",
            help="Parâmetro usado nas operações (repita): --param budget_id=3 --param project_id=1.",
        )
        parser.add_argument("--servico", help="Só este serviço (slug), ex.: budget-engine.")
        parser.add_argument("--operacao", help="Só operações cujo slug contém este texto.")
        parser.add_argument("--usuario", help="E-mail do usuário das chamadas (padrão: o primeiro superusuário).")
        parser.add_argument("--nao-guardar", action="store_true", help="Só mostra; não grava no admin.")

    def handle(self, *args, **options):
        parameters = {}
        for item in options["param"]:
            name, sep, value = item.partition("=")
            if not sep or not name:
                raise CommandError(f"Parâmetro inválido: {item!r} (use NOME=VALOR).")
            parameters[name.strip()] = value.strip()

        user = self._user(options["usuario"])
        claims = user_access.jwt_claims(user)
        repetitions = max(options["repeticoes"], 1)
        timing.install()

        operations = IntegrationOperation.objects.filter(
            enabled=True, integration__enabled=True, http_method="GET"
        ).select_related("integration").order_by("integration__slug", "slug")
        if options["servico"]:
            operations = operations.filter(integration__slug=options["servico"])
        if options["operacao"]:
            operations = operations.filter(slug__icontains=options["operacao"])

        skipped, results = [], []
        for operation in operations:
            missing = [name for name in PLACEHOLDER.findall(operation.path) if name not in parameters]
            name = f"{operation.integration.slug}/{operation.slug}"
            if missing:
                skipped.append((name, ", ".join(missing)))
                continue
            summary = OperationSummary(name)
            for _ in range(repetitions):
                sample = self._call(operation, parameters, user, claims, name)
                if not options["nao_guardar"]:
                    sample.save()
                summary.add(sample)
            results.append(summary)
            self._print_row(summary)

        self.stdout.write("")
        if skipped:
            self.stdout.write(self.style.WARNING(f"{len(skipped)} operações puladas (falta parâmetro):"))
            for name, missing in skipped:
                self.stdout.write(f"  {name}: {missing}")
        self.stdout.write(self.style.SUCCESS(
            f"{len(results)} operações medidas, {repetitions}× cada. Resumo: admin › Desempenho › Medições › Resumo por operação."
        ))

    def _user(self, email):
        queryset = User.objects.filter(is_active=True)
        user = queryset.filter(email=email).first() if email else queryset.filter(is_superuser=True).order_by("id").first()
        if not user:
            raise CommandError("Usuário não encontrado (use --usuario com o e-mail de um usuário ativo).")
        return user

    def _call(self, operation, parameters, user, claims, name):
        token = timing.start()
        collector = timing.current()
        status = 200
        try:
            IntegrationGateway(operation.integration).execute(
                operation=operation, parameters=dict(parameters), subject=f"user:{user.id}", claims=claims,
            )
        except Exception as exc:  # noqa: BLE001 - erro da operação também é medido
            status = getattr(exc, "status_code", 0) or 0
            self.stderr.write(f"  {name}: {str(exc)[:160]}")
        finally:
            values = collector.finish()
            timing.stop(token)
        time.sleep(0.05)
        return PerfSample.from_values(
            values,
            source=PerfSample.Source.BENCHMARK,
            method="GET",
            path=operation.path[:255],
            operation=name[:160],
            status=status,
            user_email=user.email,
        )

    def _print_row(self, summary):
        categories = summary.categories
        self.stdout.write(
            f"{summary.operation:<60} {summary.mean_seen:>8.0f} ms  "
            f"banco {categories['Banco']:>6.0f}  python {categories['Python']:>6.0f}  "
            f"rede {categories['Rede']:>6.0f}  sem medição {categories['Sem medição']:>6.0f}  "
            f"consultas {summary.mean_queries:>5.1f}  → {summary.bottleneck}"
        )
