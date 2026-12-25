"""Estado da chave da cobrança, como o apps/perf/switch.py.

A chave é lida do banco no máximo a cada CACHE_SECONDS por processo, para
não custar uma consulta por requisição.
"""

import time
from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone

CACHE_SECONDS = 5.0


@dataclass(frozen=True)
class State:
    integration: bool = False
    enforcement: bool = False
    signup: bool = False
    first_enforced_at: datetime | None = None


OFF = State()
_cache = {"value": OFF, "read_at": 0.0}


class SwitchError(ValueError):
    """Combinação recusada (ex.: bloqueio sem integração)."""


def current() -> State:
    now = time.monotonic()
    if now - _cache["read_at"] < CACHE_SECONDS:
        return _cache["value"]
    _cache["value"] = _read()
    _cache["read_at"] = now
    return _cache["value"]


def integration_on() -> bool:
    return current().integration


def enforcement_on() -> bool:
    return current().enforcement


def signup_on() -> bool:
    return current().signup


def _read() -> State:
    from apps.billing.models import BillingSwitch

    try:
        row = BillingSwitch.objects.filter(pk=1).first()
    except Exception:  # noqa: BLE001 - sem a tabela (antes do migrate), desligada
        return OFF
    if not row:
        return OFF
    return State(
        integration=row.integration_enabled,
        enforcement=row.integration_enabled and row.enforcement_enabled,
        signup=row.signup_enabled,
        first_enforced_at=row.first_enforced_at,
    )


def turn_integration(on: bool, user_email: str):
    from apps.billing.models import BillingSwitch

    row = BillingSwitch.load()
    if not on and row.enforcement_enabled:
        raise SwitchError("Desligue o bloqueio antes de desligar a integração.")
    row.integration_enabled = on
    row.changed_by = user_email
    row.save()
    forget()
    return row


def turn_enforcement(on: bool, user_email: str):
    from apps.billing.models import BillingSwitch

    row = BillingSwitch.load()
    if on and not row.integration_enabled:
        raise SwitchError("Ligue a integração antes do bloqueio: sem ela o cliente não teria como pagar.")
    row.enforcement_enabled = on
    if on and row.first_enforced_at is None:
        row.first_enforced_at = timezone.now()
    row.changed_by = user_email
    row.save()
    forget()
    return row


def turn_signup(on: bool, user_email: str):
    from apps.billing.models import BillingSwitch

    row = BillingSwitch.load()
    row.signup_enabled = on
    row.changed_by = user_email
    row.save()
    forget()
    return row


def forget() -> None:
    """Lê a chave de novo na próxima consulta (deste processo)."""
    _cache["read_at"] = 0.0
