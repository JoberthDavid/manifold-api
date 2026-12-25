from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Team, TeamMembership, User
from apps.billing import access, accounts, switch
from apps.billing.models import BillingAccount, BillingSwitch
from apps.security.services import user_access

Status = BillingAccount.Status


def enforce():
    switch.turn_integration(True, "admin@example.com")
    switch.turn_enforcement(True, "admin@example.com")


class AccountCreationTests(TestCase):
    def test_usuario_novo_ganha_conta_pessoal_em_teste(self):
        user = User.objects.create_user(email="a@example.com", password="x")
        account = user.billing_account
        self.assertEqual(account.status, Status.TRIAL)
        self.assertAlmostEqual(
            account.trial_ends_at, timezone.now() + timedelta(days=14), delta=timedelta(minutes=1)
        )

    def test_so_a_primeira_equipe_do_usuario_ganha_teste(self):
        user = User.objects.create_user(email="a@example.com", password="x")
        first = Team.objects.create(name="Primeira", created_by=user)
        second = Team.objects.create(name="Segunda", created_by=user)
        self.assertEqual(first.billing_account.status, Status.TRIAL)
        self.assertIsNotNone(first.billing_account.trial_ends_at)
        self.assertEqual(second.billing_account.status, Status.NONE)
        self.assertIsNone(second.billing_account.trial_ends_at)

    def test_equipe_criada_pelo_admin_sem_dono_ganha_teste(self):
        team = Team.objects.create(name="Sem dono")
        self.assertEqual(team.billing_account.status, Status.TRIAL)

    def test_comando_cria_contas_que_faltam_em_teste_sem_data(self):
        user = User.objects.create_user(email="a@example.com", password="x")
        team = Team.objects.create(name="Equipe")
        BillingAccount.objects.all().delete()
        out = StringIO()
        call_command("criar_contas_cobranca", stdout=out)
        self.assertIn("1 de usuários, 1 de equipes", out.getvalue())
        user.refresh_from_db()
        team.refresh_from_db()
        self.assertEqual(user.billing_account.status, Status.TRIAL)
        self.assertIsNone(user.billing_account.trial_ends_at)
        self.assertIsNone(team.billing_account.trial_ends_at)
        call_command("criar_contas_cobranca", stdout=StringIO())
        self.assertEqual(BillingAccount.objects.count(), 2)


class ValidityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")
        self.account = self.user.billing_account
        self.now = timezone.now()

    def state(self, first=None):
        return switch.State(integration=True, enforcement=True, first_enforced_at=first)

    def test_bloqueio_desligado_tudo_vale(self):
        self.account.status = Status.BLOCKED
        self.assertTrue(access.is_valid(self.account, switch.OFF))
        self.assertTrue(access.is_valid(None, switch.OFF))

    def test_regras_por_situacao(self):
        past, future = self.now - timedelta(days=1), self.now + timedelta(days=1)
        cases = [
            (Status.TRIAL, {"trial_ends_at": future}, True),
            (Status.TRIAL, {"trial_ends_at": past}, False),
            (Status.ACTIVE, {"paid_until": future}, True),
            (Status.ACTIVE, {"paid_until": past}, False),
            (Status.PAST_DUE, {"grace_until": future}, True),
            (Status.PAST_DUE, {"grace_until": past}, False),
            (Status.CANCELED, {"paid_until": future}, True),
            (Status.CANCELED, {"paid_until": past}, False),
            (Status.NONE, {"paid_until": future}, False),
            (Status.BLOCKED, {"paid_until": future}, False),
        ]
        for status, dates, expected in cases:
            account = BillingAccount(status=status, created_at=self.now, **dates)
            with self.subTest(status=status, dates=dates):
                self.assertEqual(access.is_valid(account, self.state(), self.now), expected)

    def test_conta_anterior_a_virada_ganha_teste_a_partir_dela(self):
        self.account.trial_ends_at = self.now - timedelta(days=30)
        first = self.account.created_at + timedelta(days=60)
        end = access.trial_end(self.account, self.state(first))
        self.assertEqual(end, first + timedelta(days=14))

    def test_conta_sem_data_de_teste_conta_da_virada(self):
        self.account.trial_ends_at = None
        first = self.account.created_at + timedelta(seconds=1)
        self.assertEqual(access.trial_end(self.account, self.state(first)), first + timedelta(days=14))
        self.assertIsNone(access.trial_end(self.account, self.state(None)))

    def test_conta_criada_depois_da_virada_usa_a_propria_data(self):
        first = self.account.created_at - timedelta(days=1)
        self.assertEqual(access.trial_end(self.account, self.state(first)), self.account.trial_ends_at)


class SwitchTests(TestCase):
    def test_comeca_desligada(self):
        self.assertEqual(switch.current(), switch.OFF)

    def test_bloqueio_exige_integracao(self):
        with self.assertRaises(switch.SwitchError):
            switch.turn_enforcement(True, "admin@example.com")
        switch.turn_integration(True, "admin@example.com")
        switch.turn_enforcement(True, "admin@example.com")
        self.assertTrue(switch.enforcement_on())
        with self.assertRaises(switch.SwitchError):
            switch.turn_integration(False, "admin@example.com")

    def test_virada_registrada_uma_vez(self):
        enforce()
        first = BillingSwitch.load().first_enforced_at
        self.assertIsNotNone(first)
        switch.turn_enforcement(False, "admin@example.com")
        switch.turn_enforcement(True, "admin@example.com")
        self.assertEqual(BillingSwitch.load().first_enforced_at, first)


class ClaimsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="x")
        self.paid = Team.objects.create(name="Paga", created_by=self.user)
        self.unpaid = Team.objects.create(name="Sem assinatura", created_by=self.user)
        for team in (self.paid, self.unpaid):
            TeamMembership.objects.create(team=team, user=self.user)
        BillingAccount.objects.filter(owner_team=self.paid).update(
            status=Status.ACTIVE, paid_until=timezone.now() + timedelta(days=20)
        )

    def test_desligado_nao_consulta_o_banco(self):
        with self.assertNumQueries(1):  # só a leitura da chave
            self.assertEqual(access.claims(self.user, [self.paid.pk]), {"enforced": False})

    def test_jwt_leva_os_dominios_liberados(self):
        enforce()
        claims = user_access.jwt_claims(self.user)["billing"]
        self.assertTrue(claims["enforced"])
        self.assertTrue(claims["personal"])
        self.assertEqual(claims["teams"], [self.paid.pk])
        self.assertEqual(claims["domains"]["personal"]["status"], "trial")
        self.assertEqual(claims["domains"][str(self.paid.pk)]["status"], "active")
        self.assertEqual(claims["domains"][str(self.unpaid.pk)], {"status": "none", "until": None})

    def test_superusuario_tem_todos_os_dominios(self):
        enforce()
        self.user.is_superuser = True
        self.user.save()
        claims = user_access.jwt_claims(self.user)["billing"]
        self.assertTrue(claims["personal"])
        self.assertEqual(claims["teams"], sorted([self.paid.pk, self.unpaid.pk]))


class AdminSwitchTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(email="admin@example.com", password="x")
        self.client.force_login(self.admin)
        self.url = reverse("admin:billing_billingaccount_switch")

    def test_painel_aparece_na_lista(self):
        response = self.client.get(reverse("admin:billing_billingaccount_changelist"))
        self.assertContains(response, "Chave da cobrança")

    def test_botoes_ligam_e_desligam(self):
        self.client.post(self.url, {"opcao": "integracao", "acao": "ligar"})
        self.client.post(self.url, {"opcao": "bloqueio", "acao": "ligar"})
        row = BillingSwitch.load()
        self.assertTrue(row.integration_enabled and row.enforcement_enabled)
        self.assertEqual(row.changed_by, "admin@example.com")

        response = self.client.post(self.url, {"opcao": "integracao", "acao": "desligar"}, follow=True)
        self.assertContains(response, "Desligue o bloqueio antes")
        self.assertTrue(BillingSwitch.load().integration_enabled)

    def test_get_nao_altera(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)


class AccountsHelpersTests(TestCase):
    def test_get_or_create_nao_duplica(self):
        user = User.objects.create_user(email="a@example.com", password="x")
        self.assertEqual(accounts.create_for_user(user), user.billing_account)
        self.assertEqual(BillingAccount.objects.filter(owner_user=user).count(), 1)


class PendingTrialTests(TestCase):
    def test_usuario_inativo_fica_com_teste_pendente_ate_ativar(self):
        user = User.objects.create_user(email="p@example.com", password=None, is_active=False)
        account = user.billing_account
        self.assertTrue(account.trial_pending)
        state = switch.State(integration=True, enforcement=True, first_enforced_at=None)
        self.assertIsNone(access.trial_end(account, state))
        self.assertFalse(access.is_valid(account, state))

        user.is_active = True
        user.save()
        account.refresh_from_db()
        self.assertFalse(account.trial_pending)
        self.assertTrue(access.is_valid(account, state))

    def test_login_nao_consulta_a_conta(self):
        user = User.objects.create_user(email="p@example.com", password="x")
        user.last_login = timezone.now()
        with self.assertNumQueries(1):
            user.save(update_fields=["last_login"])

    def test_admin_abre_e_fecha_o_cadastro(self):
        admin_user = User.objects.create_superuser(email="admin@example.com", password="x")
        self.client.force_login(admin_user)
        url = reverse("admin:billing_billingaccount_switch")
        self.client.post(url, {"opcao": "cadastro", "acao": "ligar"})
        self.assertTrue(switch.signup_on())
        self.client.post(url, {"opcao": "cadastro", "acao": "desligar"})
        self.assertFalse(switch.signup_on())

    def test_filtro_de_equipes_acima_do_limite(self):
        admin_user = User.objects.create_superuser(email="admin@example.com", password="x")
        team = Team.objects.create(name="Grande")
        for index in range(4):
            member = User.objects.create_user(email=f"m{index}@example.com", password="x")
            TeamMembership.objects.create(team=team, user=member)
        Team.objects.create(name="Pequena")
        self.client.force_login(admin_user)
        response = self.client.get(reverse("admin:billing_billingaccount_changelist") + "?acima_do_limite=sim")
        self.assertContains(response, "equipe Grande")
        self.assertNotContains(response, "equipe Pequena")
