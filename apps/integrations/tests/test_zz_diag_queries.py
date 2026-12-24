"""Diagnóstico temporário: consultas do manifold numa chamada repassada."""

from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.integrations.models import AuthenticationType
from apps.integrations.tests.test_api_security import IntegrationApiSecurityTests
from apps.security.services.jwt_keys import JwtSigningKeyService


class DiagQueries(IntegrationApiSecurityTests):
    @patch("apps.integrations.gateway.SESSION.request")
    def test_zz_dump(self, mock_request):
        JwtSigningKeyService.generate()
        self.integration.authentication_type = AuthenticationType.MANIFOLD_JWT
        self.integration.save()
        self.operation.request_schema = {**self.operation.request_schema, "authentication": {"audience": "x", "scopes": ["a"]}}
        self.operation.save()

        response_object = type("R", (), {})()
        response_object.status_code = 200
        response_object.headers = {"Content-Type": "application/json"}
        response_object.content = b"[]"
        response_object.raise_for_status = lambda: None
        response_object.json = lambda: []
        mock_request.return_value = response_object
        self.authenticate()
        self.client.get(self.url, data=self.VGEO_PARAMETERS)  # aquece

        out = []
        for n in range(2):
            with CaptureQueriesContext(connection) as ctx:
                response = self.client.get(self.url, data=self.VGEO_PARAMETERS)
            out.append(f"\n===== chamada {n} -> {response.status_code}, {len(ctx.captured_queries)} consultas")
            for q in ctx.captured_queries:
                out.append("  " + q["sql"][:300])
        raise AssertionError("\n".join(out))
