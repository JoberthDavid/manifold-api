"""Sincronização das integrações pelo admin (Ambiente › Sincronizar integrações).

Roda o mesmo processo de scripts/configurar_ambiente_local.py com os
endereços gravados em EnvironmentSettings e registra a execução em
EnvironmentSyncRun. Os tokens gerados voltam só para a tela que pediu: o
registro guarda apenas para quais serviços houve token novo.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.utils import timezone

from apps.integrations.environment_setup import EnvironmentUrls, configure, env_lines
from apps.integrations.models import EnvironmentSettings, EnvironmentSyncRun


@dataclass
class SyncResult:
    run: EnvironmentSyncRun
    tokens: dict[str, str] = field(default_factory=dict)
    env: list[str] = field(default_factory=list)


def current_settings(request_url: str | None = None) -> EnvironmentSettings:
    """A linha de endereços; criada na primeira vez a partir do endereço do manifold."""
    found = EnvironmentSettings.objects.filter(pk=1).first()
    if found is not None:
        return found
    urls = EnvironmentUrls.from_manifold_url(request_url) if request_url else EnvironmentUrls.from_env()
    created = EnvironmentSettings(
        manifold_url=urls.manifold,
        pricebook_url=urls.pricebook,
        composition_engine_url=urls.composition_engine,
        budget_engine_url=urls.budget_engine,
    )
    created.save()
    return created


def synchronize(environment: EnvironmentSettings, *, user=None, create_tokens: bool = True) -> SyncResult:
    urls = environment.urls()
    lines: list[str] = []
    run = EnvironmentSyncRun.objects.create(
        user=user,
        urls={
            "manifold": urls.manifold,
            "pricebook": urls.pricebook,
            "composition_engine": urls.composition_engine,
            "budget_engine": urls.budget_engine,
        },
    )
    tokens: dict[str, str] = {}
    try:
        tokens = configure(urls, log=lines.append, create_tokens=create_tokens)
    except Exception as exc:  # noqa: BLE001 - registrado na execução
        run.error = f"{type(exc).__name__}: {exc}"
    else:
        run.success = True
        run.new_tokens_for = sorted(tokens)
    run.log = "\n".join(lines)
    run.finished_at = timezone.now()
    run.save()
    return SyncResult(run=run, tokens=tokens, env=env_lines(urls, tokens) if run.success else [])
