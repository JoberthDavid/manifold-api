"""Consultas do manifold numa chamada repassada entre serviços.

Cada cálculo de orçamento faz milhares dessas chamadas: o número de
consultas por chamada pesa no tempo total.
"""

from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.integrations.models import AuthenticationType
from apps.integrations.tests.test_api_security import IntegrationApiSecurityTests
from apps.security.models import ServiceCredential
from apps.security.services.jwt_keys import JwtSigningKeyService


def fake_response():
    response = type("R", (), {})()
    response.status_code = 200
    response.headers = {"Content-Type": "application/json"}
    response.content = b"[]"
    response.raise_for_status = lambda: None
    response.json = lambda: []
    return response


class GatewayQueryTests(TestCase):
    """Usa o cenário de IntegrationApiSecurityTests, sem herdar os testes dele."""

    VGEO_PARAMETERS = IntegrationApiSecurityTests.VGEO_PARAMETERS
    authenticate = IntegrationApiSecurityTests.authenticate

    def setUp(self):
        IntegrationApiSecurityTests.setUp(self)
        for patcher in (
            patch("apps.perf.switch.is_on", return_value=False),
            patch("apps.integrations.gateway.SESSION.request", return_value=fake_response()),
        ):
            mock = patcher.start()
            self.addCleanup(patcher.stop)
        self.request_mock = mock
        JwtSigningKeyService.generate()
        self.integration.authentication_type = AuthenticationType.MANIFOLD_JWT
        self.integration.save()
        self.operation.request_schema = {
            **self.operation.request_schema,
            "authentication": {"audience": "composition-engine", "scopes": ["composition:read"]},
        }
        self.operation.save()
        self.authenticate()

    def call(self):
        with CaptureQueriesContext(connection) as context:
            response = self.client.get(self.url, data=self.VGEO_PARAMETERS)
        self.assertEqual(response.status_code, 200)
        return [query["sql"] for query in context.captured_queries]

    def test_chamada_de_servico_faz_seis_consultas_sem_escrita(self):
        self.call()  # primeira chamada grava o último uso
        queries = self.call()

        self.assertEqual(len(queries), 6, "\n".join(queries))
        self.assertFalse([sql for sql in queries if sql.startswith("UPDATE")])
        self.assertFalse([sql for sql in queries if "accounts_session" in sql])

    def test_ultimo_uso_e_gravado_no_maximo_uma_vez_por_minuto(self):
        self.call()
        first = ServiceCredential.objects.get(pk=self.credential.pk).last_used_at
        self.assertIsNotNone(first)

        self.call()
        self.assertEqual(ServiceCredential.objects.get(pk=self.credential.pk).last_used_at, first)

        ServiceCredential.objects.filter(pk=self.credential.pk).update(
            last_used_at=timezone.now() - timedelta(minutes=2)
        )
        self.call()
        self.assertGreater(ServiceCredential.objects.get(pk=self.credential.pk).last_used_at, first)

    def test_chave_decifrada_uma_vez(self):
        JwtSigningKeyService._private_keys.clear()
        with patch(
            "apps.security.services.jwt_keys.JwtKeyEncryptionService.decrypt",
            wraps=__import__(
                "apps.security.services.jwt_key_encryption", fromlist=["JwtKeyEncryptionService"]
            ).JwtKeyEncryptionService.decrypt,
        ) as decrypt:
            self.call()
            self.call()
        self.assertEqual(decrypt.call_count, 1)

    def test_chave_nova_vale_na_hora(self):
        import jwt

        self.call()
        new_key = JwtSigningKeyService.generate()
        self.call()
        sent = self.request_mock.call_args.kwargs["headers"]["Authorization"].split()[1]
        self.assertEqual(jwt.get_unverified_header(sent)["kid"], new_key.kid)
