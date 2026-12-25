import json
from io import StringIO

from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import Session, Team, User
from apps.accounts.services import SessionService
from apps.perf.models import PerfSample


class LoadTestUsersTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(name="Teste de carga")
        Group.objects.create(name="Orçamentista")

    def create(self, *args):
        out, err = StringIO(), StringIO()
        call_command("teste_carga", "criar", "--equipe", "Teste de carga", *args, stdout=out, stderr=err)
        return json.loads(out.getvalue()), err.getvalue()

    def test_cria_usuarios_na_equipe_com_tokens_validos(self):
        data, err = self.create("--usuarios", "3", "--grupo", "Orçamentista", "--horas", "2")
        self.assertEqual(len(data["tokens"]), 3)
        self.assertEqual(data["team_id"], self.team.pk)
        self.assertIn("teste_carga remover", err)

        users = User.objects.filter(email__endswith="@teste-carga.invalid").order_by("email")
        self.assertEqual([user.email for user in users][0], "carga-001@teste-carga.invalid")
        for user in users:
            self.assertTrue(user.is_active)
            self.assertFalse(user.has_usable_password())
            self.assertTrue(user.groups.filter(name="Orçamentista").exists())
            self.assertTrue(self.team.memberships.filter(user=user).exists())
        self.assertIsNotNone(SessionService.authenticate_session(data["tokens"][0]))

    @override_settings(MANIFOLD_SIGNUP_GROUPS=["Orçamentista"])
    def test_rodar_de_novo_reaproveita_os_usuarios(self):
        self.create("--usuarios", "2")
        data, _ = self.create("--usuarios", "2")
        self.assertEqual(User.objects.filter(email__endswith="@teste-carga.invalid").count(), 2)
        self.assertIsNotNone(SessionService.authenticate_session(data["tokens"][1]))

    def test_erros(self):
        with self.assertRaises(CommandError):
            call_command("teste_carga", "criar", "--equipe", "Não existe", "--grupo", "Orçamentista")
        with self.assertRaises(CommandError):
            call_command("teste_carga", "criar", "--equipe", "Teste de carga", "--grupo", "Nenhum")
        with self.assertRaises(CommandError):
            call_command("teste_carga", "criar", "--equipe", "Teste de carga")  # sem grupo

    def test_remover_apaga_so_os_usuarios_do_teste(self):
        real = User.objects.create_user(email="real@example.com", password="Senha-forte-2026!")
        data, _ = self.create("--usuarios", "2", "--grupo", "Orçamentista")
        call_command("teste_carga", "remover", stdout=StringIO())
        self.assertFalse(User.objects.filter(email__endswith="@teste-carga.invalid").exists())
        self.assertTrue(User.objects.filter(pk=real.pk).exists())
        self.assertIsNone(SessionService.authenticate_session(data["tokens"][0]))
        self.assertFalse(Session.objects.filter(user__email__endswith="@teste-carga.invalid").exists())


class UsageProfileTests(TestCase):
    def sample(self, email, operation, seconds, total_ms=100):
        row = PerfSample.objects.create(
            method="GET", path=f"/api/integrations/{operation}/", operation=operation, user_email=email, total_ms=total_ms
        )
        PerfSample.objects.filter(pk=row.pk).update(created_at=self.start + timedelta(seconds=seconds))

    def setUp(self):
        self.start = timezone.now().replace(second=0, microsecond=0) - timedelta(hours=1)

    def test_sem_medicoes(self):
        out = StringIO()
        call_command("perfil_de_uso", stdout=out)
        self.assertIn("Nenhuma medição", out.getvalue())

    def test_perfil(self):
        for index, seconds in enumerate([0, 10, 20, 30]):
            self.sample("ana@example.com", "budget-engine/consultar-orcamento", seconds, total_ms=200 + index)
        self.sample("bia@example.com", "budget-engine/calcular-orcamento", 5, total_ms=1400)
        self.sample("carga-001@teste-carga.invalid", "budget-engine/calcular-orcamento", 6)
        out = StringIO()
        call_command("perfil_de_uso", stdout=out)
        text = out.getvalue()
        self.assertIn("5 chamadas medidas", text)
        self.assertIn("budget-engine/consultar-orcamento", text)
        self.assertIn("usuários distintos no período: 2", text)
        self.assertIn("mediana 10.0", text)
        self.assertIn("mesma janela de 5 min: 2", text)
