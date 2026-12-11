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
from apps.security.models import ServiceTechnicalEndpoint, TechnicalEndpoint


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


def path_for(integration_slug: str, operation_slug: str) -> str:
    return reverse(
        "integrations-api:execute",
        kwargs={"integration_slug": integration_slug, "operation_slug": operation_slug},
    )


def move(operation: IntegrationOperation, old_integration_slug: str) -> TechnicalEndpoint:
    """
    A integração trocou de slug: o endpoint técnico do caminho antigo
    passa para o novo, com as autorizações dos serviços. Se já existe um
    endpoint no caminho novo (cadastrado à mão, por exemplo), as
    autorizações do antigo passam para ele e o antigo é apagado.
    """
    old = TechnicalEndpoint.objects.filter(
        http_method=operation.http_method,
        path=path_for(old_integration_slug, operation.slug),
    ).first()
    current = endpoint_for(operation)
    if old is not None and current is None:
        old.path = public_path(operation)
        old.name = f"{operation.integration.name} — {operation.name}"
        old.save(update_fields=("path", "name", "updated_at"))
    elif old is not None and current is not None and old.pk != current.pk:
        for link in ServiceTechnicalEndpoint.objects.filter(endpoint=old):
            moved, _ = ServiceTechnicalEndpoint.objects.get_or_create(
                service=link.service,
                endpoint=current,
                defaults={"enabled": link.enabled},
            )
            if link.enabled and not moved.enabled:
                moved.enabled = True
                moved.save(update_fields=("enabled",))
        old.delete()
    endpoint, _ = sync(operation)
    return endpoint


def rename_integration(integration, old_slug: str) -> int:
    """Move os endpoints técnicos de todas as operações para o slug novo. Devolve quantas operações."""
    operations = list(IntegrationOperation.objects.filter(integration=integration))
    for operation in operations:
        move(operation, old_slug)
    return len(operations)
