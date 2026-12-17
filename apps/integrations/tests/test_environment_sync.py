"""Ambiente no admin: endereços gravados e o botão Sincronizar integrações."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.integrations.environment_setup import EnvironmentUrls
from apps.integrations.models import EnvironmentSettings, EnvironmentSyncRun, Integration, IntegrationOperation
from apps.security.models import ServiceCredential

HOST = "manifold.exemplo.com.br"


class EnvironmentUrlsTests(SimpleTestCase):
    def test_enderecos_a_partir_do_manifold(self):
        urls = EnvironmentUrls.from_manifold_url("https://manifold.exemplo.com.br/")
        self.assertEqual(
            (urls.manifold, urls.pricebook, urls.composition_engine, urls.budget_engine),
            (
                "https://manifold.exemplo.com.br",
                "https://pricebook.exemplo.com.br",
                "https://composition.exemplo.com.br",
                "https://budget.exemplo.com.br",
            ),
        )
        # Fora do padrão manifold.<domínio>: endereços locais.
        self.assertEqual(EnvironmentUrls.from_manifold_url("http://127.0.0.1:8000/").pricebook, "http://127.0.0.1:8003")

    def test_variaveis_de_ambiente_e_barra_no_fim(self):
        urls = EnvironmentUrls.from_env({"CONFIG_BUDGET_ENGINE_URL": "https://budget.x.com/ "})
        self.assertEqual(urls.budget_engine, "https://budget.x.com")
        self.assertEqual(urls.manifold, "http://127.0.0.1:8000")


@override_settings(ALLOWED_HOSTS=[HOST])
class EnvironmentAdminTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(email="admin@example.com", password="x-password-123")
        self.client.force_login(self.user)

    def get(self, url):
        return self.client.get(url, HTTP_HOST=HOST, secure=True)

    def post(self, url):
        return self.client.post(url, HTTP_HOST=HOST, secure=True)

    def test_primeiro_acesso_cria_os_enderecos_pelo_dominio(self):
        response = self.get(reverse("admin:integrations_environmentsettings_changelist"))
        self.assertRedirects(
            response, reverse("admin:integrations_environmentsettings_change", args=[1]), fetch_redirect_response=False
        )
        environment = EnvironmentSettings.objects.get()
        self.assertEqual(environment.budget_engine_url, "https://budget.exemplo.com.br")
        page = self.get(reverse("admin:integrations_environmentsettings_change", args=[1])).content.decode()
        self.assertIn("Sincronizar integrações", page)

    def test_sincroniza_mostra_tokens_uma_vez_e_nao_grava(self):
        url = reverse("admin:integrations_environmentsettings_sync")
        confirm = self.get(url)
        self.assertContains(confirm, "https://pricebook.exemplo.com.br")
        self.assertEqual(Integration.objects.count(), 0)

        response = self.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        page = response.content.decode()
        self.assertEqual(Integration.objects.get(slug="budget-engine").base_url, "https://budget.exemplo.com.br")
        self.assertEqual(IntegrationOperation.objects.count(), 75)
        self.assertEqual(ServiceCredential.objects.filter(enabled=True).count(), 3)
        self.assertIn("MANIFOLD_API_BASE_URL=https://manifold.exemplo.com.br", page)
        self.assertIn("MANIFOLD_API_TOKEN=", page)

        run = EnvironmentSyncRun.objects.get()
        self.assertTrue(run.success)
        self.assertEqual(run.user, self.user)
        self.assertEqual(run.new_tokens_for, ["budget-engine", "composition-engine", "pricebook-engine"])
        self.assertIn("[integração] budget-engine", run.log)
        self.assertNotIn("MANIFOLD_API_TOKEN=", run.log)

        # De novo: nada de token novo.
        again = self.post(url).content.decode()
        self.assertIn("Nenhum token novo", again)
        self.assertNotIn("MANIFOLD_API_TOKEN=", again.replace("# MANIFOLD_API_TOKEN:", ""))
        self.assertEqual(EnvironmentSyncRun.objects.first().new_tokens_for, [])
        self.assertEqual(ServiceCredential.objects.filter(enabled=True).count(), 3)

    def test_endereco_alterado_no_admin_vale_na_proxima_sincronizacao(self):
        self.get(reverse("admin:integrations_environmentsettings_changelist"))
        environment = EnvironmentSettings.objects.get()
        environment.budget_engine_url = "https://orcamento.outro.com.br/"
        environment.save()
        self.post(reverse("admin:integrations_environmentsettings_sync"))
        self.assertEqual(Integration.objects.get(slug="budget-engine").base_url, "https://orcamento.outro.com.br")

    def test_falha_nao_altera_nada_e_fica_registrada(self):
        with patch("apps.integrations.services.environment_sync.configure", side_effect=RuntimeError("quebrou")):
            response = self.post(reverse("admin:integrations_environmentsettings_sync"))
        self.assertContains(response, "quebrou")
        run = EnvironmentSyncRun.objects.get()
        self.assertFalse(run.success)
        self.assertEqual(run.error, "RuntimeError: quebrou")

    def test_so_superusuario(self):
        staff = get_user_model().objects.create_user(email="staff@example.com", password="x-password-123")
        staff.is_staff = True
        staff.save()
        self.client.force_login(staff)
        response = self.post(reverse("admin:integrations_environmentsettings_sync"))
        self.assertIn(response.status_code, (302, 403))
        self.assertEqual(EnvironmentSyncRun.objects.count(), 0)
