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
            {
                ("composition-engine", AuthenticationType.MANIFOLD_JWT),
                ("pricebook-engine", AuthenticationType.MANIFOLD_JWT),
                ("budget-engine", AuthenticationType.MANIFOLD_JWT),
            },
        )
        self.assertEqual(IntegrationOperation.objects.count(), 156)
        bdi = IntegrationOperation.objects.get(slug="atualizar-bdi")
        self.assertEqual(bdi.integration.slug, "budget-engine")
        self.assertEqual((bdi.http_method, bdi.path), ("PUT", "/bdi/{bdi_id}"))
        self.assertEqual(bdi.request_schema["authentication"], {"audience": "budget-engine", "scopes": ["bdi:update"]})
        self.assertEqual(bdi.request_schema["path"], {"bdi_id": "bdi_id"})
        self.assertTrue(
            TechnicalEndpoint.objects.filter(
                http_method="GET", path="/api/integrations/pricebook-engine/buscar-itens/"
            ).exists()
        )
        budget = IntegrationOperation.objects.get(slug="criar-orcamento")
        self.assertEqual((budget.http_method, budget.path), ("POST", "/projects/{project_id}/budgets"))
        self.assertEqual(budget.request_schema["path"], {"project_id": "project_id"})
        self.assertIn("domains", budget.request_schema["body"])
        self.assertTrue(budget.request_schema["forward_client_errors"])
        # Nas demais integrações, erros do destino continuam virando 502.
        calc_schema = IntegrationOperation.objects.get(slug="calcular-composicao").request_schema
        self.assertNotIn("forward_client_errors", calc_schema)
        link = IntegrationOperation.objects.get(slug="vincular-bdi-orcamento")
        self.assertEqual((link.http_method, link.path), ("POST", "/budgets/{budget_id}/bdis"))
        self.assertEqual(link.request_schema["body"], {"bdi_id": "bdi_id"})
        self.assertEqual(link.request_schema["authentication"]["scopes"], ["budgets:budgets:update"])
        header = IntegrationOperation.objects.get(slug="buscar-composicoes")
        self.assertEqual(
            header.request_schema["query"],
            {"generic_item__code__in": "generic_item__code__in", "data_base": "data_base"},
        )
        items = IntegrationOperation.objects.get(slug="buscar-itens")
        self.assertIn("search", items.request_schema["query"])
        update = IntegrationOperation.objects.get(slug="atualizar-composicao-orcamento")
        self.assertEqual(update.path, "/budget-compositions/{budget_composition_id}")
        self.assertEqual(update.request_schema["path"], {"budget_composition_id": "budget_composition_id"})
        self.assertIn("composition_id", update.request_schema["body"])
        self.assertIn("unit", update.request_schema["body"])
        create = IntegrationOperation.objects.get(slug="adicionar-composicao")
        self.assertIn("unit", create.request_schema["body"])
        ner_link = IntegrationOperation.objects.get(slug="vincular-ner-orcamento")
        self.assertEqual((ner_link.http_method, ner_link.path), ("PUT", "/budgets/{budget_id}/ner"))
        self.assertEqual(ner_link.request_schema["body"], {"calculation_id": "calculation_id"})
        self.assertEqual(ner_link.request_schema["authentication"]["scopes"], ["budgets:budgets:update"])
        abc = IntegrationOperation.objects.get(slug="curva-abc-composicoes")
        self.assertEqual((abc.http_method, abc.path), ("GET", "/budgets/{budget_id}/abc/compositions"))
        self.assertEqual(abc.request_schema["query"], {"a_limit": "a_limit", "b_limit": "b_limit"})
        self.assertEqual(abc.request_schema["authentication"]["scopes"], ["budgets:budgets:read"])
        inputs_abc = IntegrationOperation.objects.get(slug="curva-abc-insumos")
        self.assertEqual((inputs_abc.http_method, inputs_abc.path), ("GET", "/budgets/{budget_id}/abc/inputs"))
        self.assertEqual(set(inputs_abc.request_schema["query"]), {"group", "a_limit", "b_limit", "refresh"})
        valued = IntegrationOperation.objects.get(slug="valorizar-insumos-composicao")
        self.assertEqual((valued.http_method, valued.path), ("POST", "/compositions/{composition_code}/inputs"))
        self.assertEqual(valued.integration.slug, "composition-engine")
        index_values = IntegrationOperation.objects.get(slug="buscar-valores-indices")
        self.assertEqual(index_values.path, "/indices-reajustamento-valores/")
        self.assertIn("month__in", index_values.request_schema["query"])
        self.assertEqual(index_values.request_schema["authentication"]["scopes"], ["indices:read"])
        quotations = IntegrationOperation.objects.get(slug="listar-cotacoes")
        self.assertEqual((quotations.http_method, quotations.path), ("GET", "/quotations"))
        self.assertIn("compare_data_base", quotations.request_schema["query"])
        self.assertEqual(quotations.request_schema["authentication"]["scopes"], ["quotations:quotations:read"])
        create_quotation = IntegrationOperation.objects.get(slug="criar-cotacao")
        self.assertEqual(
            set(create_quotation.request_schema["body"]),
            {
                "supplier_location_id", "material_code", "quoted_at", "valid_until", "unit_price", "unit",
                "status", "source_document", "notes", "adjustment_index_id", "unit_conversion_factor",
            },
        )  # fmt: skip
        masses = IntegrationOperation.objects.get(slug="buscar-massas-unitarias")
        self.assertEqual((masses.http_method, masses.path), ("GET", "/massas-unitarias/"))
        self.assertEqual(set(masses.request_schema["query"]), {"code__in", "data_base"})
        self.assertEqual(masses.request_schema["authentication"]["scopes"], ["sicro:read"])
        update_quotation = IntegrationOperation.objects.get(slug="atualizar-cotacao")
        self.assertIn("unit_conversion_factor", update_quotation.request_schema["body"])
        link = IntegrationOperation.objects.get(slug="vincular-cotacao-orcamento")
        self.assertEqual((link.http_method, link.path), ("POST", "/budgets/{budget_id}/quotations"))
        self.assertEqual(link.request_schema["authentication"]["scopes"], ["budgets:budgets:update"])
        unlink = IntegrationOperation.objects.get(slug="desvincular-cotacao-orcamento")
        self.assertEqual(unlink.path, "/budgets/{budget_id}/quotations/{link_id}")
        freight = IntegrationOperation.objects.get(slug="atualizar-frete-cotacao-orcamento")
        self.assertEqual((freight.http_method, freight.path), ("PATCH", "/budgets/{budget_id}/quotations/{link_id}"))
        self.assertEqual(set(freight.request_schema["body"]), {"destination", "km"})
        own_price = IntegrationOperation.objects.get(slug="gravar-preco-item-proprio")
        self.assertEqual(
            (own_price.http_method, own_price.path),
            ("PUT", "/projects/{project_id}/own-item-prices/{own_item_id}"),
        )
        self.assertIn("productive_value", own_price.request_schema["body"])
        create_own = IntegrationOperation.objects.get(slug="criar-item-proprio")
        self.assertEqual(create_own.request_schema["authentication"]["scopes"], ["budgets:budgets:update"])
        asphalt = IntegrationOperation.objects.get(slug="atualizar-materiais-asfalticos")
        self.assertTrue(
            {"destination_latitude", "destination_longitude", "route_factor", "index_cap_id", "index_transport_id",
             "pis_percent", "cofins_percent", "destination_uf", "icms_regime"}
            <= set(asphalt.request_schema["body"])
        )
        self.assertNotIn("transport_pv", asphalt.request_schema["body"])
        # Instalação de canteiro: a tela usa as três operações.
        canteiro = IntegrationOperation.objects.get(slug="atualizar-canteiro")
        self.assertEqual((canteiro.http_method, canteiro.path), ("PUT", "/budgets/{budget_id}/canteiro"))
        self.assertEqual(
            set(canteiro.request_schema["body"]),
            {"manual_segment_length_km", "installations", "cmcc", "cmcc_source", "container_life_months", "manual_cp",
             "site_latitude", "site_longitude"},
        )
        composition = IntegrationOperation.objects.get(slug="criar-composicao-canteiro")
        self.assertEqual(
            (composition.http_method, composition.request_schema["authentication"]["scopes"]),
            ("POST", ["budgets:budgets:update"]),
        )
        self.assertTrue(IntegrationOperation.objects.filter(slug="consultar-canteiro").exists())
        # Administração local: a tela usa as quatro operações.
        for slug, method, suffix, scope in (
            ("consultar-administracao-local", "GET", "", "read"),
            ("atualizar-administracao-local", "PUT", "", "update"),
            ("estimar-mao-de-obra-administracao-local", "POST", "/workforce", "update"),
            ("criar-composicao-administracao-local", "POST", "/composition", "update"),
        ):
            operation = IntegrationOperation.objects.get(slug=slug)
            self.assertEqual(
                (operation.http_method, operation.path),
                (method, f"/budgets/{{budget_id}}/local-administration{suffix}"),
            )
            self.assertEqual(
                operation.request_schema["authentication"]["scopes"], [f"budgets:budgets:{scope}"]
            )
        self.assertEqual(
            IntegrationOperation.objects.get(slug="consultar-mapa-canteiro").path, "/budgets/{budget_id}/site-map"
        )
        catalog = IntegrationOperation.objects.get(slug="listar-instalacoes-canteiro")
        self.assertEqual(catalog.request_schema["authentication"]["scopes"], ["sicro:read"])
        self.assertEqual(freight.request_schema["authentication"]["scopes"], ["budgets:budgets:update"])
        schedule = IntegrationOperation.objects.get(slug="atualizar-cronograma")
        self.assertEqual((schedule.http_method, schedule.path), ("PUT", "/budgets/{budget_id}/schedule"))
        self.assertEqual(
            set(schedule.request_schema["body"]),
            {"duration_months", "start_month", "distributions"},
        )
        self.assertEqual(schedule.request_schema["authentication"]["scopes"], ["budgets:budgets:update"])
        self.assertTrue(IntegrationOperation.objects.filter(slug="consultar-cronograma").exists())
        self.assertTrue(IntegrationOperation.objects.filter(slug="excluir-cronograma").exists())
        factors = IntegrationOperation.objects.get(slug="fatores-transporte-composicao")
        self.assertEqual(
            (factors.integration.slug, factors.http_method, factors.path),
            ("composition-engine", "GET", "/compositions/{composition_code}/transports"),
        )
        self.assertEqual(factors.request_schema["authentication"]["scopes"], ["composition:explosion"])
        with_structures = IntegrationOperation.objects.get(slug="fatores-transporte-composicao-orcamento")
        self.assertEqual(
            (with_structures.http_method, with_structures.path),
            ("POST", "/compositions/{composition_code}/transports"),
        )
        self.assertEqual(with_structures.request_schema["body"], {"compositions": "compositions"})
        report = IntegrationOperation.objects.get(slug="consultar-transportes-orcamento")
        self.assertEqual((report.http_method, report.path), ("GET", "/budgets/{budget_id}/transports"))
        self.assertEqual(report.request_schema["query"], {"refresh": "refresh"})
        mode = IntegrationOperation.objects.get(slug="atualizar-modo-transporte")
        self.assertEqual((mode.http_method, mode.request_schema["body"]), ("PATCH", {"mode": "mode"}))
        routes = IntegrationOperation.objects.get(slug="gravar-rotas-transporte")
        self.assertEqual((routes.http_method, routes.path), ("PUT", "/budgets/{budget_id}/transports/routes"))
        self.assertEqual(routes.request_schema["authentication"]["scopes"], ["budgets:budgets:update"])
        generate = IntegrationOperation.objects.get(slug="gerar-servicos-transporte")
        self.assertEqual((generate.http_method, generate.path), ("POST", "/budgets/{budget_id}/transports/services"))
        bdi_calc = IntegrationOperation.objects.get(slug="calcular-bdi")
        self.assertEqual((bdi_calc.http_method, bdi_calc.path), ("POST", "/bdi/calculate"))
        self.assertEqual(bdi_calc.request_schema["authentication"]["scopes"], ["bdi:read"])
        method = IntegrationOperation.objects.get(slug="criar-metodo-bdi")
        self.assertEqual((method.http_method, method.path), ("POST", "/bdi/methods"))
        self.assertEqual(method.request_schema["body"], {"method": "method"})
        self.assertEqual(method.request_schema["authentication"]["scopes"], ["bdi:create"])
        project = IntegrationOperation.objects.get(slug="atualizar-projeto")
        self.assertEqual(project.request_schema["authentication"]["scopes"], ["budgets:projects:update"])
        calc = IntegrationOperation.objects.get(slug="calcular-composicao")
        self.assertEqual(
            calc.request_schema["authentication"], {"audience": "composition-engine", "scopes": ["composition:calculate"]}
        )
        read = IntegrationOperation.objects.get(slug="buscar-valores-monetarios")
        self.assertEqual(read.request_schema["authentication"]["audience"], "pricebook-engine")
        self.assertIn("source_file_uf", read.request_schema["query"])
        self.assertIn("search", read.request_schema["query"])
        files = IntegrationOperation.objects.get(slug="listar-arquivos-base")
        self.assertEqual((files.http_method, files.path), ("GET", "/arquivos-base/"))
        self.assertIn("type_file", files.request_schema["query"])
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
        budget = Service.objects.get(slug="budget-engine")
        self.assertEqual(
            sorted(ServiceTechnicalEndpoint.objects.filter(service=budget).values_list("endpoint__path", flat=True)),
            [
                "/api/integrations/composition-engine/calcular-composicao/",
                "/api/integrations/composition-engine/calcular-composicoes-lote/",
                "/api/integrations/composition-engine/calcular-detalhe-composicao/",
                "/api/integrations/composition-engine/fatores-transporte-composicao-orcamento/",
                "/api/integrations/composition-engine/fatores-transporte-composicao/",
                "/api/integrations/composition-engine/valorizar-insumos-composicao/",
                "/api/integrations/composition-engine/valorizar-insumos-composicoes-lote/",
                "/api/integrations/pricebook-engine/buscar-aliquotas-icms-interestaduais/",
                "/api/integrations/pricebook-engine/buscar-aliquotas-icms/",
                "/api/integrations/pricebook-engine/buscar-composicoes/",
                "/api/integrations/pricebook-engine/buscar-itens/",
                "/api/integrations/pricebook-engine/buscar-massas-unitarias/",
                "/api/integrations/pricebook-engine/buscar-materiais-asfalticos-sicro/",
                "/api/integrations/pricebook-engine/buscar-origens-asfalticas/",
                "/api/integrations/pricebook-engine/buscar-precos-asfalticos-anp/",
                "/api/integrations/pricebook-engine/buscar-produtos-asfalticos-anp/",
                "/api/integrations/pricebook-engine/buscar-valores-indices/",
                "/api/integrations/pricebook-engine/buscar-valores-monetarios/",
                "/api/integrations/pricebook-engine/listar-estacoes-pluviometricas/",
                "/api/integrations/pricebook-engine/listar-indices-reajustamento/",
                "/api/integrations/pricebook-engine/listar-instalacoes-canteiro/",
            ],
        )
        stations = IntegrationOperation.objects.get(slug="listar-estacoes-pluviometricas")
        self.assertEqual(
            (stations.integration.slug, stations.path), ("pricebook-engine", "/estacoes-pluviometricas/")
        )
        self.assertEqual(stations.request_schema["authentication"]["scopes"], ["ner:read"])
        self.assertIn("code__in", stations.request_schema["query"])
        icms = IntegrationOperation.objects.get(slug="buscar-aliquotas-icms")
        self.assertEqual(icms.request_schema["authentication"]["scopes"], ["anp:read"])
        graph = IntegrationOperation.objects.get(slug="buscar-aliquotas-icms-interestaduais")
        self.assertEqual((graph.path, graph.request_schema["authentication"]["scopes"]),
                         ("/aliquotas-icms-interestaduais/", ["anp:read"]))
        self.assertIn("destination_uf", graph.request_schema["query"])
        origins = IntegrationOperation.objects.get(slug="buscar-origens-asfalticas")
        self.assertEqual((origins.path, origins.request_schema["authentication"]["scopes"]),
                         ("/origens-asfalticas/", ["anp:read"]))

        self.assertEqual(set(tokens), {"pricebook-engine", "composition-engine", "budget-engine"})
        self.assertEqual(ServiceCredentialService.inspect(tokens["budget-engine"]).service, budget)
        self.assertIn(f"MANIFOLD_API_TOKEN={tokens['budget-engine']}", output)
        self.assertIn("MANIFOLD_JWT_AUDIENCE=budget-engine", output)
        self.assertEqual(ServiceCredentialService.inspect(tokens["pricebook-engine"]).service, pricebook)
        self.assertIn(f"MANIFOLD_SERVICE_TOKEN={tokens['pricebook-engine']}", output)
        self.assertIn(f"MANIFOLD_API_TOKEN={tokens['composition-engine']}", output)
        self.assertIn("MANIFOLD_JWT_AUDIENCE=pricebook-engine", output)

        tokens_again, output_again = run()
        self.assertEqual(tokens_again, {})
        self.assertIn("mantenha o token atual", output_again)
        self.assertEqual(JwtSigningKey.objects.count(), 1)
        self.assertEqual(IntegrationOperation.objects.count(), 156)
        self.assertEqual(TechnicalEndpoint.objects.count(), 156)
        self.assertEqual(ServiceCredential.objects.count(), 3)
        self.assertEqual(ServiceTechnicalEndpoint.objects.count(), 26)


