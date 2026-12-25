"""Perfil de uso real, tirado da medição de desempenho (apps/perf).

Mostra o que o teste de carga precisa imitar (docs/teste-de-carga.md):

- quais operações os usuários mais chamam e quanto cada uma demora;
- o ritmo de cada usuário: chamadas por minuto em que ele está ativo, e o
  intervalo típico entre uma chamada e a seguinte;
- o pico de usuários ao mesmo tempo (janelas de 5 minutos).

Só entram as medições de usuários (origem USER), sem os usuários do teste
de carga. A medição precisa ter ficado ligada enquanto as pessoas usavam o
sistema.
"""

import statistics
from collections import Counter, defaultdict
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.perf.models import PerfSample

LOAD_TEST_DOMAIN = "@teste-carga.invalid"


def percentile(values, fraction):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return ordered[index]


class Command(BaseCommand):
    help = "Perfil de uso real (operações mais chamadas, ritmo por usuário, pico simultâneo) para o teste de carga."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=float, default=7, help="Período, em dias (padrão: 7).")
        parser.add_argument("--limite", type=int, default=25, help="Quantas operações mostrar (padrão: 25).")

    def handle(self, *args, **options):
        since = timezone.now() - timedelta(days=options["dias"])
        samples = list(
            PerfSample.objects.filter(created_at__gte=since, source=PerfSample.Source.USER)
            .exclude(user_email__endswith=LOAD_TEST_DOMAIN)
            .exclude(operation__startswith="/")
            .order_by("created_at")
            .values_list("created_at", "user_email", "operation", "total_ms", "client_ms")
        )
        if not samples:
            self.stdout.write("Nenhuma medição de usuários no período. Ligue a medição e deixe as pessoas usarem o sistema.")
            return

        self._operations(samples, options["limite"])
        self._rhythm(samples)
        self._concurrency(samples)

    def _operations(self, samples, limit):
        counts = Counter(operation for _, _, operation, _, _ in samples)
        times = defaultdict(list)
        for _, _, operation, total_ms, client_ms in samples:
            times[operation].append(client_ms if client_ms else total_ms)
        total = sum(counts.values())

        self.stdout.write(f"\nOperações mais chamadas ({total} chamadas medidas)\n")
        self.stdout.write(f"{'operação':<58} {'nº':>6} {'%':>6} {'p50 ms':>8} {'p95 ms':>8}")
        for operation, count in counts.most_common(limit):
            values = times[operation]
            self.stdout.write(
                f"{operation[:58]:<58} {count:>6} {100 * count / total:>5.1f}% "
                f"{percentile(values, 0.5):>8.0f} {percentile(values, 0.95):>8.0f}"
            )

    def _rhythm(self, samples):
        by_user = defaultdict(list)
        for created_at, email, _, _, _ in samples:
            by_user[email or "(sem e-mail)"].append(created_at)

        per_minute, gaps = [], []
        for moments in by_user.values():
            minutes = Counter(moment.replace(second=0, microsecond=0) for moment in moments)
            per_minute.extend(minutes.values())
            for previous, current in zip(moments, moments[1:]):
                gap = (current - previous).total_seconds()
                if 0 < gap <= 300:  # mais de 5 min parado conta como outra sessão
                    gaps.append(gap)

        self.stdout.write("\nRitmo por usuário\n")
        self.stdout.write(f"usuários distintos no período: {len(by_user)}")
        self.stdout.write(
            f"chamadas por minuto ativo: média {statistics.mean(per_minute):.1f}, p95 {percentile(per_minute, 0.95):.0f}"
        )
        if gaps:
            self.stdout.write(
                f"intervalo entre chamadas (s): p25 {percentile(gaps, 0.25):.1f}, "
                f"mediana {percentile(gaps, 0.5):.1f}, p75 {percentile(gaps, 0.75):.1f}"
            )
            self.stdout.write(
                "  → use a faixa p25–p75 como espera entre ações no teste de carga (LOCUST_ESPERA_MIN/MAX)."
            )

    def _concurrency(self, samples):
        windows = defaultdict(set)
        for created_at, email, _, _, _ in samples:
            bucket = created_at.replace(minute=created_at.minute - created_at.minute % 5, second=0, microsecond=0)
            windows[bucket].add(email)
        peak_at, peak_users = max(windows.items(), key=lambda item: len(item[1]))
        local = timezone.localtime(peak_at).strftime("%d/%m %H:%M")
        self.stdout.write("\nPico de uso\n")
        self.stdout.write(f"mais usuários ativos na mesma janela de 5 min: {len(peak_users)} (em {local})")
