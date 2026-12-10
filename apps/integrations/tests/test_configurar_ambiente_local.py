"""O script de ambiente local cria tudo e pode rodar de novo."""

import contextlib
import io
import runpy
from pathlib import Path

from django.test import TestCase

from apps.integrations.models import AuthenticationType, Integration, IntegrationOperation
from apps.security.models import JwtSigningKey, Service, ServiceCredential, ServiceTechnicalEndpoint, TechnicalEndpoint
from apps.security.services.service_credentials import ServiceCredentialService

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "configurar_ambiente_local.py"


def run():
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        namespace = runpy.run_path(str(SCRIPT))
    return namespace["TOKENS"], output.getvalue()


class ConfigureLocalEnvironmentTests(TestCase):
    def test_creates_everything_and_can_run_again(self):
        tokens, output = run()

        self.assertEqual(JwtSigningKey.objects.filter(enabled=True).count(), 1)
        self.assertEqual(
            set(Integration.objects.values_list("slug", "authentication_type")),
            {("composition-engine", AuthenticationType.MANIFOLD_JWT), ("scraper", AuthenticationType.MANIFOLD_JWT)},
        )
        self.assertEqual(IntegrationOperation.objects.count(), 7)
        calc = IntegrationOperation.objects.get(slug="calcular-composicao")
        self.assertEqual(
            calc.request_schema["authentication"], {"audience": "composition-engine", "scopes": ["composition:calculate"]}
        )
        read = IntegrationOperation.objects.get(slug="buscar-valores-monetarios")
        self.assertEqual(read.request_schema["authentication"]["audience"], "pricebook-engine")
        self.assertIn("source_file_uf", read.request_schema["query"])
        self.assertTrue(
            TechnicalEndpoint.objects.filter(
                http_method="POST", path="/api/integrations/composition-engine/calcular-composicao/"
            ).exists()
        )

        pricebook = Service.objects.get(slug="pricebook-engine")
        engine = Service.objects.get(slug="composition-engine")
        self.assertEqual(
            list(ServiceTechnicalEndpoint.objects.filter(service=pricebook).values_list("endpoint__path", flat=True)),
            ["/api/integrations/composition-engine/calcular-composicao/"],
        )
        self.assertEqual(ServiceTechnicalEndpoint.objects.filter(service=engine).count(), 4)

        self.assertEqual(set(tokens), {"pricebook-engine", "composition-engine"})
        self.assertEqual(ServiceCredentialService.inspect(tokens["pricebook-engine"]).service, pricebook)
        self.assertIn(f"MANIFOLD_SERVICE_TOKEN={tokens['pricebook-engine']}", output)
        self.assertIn(f"MANIFOLD_API_TOKEN={tokens['composition-engine']}", output)
        self.assertIn("MANIFOLD_JWT_AUDIENCE=pricebook-engine", output)

        tokens_again, output_again = run()
        self.assertEqual(tokens_again, {})
        self.assertIn("mantenha o token atual", output_again)
        self.assertEqual(JwtSigningKey.objects.count(), 1)
        self.assertEqual(IntegrationOperation.objects.count(), 7)
        self.assertEqual(TechnicalEndpoint.objects.count(), 7)
        self.assertEqual(ServiceCredential.objects.count(), 2)
        self.assertEqual(ServiceTechnicalEndpoint.objects.count(), 5)

        from apps.accounts.models import AdminApplication

        self.assertEqual(
            dict(AdminApplication.objects.values_list("slug", "audience")),
            {"pricebook-engine": "pricebook-engine-admin", "budget-engine": "budget-engine-admin"},
        )