class RetiredOperationTests(TestCase):
    def test_station_listing_left_the_budget_engine(self):
        from apps.integrations.models import AuthenticationType, HttpMethod, Integration
        from apps.integrations.services import technical_endpoints

        budget = Integration.objects.create(
            slug="budget-engine",
            name="Budget Engine",
            base_url="http://127.0.0.1:8002",
            authentication_type=AuthenticationType.MANIFOLD_JWT,
        )
        old = IntegrationOperation.objects.create(
            integration=budget,
            slug="listar-estacoes-pluviometricas",
            name="Listar estações pluviométricas",
            http_method=HttpMethod.GET,
            path="/ner/stations",
            request_schema={},
        )
        technical_endpoints.sync(old)

        run()

        old.refresh_from_db()
        self.assertFalse(old.enabled)
        self.assertFalse(technical_endpoints.endpoint_for(old).enabled)
        self.assertTrue(
            IntegrationOperation.objects.get(
                integration__slug="pricebook-engine", slug="listar-estacoes-pluviometricas"
            ).enabled
        )


class RenameOldScraperIntegrationTests(TestCase):
    def test_old_scraper_integration_is_renamed_with_its_authorizations(self):
        from apps.integrations.models import HttpMethod
        from apps.integrations.services import technical_endpoints

        old = Integration.objects.create(name="Scraper", slug="scraper", base_url="http://127.0.0.1:8003")
        operation = IntegrationOperation.objects.create(
            integration=old, name="Buscar composições", slug="buscar-composicoes",
            http_method=HttpMethod.GET, path="/composicoes/",
        )  # fmt: skip
        endpoint, _ = technical_endpoints.sync(operation)
        engine = Service.objects.create(name="Composition Engine", slug="composition-engine")
        ServiceTechnicalEndpoint.objects.create(service=engine, endpoint=endpoint)

        run()

        self.assertFalse(Integration.objects.filter(slug="scraper").exists())
        self.assertEqual(Integration.objects.get(pk=old.pk).slug, "pricebook-engine")
        self.assertFalse(TechnicalEndpoint.objects.filter(path__contains="/scraper/").exists())
        endpoint.refresh_from_db()
        self.assertEqual(endpoint.path, "/api/integrations/pricebook-engine/buscar-composicoes/")
        self.assertTrue(ServiceTechnicalEndpoint.objects.filter(service=engine, endpoint=endpoint).exists())
        self.assertEqual(ServiceTechnicalEndpoint.objects.filter(service=engine).count(), 4)
