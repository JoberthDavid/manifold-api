"""Comando sincronizar_integracoes (R5): roda no deploy, sem gerar token."""

from io import StringIO

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase

from apps.integrations.models import EnvironmentSettings, EnvironmentSyncRun, IntegrationOperation
from apps.security.models import GroupTechnicalEndpoint, ServiceCredential, TechnicalEndpoint


def run(*args):
    out = StringIO()
    call_command("sincronizar_integracoes", *args, stdout=out)
    return out.getvalue()


class SincronizarIntegracoesTests(TestCase):
    def test_cria_endpoints_sem_token_e_usa_o_dominio(self):
        output = run("--manifold-url", "https://manifold.exemplo.com.br")
        self.assertEqual(IntegrationOperation.objects.count(), 127)
        self.assertTrue(
            TechnicalEndpoint.objects.filter(
                http_method="GET", path="/api/integrations/budget-engine/consultar-finalizacao-orcamento/"
            ).exists()
        )
        self.assertEqual(ServiceCredential.objects.count(), 0)
        self.assertIn("SEM credencial ativa", output)
        self.assertIn("Integrações sincronizadas (https://manifold.exemplo.com.br)", output)
        self.assertNotIn("[operação]", output)
        self.assertEqual(EnvironmentSettings.objects.get().budget_engine_url, "https://budget.exemplo.com.br")
        sync = EnvironmentSyncRun.objects.get()
        self.assertTrue(sync.success)
        self.assertIsNone(sync.user)
        self.assertEqual(sync.new_tokens_for, [])

    def test_enderecos_gravados_valem_mais_que_o_parametro(self):
        EnvironmentSettings.objects.create(
            pk=1,
            manifold_url="https://manifold.a.com",
            pricebook_url="https://pricebook.a.com",
            composition_engine_url="https://composition.a.com",
            budget_engine_url="https://orcamento.a.com",
        )
        run("--manifold-url", "https://manifold.b.com")
        self.assertEqual(EnvironmentSettings.objects.count(), 1)
        self.assertIn("https://orcamento.a.com", EnvironmentSyncRun.objects.get().urls["budget_engine"])

    def test_rodar_de_novo_nao_duplica_nem_devolve_permissao_retirada(self):
        run("--manifold-url", "https://manifold.exemplo.com.br")
        endpoints = TechnicalEndpoint.objects.count()
        revisor = Group.objects.get(name="Revisor")
        retirada = GroupTechnicalEndpoint.objects.filter(group=revisor).first()
        retirada.delete()
        total = GroupTechnicalEndpoint.objects.filter(group=revisor).count()

        run()
        self.assertEqual(TechnicalEndpoint.objects.count(), endpoints)
        self.assertEqual(GroupTechnicalEndpoint.objects.filter(group=revisor).count(), total)

    def test_operacao_nova_entra_no_banco_existente(self):
        run("--manifold-url", "https://manifold.exemplo.com.br")
        # Banco de antes do passo 3: a operação e o endpoint não existiam.
        IntegrationOperation.objects.filter(slug="consultar-finalizacao-orcamento").delete()
        TechnicalEndpoint.objects.filter(path__endswith="/consultar-finalizacao-orcamento/").delete()
        self.assertFalse(
            TechnicalEndpoint.objects.filter(path__endswith="/consultar-finalizacao-orcamento/").exists()
        )
        run()
        self.assertTrue(
            TechnicalEndpoint.objects.filter(path__endswith="/consultar-finalizacao-orcamento/", enabled=True).exists()
        )
        self.assertTrue(
            GroupTechnicalEndpoint.objects.filter(
                group__name="Revisor", endpoint__path__endswith="/consultar-finalizacao-orcamento/"
            ).exists()
        )
