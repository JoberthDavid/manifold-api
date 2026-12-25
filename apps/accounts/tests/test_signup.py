import re
from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import Group
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AuthenticationChallenge, Team, TeamMembership, User
from apps.billing import switch
from apps.billing.models import BillingAccount

PASSWORD = "Senha-forte-2026!"
Status = BillingAccount.Status


def token_from(message) -> str:
    return re.search(r"token=([\w\-]+)", message.body).group(1)


def enforce():
    switch.turn_integration(True, "admin@example.com")
    switch.turn_enforcement(True, "admin@example.com")


class SignupTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        switch.turn_signup(True, "admin@example.com")

    def signup(self, **overrides):
        data = {"email": "nova@example.com", "name": "Nova Pessoa", "accept_terms": True, **overrides}
        return self.client.post("/api/auth/signup/", data, format="json")

    def test_fechado_por_padrao(self):
        switch.turn_signup(False, "admin@example.com")
        self.assertEqual(self.client.get("/api/auth/signup/").json()["open"], False)
        response = self.signup()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "cadastro_fechado")
        self.assertFalse(User.objects.filter(email="nova@example.com").exists())

    def test_valida_campos_e_termos(self):
        response = self.signup(email="x", name="", accept_terms=False)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()), {"email", "name", "accept_terms"})

    @override_settings(MANIFOLD_SIGNUP_GROUPS=["Orçamentista"], MANIFOLD_TERMS_VERSION="v1")
    def test_cadastro_confirmacao_e_teste_na_ativacao(self):
        Group.objects.create(name="Orçamentista")
        response = self.signup(email="Nova@Example.com")
        self.assertEqual(response.status_code, 202)

        user = User.objects.get(email="nova@example.com")
        self.assertFalse(user.is_active)
        self.assertFalse(user.has_usable_password())
        self.assertEqual(user.first_name, "Nova Pessoa")
        self.assertEqual(user.terms_version, "v1")
        self.assertIsNotNone(user.terms_accepted_at)
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Orçamentista"])
        account = user.billing_account
        self.assertTrue(account.trial_pending)
        self.assertIsNone(account.trial_ends_at)

        token = token_from(mail.outbox[-1])
        self.assertIn("/confirmar-email?token=", mail.outbox[-1].body)
        shown = self.client.get("/api/auth/signup/confirm/", {"token": token})
        self.assertEqual(shown.json(), {"email": "nova@example.com", "name": "Nova Pessoa"})

        confirmed = self.client.post("/api/auth/signup/confirm/", {"token": token, "password": PASSWORD}, format="json")
        self.assertEqual(confirmed.status_code, 200, confirmed.content)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password(PASSWORD))
        account.refresh_from_db()
        self.assertFalse(account.trial_pending)
        self.assertAlmostEqual(
            account.trial_ends_at, timezone.now() + timedelta(days=14), delta=timedelta(minutes=1)
        )
        again = self.client.post("/api/auth/signup/confirm/", {"token": token, "password": PASSWORD}, format="json")
        self.assertEqual(again.status_code, 400)

    def test_resposta_igual_para_email_ja_cadastrado(self):
        User.objects.create_user(email="nova@example.com", password=PASSWORD)
        first = self.signup()
        second = self.signup()
        new = self.signup(email="outra@example.com")
        self.assertEqual(first.status_code, 202)
        self.assertEqual(first.json(), new.json())
        self.assertEqual(second.status_code, 202)
        # Um aviso de "você já tem conta" (o segundo cai na espera de 2 minutos).
        subjects = [message.subject for message in mail.outbox if message.to == ["nova@example.com"]]
        self.assertEqual(subjects, ["Você já tem conta — Orçamento Infra"])

    def test_reenvio_respeita_a_espera_e_nao_troca_os_dados(self):
        self.signup()
        self.signup(name="Outro Nome")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(User.objects.get(email="nova@example.com").first_name, "Nova Pessoa")

        AuthenticationChallenge.objects.update(created_at=timezone.now() - timedelta(minutes=5))
        self.signup()
        self.assertEqual(len(mail.outbox), 2)

    def test_conta_desativada_pelo_admin_nao_recebe_link(self):
        user = User.objects.create_user(email="nova@example.com", password=PASSWORD)
        user.is_active = False
        user.save()
        self.assertEqual(self.signup().status_code, 202)
        self.assertEqual(len(mail.outbox), 0)

    def test_limpeza_apaga_so_cadastro_nao_confirmado_antigo(self):
        self.signup(email="velho@example.com")
        self.signup(email="recente@example.com")
        old = User.objects.get(email="velho@example.com")
        AuthenticationChallenge.objects.filter(user=old).update(created_at=timezone.now() - timedelta(days=8))
        invited = User.objects.create_user(email="convidado@example.com", password=None, is_active=False)

        out = StringIO()
        call_command("limpar_cadastros_pendentes", "--simular", stdout=out)
        self.assertIn("Seriam apagados 1", out.getvalue())
        self.assertTrue(User.objects.filter(pk=old.pk).exists())

        call_command("limpar_cadastros_pendentes", stdout=StringIO())
        self.assertFalse(User.objects.filter(pk=old.pk).exists())
        self.assertTrue(User.objects.filter(email="recente@example.com").exists())
        self.assertTrue(User.objects.filter(pk=invited.pk).exists())


