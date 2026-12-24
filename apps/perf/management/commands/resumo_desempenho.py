from django.core.management.base import BaseCommand

from apps.perf.summary import summarize


class Command(BaseCommand):
    help = "Resumo das medições por operação, com o gargalo de cada uma."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=float, default=1, help="Período, em dias (padrão: 1).")
        parser.add_argument("--origem", choices=["USER", "BENCHMARK"], help="Só usuário ou só benchmark.")
        parser.add_argument("--operacao", help="Só operações que contêm este texto.")
        parser.add_argument("--limite", type=int, default=30, help="Quantas operações mostrar (padrão: 30).")

    def handle(self, *args, **options):
        rows = summarize(days=options["dias"], source=options["origem"], operation=options["operacao"])
        if not rows:
            self.stdout.write("Nenhuma medição no período.")
            return
        self.stdout.write(
            f"{'operação':<60} {'nº':>4} {'média':>7} {'p95':>7} {'banco':>7} {'python':>7} {'rede':>7} {'s/med':>7} {'cons.':>6}  gargalo"
        )
        for row in rows[: options["limite"]]:
            c = row.categories
            self.stdout.write(
                f"{row.operation[:60]:<60} {row.count:>4} {row.mean_seen:>7.0f} {row.p95_seen:>7.0f} "
                f"{c['Banco']:>7.0f} {c['Python']:>7.0f} {c['Rede']:>7.0f} {c['Sem medição']:>7.0f} "
                f"{row.mean_queries:>6.1f}  {row.bottleneck}"
            )
