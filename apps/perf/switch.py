"""Estado da medição: PERF_ENABLED (força) ou a chave do admin.

A chave é lida do banco no máximo a cada CACHE_SECONDS por processo, para
não custar uma consulta por requisição.
"""

import time

from django.utils import timezone

from apps.perf import timing

CACHE_SECONDS = 5.0
_cache = {"value": False, "read_at": 0.0}


def is_on() -> bool:
    if timing.ENABLED:
        return True
    now = time.monotonic()
    if now - _cache["read_at"] < CACHE_SECONDS:
        return _cache["value"]
    _cache["value"] = _read()
    _cache["read_at"] = now
    return _cache["value"]


def _read() -> bool:
    from apps.perf.models import PerfSwitch

    try:
        switch = PerfSwitch.objects.filter(pk=1).first()
    except Exception:  # noqa: BLE001 - sem a tabela (antes do migrate), desligada
        return False
    if not switch or not switch.enabled:
        return False
    if switch.until and timezone.now() >= switch.until:
        return False
    return True


def turn(on: bool, hours: float | None, user_email: str) -> "PerfSwitch":  # noqa: F821
    from apps.perf.models import PerfSwitch

    switch = PerfSwitch.load()
    switch.enabled = on
    switch.until = timezone.now() + timezone.timedelta(hours=hours) if on and hours else None
    switch.changed_by = user_email
    switch.save()
    forget()
    return switch


def forget() -> None:
    """Lê a chave de novo na próxima requisição (deste processo)."""
    _cache["read_at"] = 0.0