class TeamInviteTests(TestCase):
    def setUp(self):
        self.ana = User.objects.create_user(email="ana@example.com", password=PASSWORD)
        self.client = APIClient()
        self.client.force_authenticate(self.ana)
        response = self.client.post("/api/auth/teams/", {"name": "Obras"}, format="json")
        self.team_id = response.json()["id"]
        self.url = f"/api/auth/teams/{self.team_id}/members/"

    def test_convida_quem_nao_tem_conta_sem_teste_pessoal(self):
        response = self.client.post(self.url, {"email": "novo@example.com"}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        member = next(m for m in response.json()["members"] if m["email"] == "novo@example.com")
        self.assertTrue(member["pending"])

        user = User.objects.get(email="novo@example.com")
        self.assertFalse(user.is_active)
        self.assertEqual(user.billing_account.status, Status.NONE)
        self.assertIn("equipe Obras", mail.outbox[-1].body)

        token = token_from(mail.outbox[-1])
        accepted = self.client.post("/api/auth/invite/", {"token": token, "password": PASSWORD}, format="json")
        self.assertEqual(accepted.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(user.billing_account.status, Status.NONE)
        self.assertTrue(TeamMembership.objects.filter(team_id=self.team_id, user=user).exists())

    def test_convite_pendente_e_reenviado(self):
        self.client.post(self.url, {"email": "novo@example.com"}, format="json")
        self.client.post(self.url, {"email": "novo@example.com"}, format="json")
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(TeamMembership.objects.filter(team_id=self.team_id).count(), 2)

    def test_conta_desativada_nao_e_convidada(self):
        user = User.objects.create_user(email="velho@example.com", password=PASSWORD)
        User.objects.filter(pk=user.pk).update(is_active=False, last_login=timezone.now())
        response = self.client.post(self.url, {"email": "velho@example.com"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("desativada", response.json()["email"][0])

    @override_settings(MANIFOLD_TEAM_INVITES_PER_DAY=2)
    def test_limite_diario_de_convites(self):
        for index in range(2):
            self.assertEqual(self.client.post(self.url, {"email": f"p{index}@example.com"}, format="json").status_code, 201)
        response = self.client.post(self.url, {"email": "p9@example.com"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("convites por dia", response.json()["email"][0])


class MemberLimitTests(TestCase):
    def setUp(self):
        self.ana = User.objects.create_user(email="ana@example.com", password=PASSWORD)
        self.others = [User.objects.create_user(email=f"m{i}@example.com", password=PASSWORD) for i in range(4)]
        self.client = APIClient()
        self.client.force_authenticate(self.ana)

    def test_sem_bloqueio_nao_ha_limite(self):
        emails = [user.email for user in self.others]
        response = self.client.post("/api/auth/teams/", {"name": "Grande", "member_emails": emails}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["member_limit"])

    def test_limite_de_3_com_bloqueio_ligado(self):
        enforce()
        emails = [user.email for user in self.others[:3]]
        too_many = self.client.post("/api/auth/teams/", {"name": "Grande", "member_emails": emails}, format="json")
        self.assertEqual(too_many.status_code, 400)
        self.assertEqual(too_many.json()["code"], "limite_de_membros")

        team = self.client.post(
            "/api/auth/teams/", {"name": "Pequena", "member_emails": emails[:2]}, format="json"
        ).json()
        self.assertEqual(team["member_limit"], 3)
        url = f"/api/auth/teams/{team['id']}/members/"
        full = self.client.post(url, {"email": self.others[3].email}, format="json")
        self.assertEqual(full.status_code, 400)
        self.assertEqual(full.json()["limit"], 3)
        invite = self.client.post(url, {"email": "novo@example.com"}, format="json")
        self.assertEqual(invite.status_code, 400)
        self.assertFalse(User.objects.filter(email="novo@example.com").exists())

        # Quem já é membro pode mudar de papel mesmo com a equipe cheia.
        again = self.client.post(url, {"email": self.others[0].email, "is_admin": True}, format="json")
        self.assertEqual(again.status_code, 201)

    def test_superusuario_sem_limite(self):
        enforce()
        self.ana.is_superuser = True
        self.ana.save()
        emails = [user.email for user in self.others]
        response = self.client.post("/api/auth/teams/", {"name": "Grande", "member_emails": emails}, format="json")
        self.assertEqual(response.status_code, 201)

    def test_equipe_acima_do_limite_na_virada_nao_perde_membros(self):
        team = Team.objects.create(name="Antiga", created_by=self.ana)
        for user in [self.ana, *self.others]:
            TeamMembership.objects.create(team=team, user=user)
        enforce()
        self.assertEqual(team.memberships.count(), 5)
        response = self.client.post(f"/api/auth/teams/{team.pk}/members/", {"email": "x@example.com"}, format="json")
        self.assertEqual(response.status_code, 403)  # Ana não administra esta equipe (criada direto no banco)
        TeamMembership.objects.filter(team=team, user=self.ana).update(is_admin=True)
        response = self.client.post(f"/api/auth/teams/{team.pk}/members/", {"email": "x@example.com"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(team.memberships.count(), 5)
