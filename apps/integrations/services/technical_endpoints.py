"""
Endpoint técnico de cada operação de integração.

Um serviço chama o Manifold em /api/integrations/<integração>/<operação>/;
o gateway localiza o TechnicalEndpoint pelo método e por esse caminho e
confere se o serviço está autorizado nele. Antes, o endpoint técnico era
cadastrado à mão, com o caminho digitado; aqui ele é criado (ou
atualizado) a partir da operação, pelo admin.
"""

from __future__ import annotations

from django.urls import reverse

from apps.integrations.models import IntegrationOperation
from apps.security.models import TechnicalEndpoint


def public_path(operation: IntegrationOperation) -> str:
    """O caminho no Manifold que executa a operação."""
    return reverse(
        "integrations-api:execute",
        kwargs={
            "integration_slug": operation.integration.slug,
            "operation_slug": operation.slug,
        },
    )


def endpoint_for(operation: IntegrationOperation) -> TechnicalEndpoint | None:
    return TechnicalEndpoint.objects.filter(
        http_method=operation.http_method,
        path=public_path(operation),
    ).first()


def sync(operation: IntegrationOperation) -> tuple[TechnicalEndpoint, bool]:
    """
    Cria o endpoint técnico da operação, se ainda não existe. Se existe,
    acompanha o estado da operação (ativa ou não) e preenche nome e
    descrição vazios. Devolve (endpoint, criado).
    """
    endpoint = endpoint_for(operation)
    name = f"{operation.integration.name} — {operation.name}"
    description = (
        f"Executa a operação {operation.slug} da integração "
        f"{operation.integration.slug} ({operation.http_method} {operation.path})."
    )
    if endpoint is None:
        endpoint = TechnicalEndpoint.objects.create(
            name=name,
            http_method=operation.http_method,
            path=public_path(operation),
            description=description,
            enabled=operation.enabled,
        )
        return endpoint, True
    changed = []
    if endpoint.enabled != operation.enabled:
        endpoint.enabled = operation.enabled
        changed.append("enabled")
    if not endpoint.description:
        endpoint.description = description
        changed.append("description")
    if changed:
        endpoint.save(update_fields=(*changed, "updated_at"))
    return endpoint, False
