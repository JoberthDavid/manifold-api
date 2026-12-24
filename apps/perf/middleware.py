"""Mede e guarda cada requisição da API (só com PERF_ENABLED=True)."""

import logging
import re

from apps.perf import switch
from apps.perf.timing import PerfTimingMiddleware

logger = logging.getLogger(__name__)

OPERATION = re.compile(r"^/api/integrations/([^/]+)/([^/]+)/?$")


def operation_name(path: str) -> str:
    """'/api/integrations/budget-engine/consultar-orcamento/' → 'budget-engine/consultar-orcamento'."""
    match = OPERATION.match(path)
    return f"{match.group(1)}/{match.group(2)}" if match else path


class ManifoldPerfMiddleware(PerfTimingMiddleware):
    """Guarda a medição em perf_samples e devolve o id em X-Perf-Id.

    O eng-app lê o X-Perf-Id e manda o tempo que o usuário viu
    (POST /api/perf/client/), que completa a mesma linha.
    """

    def active(self, request) -> bool:
        """A chave do admin (ou PERF_ENABLED); a marca X-Perf de fora não vale aqui."""
        return switch.is_on()

    def record(self, request, response, values):
        path = request.path
        if not path.startswith("/api/") or path.startswith("/api/perf/") or request.method == "OPTIONS":
            return
        try:
            from apps.perf.models import PerfSample

            user = getattr(request, "user", None)
            email = getattr(user, "email", "") if getattr(user, "is_authenticated", False) else ""
            sample = PerfSample.from_values(
                values,
                method=request.method,
                path=path[:255],
                operation=operation_name(path)[:160],
                status=response.status_code,
                user_email=email or "",
            )
            sample.save()
            response["X-Perf-Id"] = str(sample.id)
        except Exception:  # noqa: BLE001 - a medição nunca derruba a requisição
            logger.exception("Não foi possível guardar a medição de desempenho.")
