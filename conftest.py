"""Fixtures de todos os testes do manifold-api."""

from urllib.parse import urlsplit

import pytest
import requests
import requests.adapters
from django.core.cache import cache

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "testserver"}


@pytest.fixture(autouse=True)
def _sem_rede_externa(monkeypatch, request):
    """Reprova o teste que tenta acessar um host de fora.

    A chamada recebe um ``ConnectionError`` (o código pode tratá-lo como
    trataria uma queda) e o teste falha no fim, para que a resposta seja
    simulada com ``responses`` ou ``mock``. Testes marcados com
    ``integration`` usam a rede de verdade."""
    if request.node.get_closest_marker("integration"):
        yield
        return

    tentativas: list[str] = []
    real_send = requests.adapters.HTTPAdapter.send

    def guarded_send(adapter, prepared, *args, **kwargs):
        host = urlsplit(prepared.url).hostname or ""
        if host not in _LOCAL_HOSTS:
            tentativas.append(prepared.url)
            raise requests.ConnectionError(f"rede bloqueada nos testes: {prepared.url}")
        return real_send(adapter, prepared, *args, **kwargs)

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", guarded_send)
    yield
    if tentativas:
        pytest.fail("O teste tentou acessar a rede: " + ", ".join(tentativas))


@pytest.fixture(autouse=True)
def _cache_limpo():
    """Os contadores do limite de tentativas não passam de um teste a outro."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def _chave_da_cobranca_relida():
    """A chave da cobrança (cache de 5 s por processo) não passa de um teste a outro."""
    from apps.billing import switch

    switch.forget()
    yield
    switch.forget()
