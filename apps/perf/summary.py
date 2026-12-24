"""Resumo das medições por operação e o gargalo de cada uma."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.utils import timezone

from apps.perf.models import PerfSample

# (chave, rótulo, categoria)
PARTS = (
    ("browser_net", "Rede navegador ↔ manifold", "Rede"),
    ("manifold_app", "Python do manifold", "Python"),
    ("manifold_db", "Banco do manifold", "Banco"),
    ("engines_app", "Python dos motores", "Python"),
    ("engines_db", "Banco dos motores", "Banco"),
    ("internal_net", "Rede entre serviços", "Rede"),
    ("other", "Serviço sem medição", "Sem medição"),
)
LABELS = {key: label for key, label, _ in PARTS}
CATEGORIES = ("Rede", "Python", "Banco", "Sem medição")


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(int(round(fraction * (len(ordered) - 1))), len(ordered) - 1)
    return ordered[index]


def parts_of(sample: PerfSample) -> dict[str, float | None]:
    return {
        "browser_net": sample.browser_net_ms,
        "manifold_app": sample.app_ms,
        "manifold_db": sample.db_ms,
        "engines_app": sample.engines_app_ms,
        "engines_db": sample.engines_db_ms,
        "internal_net": sample.deep_net_ms,
        "other": sample.deep_other_ms,
    }


@dataclass
class OperationSummary:
    operation: str
    count: int = 0
    seen: list[float] = field(default_factory=list)  # tempo do usuário (ou do manifold)
    with_client: int = 0
    queries: list[int] = field(default_factory=list)
    sums: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    counts: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    errors: int = 0

    def add(self, sample: PerfSample) -> None:
        self.count += 1
        self.seen.append(sample.client_ms if sample.client_ms is not None else sample.total_ms)
        self.with_client += sample.client_ms is not None
        self.queries.append(sample.deep_queries)
        self.errors += sample.status >= 400 or sample.status == 0
        for key, value in parts_of(sample).items():
            if value is not None:
                self.sums[key] += value
                self.counts[key] += 1

    def mean(self, key: str) -> float:
        return self.sums[key] / self.counts[key] if self.counts[key] else 0.0

    @property
    def mean_seen(self) -> float:
        return sum(self.seen) / len(self.seen) if self.seen else 0.0

    @property
    def p95_seen(self) -> float:
        return percentile(self.seen, 0.95)

    @property
    def mean_queries(self) -> float:
        return sum(self.queries) / len(self.queries) if self.queries else 0.0

    @property
    def impact(self) -> float:
        """Tempo somado: onde otimizar rende mais."""
        return sum(self.seen)

    @property
    def parts(self) -> list[tuple[str, float]]:
        return [(LABELS[key], self.mean(key)) for key, _, _ in PARTS]

    @property
    def categories(self) -> dict[str, float]:
        totals = dict.fromkeys(CATEGORIES, 0.0)
        for key, _, category in PARTS:
            totals[category] += self.mean(key)
        return totals

    @property
    def bottleneck(self) -> str:
        key = max((key for key, _, _ in PARTS), key=self.mean)
        return LABELS[key] if self.mean(key) > 0 else "—"

    @property
    def bottleneck_category(self) -> str:
        categories = self.categories
        category = max(categories, key=categories.get)
        return category if categories[category] > 0 else "—"


def summarize(days: float = 1, source: str | None = None, operation: str | None = None) -> list[OperationSummary]:
    queryset = PerfSample.objects.filter(created_at__gte=timezone.now() - timedelta(days=days))
    if source:
        queryset = queryset.filter(source=source)
    if operation:
        queryset = queryset.filter(operation__icontains=operation)
    groups: dict[str, OperationSummary] = {}
    for sample in queryset.iterator():
        groups.setdefault(sample.operation, OperationSummary(sample.operation)).add(sample)
    return sorted(groups.values(), key=lambda item: item.impact, reverse=True)
