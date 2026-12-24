from datetime import timedelta

from django.conf import settings
from django.http import Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.perf.models import PerfSample


class ClientTimingView(APIView):
    """Tempo visto no navegador para as medições recentes.

    Corpo: {"samples": [{"id": "<X-Perf-Id>", "client_ms": 123.4}, ...]}.
    Só completa linhas sem o tempo do navegador, da última hora.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    MAX_ITEMS = 100

    def post(self, request):
        if not getattr(settings, "PERF_ENABLED", False):
            raise Http404
        items = request.data.get("samples") if isinstance(request.data, dict) else None
        if not isinstance(items, list):
            return Response({"detail": "Envie samples: [{id, client_ms}]."}, status=status.HTTP_400_BAD_REQUEST)

        since = timezone.now() - timedelta(hours=1)
        updated = 0
        for item in items[: self.MAX_ITEMS]:
            try:
                sample_id = str(item["id"])
                client_ms = float(item["client_ms"])
            except (KeyError, TypeError, ValueError):
                continue
            if not 0 <= client_ms < 600_000:
                continue
            try:
                updated += PerfSample.objects.filter(
                    id=sample_id, client_ms__isnull=True, created_at__gte=since
                ).update(client_ms=client_ms)
            except Exception:  # noqa: BLE001 - id inválido
                continue
        return Response({"updated": updated})
