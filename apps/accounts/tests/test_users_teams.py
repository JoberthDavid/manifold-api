"""Usuário comum: grupos e operações, equipes, convite e redefinição de senha."""

from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import Group
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Session, Team, TeamMembership, User
from apps.accounts.services import SessionService
from apps.integrations.environment_setup import EnvironmentUrls, configure
from apps.integrations.models import AuthenticationType, Integration, IntegrationOperation
from apps.security.models import GroupTechnicalEndpoint, TechnicalEndpoint
from apps.security.services import user_access

PASSWORD = "Senha-forte-2026!"


def token_from(body: str) -> str:
    url = next(line for line in body.splitlines() if "token=" in line)
    return parse_qs(urlsplit(url.strip()).query)["token"][0]


class GatewayUserPermissionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        integration = Integration.objects.create(
            name="Budget", slug="budget-engine", base_url="http://budget",
            authentication_type=AuthenticationType.NONE, timeout=10,
        )
        IntegrationOperation.objects.create(
            integration=integration, name="Listar projetos", slug="listar-projetos",
            http_method="GET", path="/projects", request_schema={},
        )
        self.endpoint = TechnicalEndpoint.objects.create(
            name="Listar projetos", http_method="GET", path="/api/integrations/budget-engine/listar-projetos/",
        )
        self.user = User.objects.create_user(email="orc@example.com", password=PASSWORD)
        self.url = "/api/integrations/budget-engine/listar-projetos/"

    def login(self, user):
        _, token = SessionService.create_session(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    @patch("apps.integrations.api.views.IntegrationGateway.execute", return_value={"ok": True})
    def test_usuario_comum_so_pelo_grupo(self, execute):
        self.login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

        group = Group.objects.create(name="Orçamentista")
        GroupTechnicalEndpoint.objects.create(group=group, endpoint=self.endpoint)
        self.user.groups.add(group)
        team = Team.objects.create(name="Equipe A")
        TeamMembership.objects.create(team=team, user=self.user)

        self.assertEqual(self.client.get(self.url).status_code, 200)
        kwargs = execute.call_args.kwargs
        self.assertEqual(kwargs["subject"], f"user:{self.user.pk}")
        self.assertEqual(
            kwargs["claims"],
            {
                "email": "orc@example.com",
                "teams": [team.pk],
                "superuser": False,
                "billing": {"enforced": False},
            },
        )
        self.assertEqual(user_access.allowed_operations(self.user), ["budget-engine/listar-projetos"])

        self.endpoint.enabled = False
        self.endpoint.save()
        self.assertFalse(user_access.can_use(self.user, self.endpoint))

    def test_me_devolve_grupos_equipes_e_permissoes(self):
        group = Group.objects.create(name="Revisor")
        GroupTechnicalEndpoint.objects.create(group=group, endpoint=self.endpoint)
        self.user.groups.add(group)
        self.login(self.user)
        body = self.client.get("/api/auth/me/").json()
        self.assertEqual(body["groups"], ["Revisor"])
        self.assertEqual(body["permissions"], ["budget-engine/listar-projetos"])
        self.assertFalse(body["is_superuser"])


class UserGroupsSyncTests(TestCase):
    def test_sincronizacao_cria_os_grupos_e_preserva_o_que_o_admin_tirou(self):
        configure(EnvironmentUrls.from_env({}), log=lambda line: None)
        orc, rev, cot = (Group.objects.get(name=name) for name in ("Orçamentista", "Revisor", "Cotador"))

        def ops(group):
            return {user_access.operation_key(link.endpoint) for link in GroupTechnicalEndpoint.objects.filter(group=group)}

        self.assertEqual(len(ops(orc)), IntegrationOperation.objects.count())
        self.assertIn("budget-engine/consultar-orcamento", ops(rev))
        self.assertIn("budget-engine/calcular-orcamento", ops(rev))
        self.assertIn("budget-engine/criar-comentario-orcamento", ops(rev))
        self.assertNotIn("budget-engine/responder-comentario-orcamento", ops(rev))
        self.assertNotIn("budget-engine/atualizar-orcamento", ops(rev))
        self.assertIn("budget-engine/criar-cotacao", ops(cot))
        self.assertNotIn("budget-engine/consultar-orcamento", ops(cot))
        self.assertNotIn("budget-engine/vincular-cotacao-orcamento", ops(cot))
        # Cadastro de fornecedores e locais (UC15): Cotador grava, Revisor só lê.
        for slug in ("criar-fornecedor", "atualizar-fornecedor", "desativar-fornecedor",
                     "criar-local", "atualizar-local", "desativar-local", "listar-naturezas"):
            self.assertIn(f"budget-engine/{slug}", ops(cot))
            self.assertIn(f"budget-engine/{slug}", ops(orc))
        self.assertIn("budget-engine/listar-naturezas", ops(rev))
        self.assertIn("budget-engine/consultar-fornecedor", ops(rev))
        self.assertNotIn("budget-engine/criar-local", ops(rev))
        self.assertNotIn("budget-engine/desativar-fornecedor", ops(rev))
        # Mobilização de equipamentos (UC16): Revisor consulta, só o Orçamentista grava.
        self.assertIn("budget-engine/consultar-mobilizacao-orcamento", ops(rev))
        self.assertNotIn("budget-engine/gravar-mobilizacao-orcamento", ops(rev))
        self.assertIn("budget-engine/gravar-mobilizacao-orcamento", ops(orc))
        self.assertNotIn("budget-engine/gravar-mobilizacao-orcamento", ops(cot))
        # FIT (UC9): Revisor consulta, só o Orçamentista grava.
        self.assertIn("budget-engine/consultar-fit-orcamento", ops(rev))
        self.assertNotIn("budget-engine/gravar-fit-orcamento", ops(rev))
        self.assertIn("budget-engine/gravar-fit-orcamento", ops(orc))
        self.assertNotIn("budget-engine/gravar-fit-orcamento", ops(cot))
        # Planos de trabalho e grupos (UC12): Revisor consulta, só o Orçamentista grava.
        for slug in ("listar-planos-trabalho", "consultar-plano-trabalho", "calcular-plano-trabalho",
                     "consultar-cronograma-plano-trabalho"):
            self.assertIn(f"budget-engine/{slug}", ops(rev))
        for slug in ("criar-plano-trabalho", "gravar-medicoes-plano-trabalho", "gravar-cronograma-plano-trabalho",
                     "criar-grupo-servicos"):
            self.assertNotIn(f"budget-engine/{slug}", ops(rev))
            self.assertIn(f"budget-engine/{slug}", ops(orc))
        # Valores de insumo do orçamento (13, passo 1): Revisor consulta, só o Orçamentista grava.
        self.assertIn("budget-engine/listar-valores-insumo", ops(rev))
        for slug in ("criar-valor-insumo", "adotar-cotacao-valor-insumo", "atualizar-valor-insumo",
                     "excluir-valor-insumo"):
            self.assertNotIn(f"budget-engine/{slug}", ops(rev))
            self.assertIn(f"budget-engine/{slug}", ops(orc))
        # Cotações que substituem insumos: Revisor consulta, só o Orçamentista grava.
        self.assertIn("budget-engine/listar-substituicoes-insumo", ops(rev))
        for slug in ("criar-substituicao-insumo", "atualizar-substituicao-insumo", "excluir-substituicao-insumo"):
            self.assertNotIn(f"budget-engine/{slug}", ops(rev))
            self.assertIn(f"budget-engine/{slug}", ops(orc))
        # Estruturas de composição do orçamento (13, passo 2).
        for slug in ("listar-estruturas-composicao", "consultar-estrutura-composicao"):
            self.assertIn(f"budget-engine/{slug}", ops(rev))
        for slug in ("copiar-estrutura-composicao", "gravar-estrutura-composicao", "excluir-estrutura-composicao"):
            self.assertNotIn(f"budget-engine/{slug}", ops(rev))
            self.assertIn(f"budget-engine/{slug}", ops(orc))
        # Finalização (13, passo 3): o Revisor consulta, não finaliza nem reabre.
        for slug in ("consultar-finalizacao-orcamento", "consultar-dados-calculo-orcamento"):
            self.assertIn(f"budget-engine/{slug}", ops(rev))
        for slug in ("finalizar-orcamento", "reabrir-orcamento"):
            self.assertNotIn(f"budget-engine/{slug}", ops(rev))
            self.assertIn(f"budget-engine/{slug}", ops(orc))

        GroupTechnicalEndpoint.objects.filter(group=rev, endpoint__path__endswith="/calcular-orcamento/").delete()
        configure(EnvironmentUrls.from_env({}), log=lambda line: None)
        self.assertNotIn("budget-engine/calcular-orcamento", ops(rev))


@override_settings(ENG_APP_URL="https://app.exemplo.com.br")
class InviteAndPasswordTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        Group.objects.create(name="Orçamentista")

    def test_convite_pelo_admin_e_criacao_da_senha(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("admin:accounts_user_add"),
            {
                "email": "nova@example.com",
                "first_name": "Nova",
                "last_name": "",
                "groups": [Group.objects.get(name="Orçamentista").pk],
                "send_invite": "on",
                "password1": "",
                "password2": "",
            },
        )
        self.assertEqual(response.status_code, 302, response.content.decode()[:2000])
        user = User.objects.get(email="nova@example.com")
        self.assertFalse(user.is_active)
        self.assertFalse(user.has_usable_password())
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Orçamentista"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://app.exemplo.com.br/convite?token=", mail.outbox[0].body)
        token = token_from(mail.outbox[0].body)

        anonymous = APIClient()
        self.assertEqual(anonymous.get("/api/auth/invite/", {"token": token}).json()["email"], "nova@example.com")
        weak = anonymous.post("/api/auth/invite/", {"token": token, "password": "123"}, format="json")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("password", weak.json())

        ok = anonymous.post("/api/auth/invite/", {"token": token, "password": PASSWORD}, format="json")
        self.assertEqual(ok.status_code, 200, ok.content)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password(PASSWORD))
        again = anonymous.post("/api/auth/invite/", {"token": token, "password": PASSWORD}, format="json")
        self.assertEqual(again.status_code, 400)

    def test_redefinicao_de_senha(self):
        user = User.objects.create_user(email="u@example.com", password=PASSWORD)
        SessionService.create_session(user=user)

        unknown = self.client.post("/api/auth/password/reset/", {"email": "ninguem@example.com"}, format="json")
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        self.client.post("/api/auth/password/reset/", {"email": "U@example.com"}, format="json")
        self.assertEqual(len(mail.outbox), 1)
        # Novo pedido logo em seguida: sem segundo e-mail.
        self.client.post("/api/auth/password/reset/", {"email": "u@example.com"}, format="json")
        self.assertEqual(len(mail.outbox), 1)

        token = token_from(mail.outbox[0].body)
        self.assertIn("/redefinir-senha?token=", mail.outbox[0].body)
        response = self.client.post(
            "/api/auth/password/reset/confirm/", {"token": token, "password": "Outra-senha-2026!"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Outra-senha-2026!"))
        self.assertFalse(Session.objects.filter(user=user, revoked_at__isnull=True).exists())
        self.assertEqual(len(mail.outbox), 2)

        bad = self.client.post(
            "/api/auth/password/reset/confirm/", {"token": token, "password": "Outra-senha-2026!"}, format="json"
        )
        self.assertEqual(bad.status_code, 400)


class TeamApiTests(TestCase):
    def setUp(self):
        self.ana = User.objects.create_user(email="ana@example.com", password=PASSWORD)
        self.bia = User.objects.create_user(email="bia@example.com", password=PASSWORD)
        self.caio = User.objects.create_user(email="caio@example.com", password=PASSWORD)
        self.client = APIClient()
        self.client.force_authenticate(self.ana)

    def test_cria_inclui_retira_e_sai(self):
        response = self.client.post(
            "/api/auth/teams/", {"name": "Obras DF", "member_emails": ["BIA@example.com"]}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.content)
        team = response.json()
        self.assertTrue(team["is_admin"])
        self.assertEqual([m["email"] for m in team["members"]], ["ana@example.com", "bia@example.com"])

        missing = self.client.post(
            "/api/auth/teams/", {"name": "X", "member_emails": ["fora@example.com"]}, format="json"
        )
        self.assertEqual(missing.status_code, 400)

        team_id = team["id"]
        added = self.client.post(f"/api/auth/teams/{team_id}/members/", {"email": "caio@example.com"}, format="json")
        self.assertEqual(len(added.json()["members"]), 3)

        bia = APIClient()
        bia.force_authenticate(self.bia)
        self.assertEqual(len(bia.get("/api/auth/teams/").json()), 1)
        # Bia não administra: não inclui nem retira outros.
        self.assertEqual(bia.delete(f"/api/auth/teams/{team_id}/members/{self.caio.pk}/").status_code, 403)
        self.assertEqual(bia.delete(f"/api/auth/teams/{team_id}/members/{self.bia.pk}/").status_code, 200)

        # Ana é a única administradora: não sai sem passar a administração.
        self.assertEqual(self.client.delete(f"/api/auth/teams/{team_id}/members/{self.ana.pk}/").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/auth/teams/{team_id}/").status_code, 204)
        self.assertFalse(Team.objects.exists())

        outsider = APIClient()
        outsider.force_authenticate(self.caio)
        self.assertEqual(outsider.patch(f"/api/auth/teams/{team_id}/", {"name": "Y"}, format="json").status_code, 404)
