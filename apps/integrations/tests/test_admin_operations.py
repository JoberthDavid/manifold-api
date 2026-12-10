"""Admin das operações: endpoint técnico automático, validação do schema, testar operação e erros do destino."""

from unittest.mock import Mock, patch

import requests
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.integrations.admin_operation import schema_problems
from apps.integrations.exceptions import IntegrationCredentialError, IntegrationNotConfiguredError
from apps.integrations.gateway import IntegrationGateway
from apps.integrations.models import AuthenticationType, HttpMethod, Integration, IntegrationOperation
from apps.integrations.services import technical_endpoints
from apps.security.models import TechnicalEndpoint


def response(status_code=200, json_data=None, text=""):
    mock = Mock()
    mock.status_code = status_code
    mock.content = b"x"
    mock.text = text
    mock.headers = {"Content-Type": "application/json"}
    if json_data is None:
        mock.json.side_effect = ValueError("sem json")
    else:
        mock.json.return_value = json_data
    mock.raise_for_status.side_effect = None if status_code < 400 else requests.HTTPError(f"HTTP {status_code}")
    return mock


class OperationAdminTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(email="admin@example.com", password="x-password-123")
        self.client.force_login(self.user)
        self.integration = Integration.objects.create(
            name="Pricebook", slug="scraper", base_url="http://127.0.0.1:8003",
            authentication_type=AuthenticationType.NONE,
        )  # fmt: skip
        self.operation = IntegrationOperation.objects.create(
            integration=self.integration, name="Buscar composições", slug="buscar-composicoes",
            http_method=HttpMethod.GET, path="/composicoes/",
            request_schema={"query": {"generic_item__code__in": "generic_item__code__in"}},
        )  # fmt: skip

    def test_sync_creates_the_technical_endpoint_once(self):
        endpoint, created = technical_endpoints.sync(self.operation)
        self.assertTrue(created)
        self.assertEqual((endpoint.http_method, endpoint.path), ("GET", "/api/integrations/scraper/buscar-composicoes/"))
        self.assertEqual(endpoint.name, "Pricebook — Buscar composições")
        _, created_again = technical_endpoints.sync(self.operation)
        self.assertFalse(created_again)
        self.assertEqual(TechnicalEndpoint.objects.count(), 1)

        self.operation.enabled = False
        self.operation.save()
        endpoint, _ = technical_endpoints.sync(self.operation)
        self.assertFalse(endpoint.enabled)

    def test_integration_action_syncs_all_operations(self):
        self.client.post(
            reverse("admin:integrations_integration_changelist"),
            {"action": "sync_technical_endpoints", "_selected_action": [self.integration.pk]},
        )
        self.assertTrue(TechnicalEndpoint.objects.filter(path="/api/integrations/scraper/buscar-composicoes/").exists())

    def test_operation_page_shows_public_url_and_test_button(self):
        technical_endpoints.sync(self.operation)
        page = self.client.get(reverse("admin:integrations_integrationoperation_change", args=[self.operation.pk]))
        self.assertContains(page, "/api/integrations/scraper/buscar-composicoes/")
        self.assertContains(page, "endpoint técnico ativo")
        self.assertContains(page, "Testar operação")

    def test_schema_problems(self):
        jwt = AuthenticationType.MANIFOLD_JWT
        self.assertEqual(schema_problems(jwt, {"authentication": {"audience": "x", "scopes": ["a:read"]}}), [])
        self.assertEqual(len(schema_problems(jwt, {})), 2)
        self.assertEqual(len(schema_problems(jwt, {"authentication": {"audience": "x", "scopes": "a:read"}})), 1)
        self.assertEqual(len(schema_problems(AuthenticationType.NONE, {"authentication": {"audience": "x"}})), 1)
        self.assertEqual(schema_problems(AuthenticationType.NONE, {"query": {}}), [])

    @patch("apps.integrations.gateway.requests.request")
    def test_test_view_runs_the_operation(self, request):
        request.return_value = response(json_data={"results": [{"code": "4915757"}]})
        url = reverse("admin:integrations_integrationoperation_test", args=[self.operation.pk])

        page = self.client.get(url)
        self.assertContains(page, "generic_item__code__in")

        result = self.client.post(url, {"parameters": '{"generic_item__code__in": "4915757", "vazio": ""}'})
        self.assertContains(result, "Resposta em")
        self.assertContains(result, "4915757")
        self.assertEqual(request.call_args.kwargs["params"], {"generic_item__code__in": "4915757"})

    @patch("apps.integrations.gateway.requests.request")
    def test_test_view_shows_the_destination_error(self, request):
        request.return_value = response(401, {"detail": "Token JWT inválido: audience diferente de 'x'"})
        result = self.client.post(
            reverse("admin:integrations_integrationoperation_test", args=[self.operation.pk]),
            {"parameters": "{}"},
        )
        self.assertContains(result, "Falhou em")
        self.assertContains(result, "audience diferente de")

    def test_test_view_rejects_invalid_json(self):
        result = self.client.post(
            reverse("admin:integrations_integrationoperation_test", args=[self.operation.pk]),
            {"parameters": "{nao é json"},
        )
        self.assertContains(result, "JSON inválido")


class GatewayErrorDetailTests(TestCase):
    def setUp(self):
        self.integration = Integration.objects.create(
            name="Destino", base_url="https://api.example.com", authentication_type=AuthenticationType.NONE
        )
        self.operation = IntegrationOperation.objects.create(
            integration=self.integration, name="Ler", http_method=HttpMethod.GET, path="/x/"
        )

    @patch("apps.integrations.gateway.requests.request")
    def test_credential_errors_carry_the_destination_detail(self, request):
        request.return_value = response(401, {"detail": "O subject do JWT não possui o formato esperado."})
        with self.assertRaisesMessage(
            IntegrationCredentialError,
            "A integração rejeitou as credenciais (HTTP 401: O subject do JWT não possui o formato esperado.).",
        ):
            IntegrationGateway(self.integration).execute(operation=self.operation)

    @patch("apps.integrations.gateway.requests.request")
    def test_other_errors_carry_the_destination_detail(self, request):
        request.return_value = response(404, {"detail": "Composição 0919013 não encontrada"})
        with self.assertRaisesMessage(
            IntegrationNotConfiguredError, "A integração retornou HTTP 404: Composição 0919013 não encontrada."
        ):
            IntegrationGateway(self.integration).execute(operation=self.operation)

    @patch("apps.integrations.gateway.requests.request")
    def test_text_and_empty_bodies(self, request):
        request.return_value = response(500, text="  erro   interno  ")
        with self.assertRaisesMessage(IntegrationNotConfiguredError, "A integração retornou HTTP 500: erro interno."):
            IntegrationGateway(self.integration).execute(operation=self.operation)
        request.return_value = response(500, text="")
        with self.assertRaisesMessage(IntegrationNotConfiguredError, "A integração retornou HTTP 500."):
            IntegrationGateway(self.integration).execute(operation=self.operation)
