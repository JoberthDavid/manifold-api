"""
Ajudas do admin para as operações de integração: validação do schema
conforme a autenticação da integração, a URL pública da operação, o
endpoint técnico criado junto e a tela "Testar operação".
"""

from __future__ import annotations

import json
import time

from django import forms
from django.utils.html import format_html

from apps.integrations.models import AuthenticationType, IntegrationOperation
from apps.integrations.services import technical_endpoints


def schema_problems(authentication_type: str, schema: dict) -> list[str]:
    """O que falta (ou sobra) no request_schema para o tipo de autenticação da integração."""
    problems = []
    authentication = (schema or {}).get("authentication") or {}
    if authentication_type == AuthenticationType.MANIFOLD_JWT:
        if not isinstance(authentication.get("audience"), str) or not authentication.get("audience"):
            problems.append(
                "a integração usa JWT interno do Manifold: informe "
                "'authentication.audience' (o nome que a API de destino espera, "
                "por exemplo \"pricebook-engine\")"
            )
        scopes = authentication.get("scopes")
        if not isinstance(scopes, list) or not scopes or not all(isinstance(x, str) and x for x in scopes):
            problems.append(
                "a integração usa JWT interno do Manifold: informe "
                "'authentication.scopes' como lista, por exemplo [\"sicro:read\"]"
            )
    elif authentication:
        problems.append(
            "o schema tem 'authentication', mas a integração não usa JWT interno "
            "do Manifold: ele será ignorado (troque a autenticação da integração "
            "ou remova a chave)"
        )
    return problems


class IntegrationOperationAdminForm(forms.ModelForm):
    class Meta:
        model = IntegrationOperation
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        integration = cleaned.get("integration") or getattr(self.instance, "integration", None)
        schema = cleaned.get("request_schema")
        if integration is not None and isinstance(schema, dict):
            for problem in schema_problems(integration.authentication_type, schema):
                self.add_error("request_schema", problem)
        return cleaned


def public_url(operation: IntegrationOperation) -> str:
    if not operation.pk or not operation.slug:
        return "-"
    endpoint = technical_endpoints.endpoint_for(operation)
    state = "endpoint técnico ativo" if endpoint and endpoint.enabled else (
        "endpoint técnico desativado" if endpoint else "sem endpoint técnico"
    )
    return format_html(
        "<code>{} {}</code><br><small>{}</small>",
        operation.http_method,
        technical_endpoints.public_path(operation),
        state,
    )


def example_parameters(operation: IntegrationOperation) -> dict:
    """Os parâmetros que o schema espera, vazios, para preencher no teste."""
    schema = operation.request_schema or {}
    names = []
    for section in ("path", "query", "body", "headers"):
        values = schema.get(section) or {}
        if isinstance(values, dict):
            names += [str(v) for v in values.values()]
    return {name: "" for name in dict.fromkeys(names)}


class OperationTestForm(forms.Form):
    parameters = forms.CharField(
        label="Parâmetros (JSON)",
        widget=forms.Textarea(attrs={"rows": 8, "cols": 80, "style": "font-family: monospace"}),
        help_text=(
            "Os nomes vêm do schema da operação. Parâmetros vazios não são enviados. "
            "A chamada é feita como o seu usuário (subject user:<id>), com a autenticação da integração."
        ),
    )

    def clean_parameters(self):
        try:
            value = json.loads(self.cleaned_data["parameters"] or "{}")
        except json.JSONDecodeError as error:
            raise forms.ValidationError(f"JSON inválido: {error}") from error
        if not isinstance(value, dict):
            raise forms.ValidationError("Informe um objeto JSON, como {\"codigo\": \"123\"}.")
        return {k: v for k, v in value.items() if v not in ("", None)}


def run_test(operation: IntegrationOperation, parameters: dict, subject: str) -> dict:
    """Executa a operação pelo gateway e devolve o que mostrar: ok, tempo, resposta ou erro."""
    from apps.integrations.gateway import IntegrationGateway

    started = time.monotonic()
    try:
        result = IntegrationGateway(operation.integration).execute(
            operation=operation,
            parameters=parameters,
            subject=subject,
        )
    except Exception as error:  # noqa: BLE001 - a tela mostra qualquer falha
        return {"ok": False, "seconds": time.monotonic() - started, "error": str(error)}
    if isinstance(result, (dict, list)):
        text = json.dumps(result, ensure_ascii=False, indent=2)
    else:
        text = "" if result is None else str(result)
    if len(text) > 20000:
        text = text[:20000] + "\n… (cortado)"
    return {"ok": True, "seconds": time.monotonic() - started, "response": text}
