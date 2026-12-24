import time
from io import StringIO
from unittest.mock import patch

import requests
from django.core.management import call_command
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

from apps.accounts.models import User
from apps.integrations.models import AuthenticationType, HttpMethod, Integration, IntegrationOperation
from apps.perf import switch, timing
from apps.perf.middleware import ManifoldPerfMiddleware, operation_name
from apps.perf.models import PerfSample
from apps.perf.summary import summarize


def fake_engine_response(request, **kwargs):
    """Resposta de um motor que também mede (Server-Timing)."""
    time.sleep(0.03)
    response = requests.Response()
    response.status_code = 200
    response._content = b"{}"
    response.headers["Content-Type"] = "application/json"
    response.headers["Server-Timing"] = (
        'total;dur=20, app;dur=5, db;dur=15;desc="4 consultas", '
        "deep-db;dur=15, deep-app;dur=5, deep-net;dur=0, deep-other;dur=0, deep-queries;dur=4"
    )
    response.url = request.url
    response.request = request
    return response


class TimingTests(TestCase):
    def test_collector_divide_banco_python_e_rede(self):
        token = timing.start()
        collector = timing.current()
        collector.add_query(10)
        began = time.perf_counter()
        collector.add_call(began, began + 0.05, {"total": 30, "deep-db": 20, "deep-app": 10, "deep-queries": 3})
        values = collector.finish()
        timing.stop(token)

        self.assertEqual(values["db_queries"], 1)
        self.assertAlmostEqual(values["ext"], 50, delta=1)
        self.assertAlmostEqual(values["deep-db"], 30, delta=0.1)
        self.assertAlmostEqual(values["deep-net"], 20, delta=1)  # 50 da chamada − 30 dentro do motor
        self.assertEqual(values["deep-queries"], 4)

    def test_chamada_a_servico_sem_medicao_fica_em_deep_other(self):
        token = timing.start()
        collector = timing.current()
        began = time.perf_counter()
        collector.add_call(began, began + 0.04, None)
        values = collector.finish()
        timing.stop(token)
        self.assertAlmostEqual(values["deep-other"], 40, delta=1)
        self.assertEqual(values["deep-net"], 0)

    def test_chamadas_paralelas_contam_uma_vez(self):
        token = timing.start()
        collector = timing.current()
        began = time.perf_counter()
        collector.add_call(began, began + 0.1, None)
        collector.add_call(began + 0.05, began + 0.12, None)
        self.assertAlmostEqual(collector.ext_ms(), 120, delta=1)
        timing.stop(token)

    def test_cabecalho_ida_e_volta(self):
        header = timing.server_timing_header(
            {"total": 12.34, "app": 2, "db": 10, "db_queries": 3, "ext": 0, "ext_calls": 0, "deep-queries": 3}
        )
        self.assertIn('db;dur=10.0;desc="3 consultas"', header)
        self.assertEqual(timing.parse_server_timing(header)["total"], 12.3)

    def test_nome_da_operacao(self):
        self.assertEqual(operation_name("/api/integrations/budget-engine/consultar-orcamento/"), "budget-engine/consultar-orcamento")
        self.assertEqual(operation_name("/api/auth/me/"), "/api/auth/me/")


class SwitchedOnTestCase(TestCase):
    """Chave do admin ligada durante o teste."""

    def setUp(self):
        switch.turn(True, None, "teste@example.com")

    def tearDown(self):
        switch.forget()


class MiddlewareTests(SwitchedOnTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(email="perf@example.com", password="x")

    def run_request(self, path, view):
        request = RequestFactory().get(path)
        request.user = self.user
        return ManifoldPerfMiddleware(view)(request)

    @patch("requests.adapters.HTTPAdapter.send", side_effect=fake_engine_response)
    def test_mede_banco_e_motor_e_guarda(self, _send):
        def view(request):
            User.objects.count()
            User.objects.filter(email="x").exists()
            requests.get("http://budget.local/budgets/3")
            return HttpResponse("ok")

        response = self.run_request("/api/integrations/budget-engine/consultar-orcamento/", view)

        timing_values = timing.parse_server_timing(response["Server-Timing"])
        self.assertGreater(timing_values["ext"], 25)
        self.assertEqual(timing_values["deep-queries"], 6)  # 2 aqui + 4 no motor
        sample = PerfSample.objects.get(id=response["X-Perf-Id"])
        self.assertEqual(sample.operation, "budget-engine/consultar-orcamento")
        self.assertEqual(sample.db_queries, 2)
        self.assertEqual(sample.ext_calls, 1)
        self.assertAlmostEqual(sample.engines_db_ms, 15, delta=0.1)
        self.assertEqual(sample.user_email, "perf@example.com")

    def test_nao_guarda_fora_da_api(self):
        response = self.run_request("/admin/", lambda request: HttpResponse("ok"))
        self.assertIn("total;dur=", response["Server-Timing"])
        self.assertFalse(response.has_header("X-Perf-Id"))
        self.assertFalse(PerfSample.objects.exists())

    def test_threads_levam_a_medicao(self):
        from concurrent.futures import ThreadPoolExecutor

        timing.install()

        def view(request):
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda _: timing.current() is not None, range(2)))
                seen = list(pool.map(lambda _: timing.current() is not None, range(2)))
            return HttpResponse(str(all(seen)))

        response = self.run_request("/api/auth/me/", view)
        self.assertEqual(response.content, b"True")


class ClientTimingTests(SwitchedOnTestCase):
    def setUp(self):
        super().setUp()
        self.sample = PerfSample.objects.create(method="GET", path="/api/x/", operation="x", total_ms=100)

    def test_completa_o_tempo_do_navegador(self):
        response = self.client.post(
            "/api/perf/client/",
            {"samples": [{"id": str(self.sample.id), "client_ms": 180}, {"id": "lixo", "client_ms": 1}]},
            content_type="application/json",
        )
        self.assertEqual(response.json(), {"updated": 1})
        self.sample.refresh_from_db()
        self.assertEqual(self.sample.client_ms, 180)
        self.assertEqual(self.sample.browser_net_ms, 80)

    def test_desligado_responde_404(self):
        switch.turn(False, None, "teste@example.com")
        response = self.client.post("/api/perf/client/", {"samples": []}, content_type="application/json")
        self.assertEqual(response.status_code, 404)


class SummaryTests(TestCase):
    def test_gargalo_por_operacao(self):
        for _ in range(3):
            PerfSample.objects.create(
                method="GET", path="/a", operation="lenta-no-banco", total_ms=500, app_ms=20, db_ms=5,
                ext_ms=470, deep_db_ms=405, deep_app_ms=60, deep_net_ms=30, client_ms=560,
            )
        PerfSample.objects.create(
            method="GET", path="/b", operation="rede", total_ms=50, app_ms=10, db_ms=5,
            deep_db_ms=5, deep_app_ms=10, client_ms=900,
        )
        rows = {row.operation: row for row in summarize(days=1)}
        self.assertEqual(rows["lenta-no-banco"].bottleneck, "Banco dos motores")
        self.assertEqual(rows["lenta-no-banco"].bottleneck_category, "Banco")
        self.assertEqual(rows["rede"].bottleneck, "Rede navegador ↔ manifold")
        self.assertEqual(rows["lenta-no-banco"].count, 3)

    def test_admin_mostra_o_resumo(self):
        admin = User.objects.create_superuser(email="adm@example.com", password="x")
        self.client.force_login(admin)
        PerfSample.objects.create(method="GET", path="/a", operation="budget-engine/consultar", total_ms=10)
        response = self.client.get("/admin/perf/perfsample/resumo/")
        self.assertContains(response, "budget-engine/consultar")
        self.assertContains(self.client.get("/admin/perf/perfsample/"), "Resumo por operação")


class BenchmarkCommandTests(TestCase):
    def setUp(self):
        User.objects.create_superuser(email="adm@example.com", password="x")
        integration = Integration.objects.create(
            name="Budget", slug="budget-engine", base_url="http://budget.local", authentication_type=AuthenticationType.NONE
        )
        IntegrationOperation.objects.create(
            integration=integration, name="Consultar", slug="consultar-orcamento",
            http_method=HttpMethod.GET, path="/budgets/{budget_id}",
        )  # fmt: skip
        IntegrationOperation.objects.create(
            integration=integration, name="Listar", slug="listar-projetos", http_method=HttpMethod.GET, path="/projects"
        )
        IntegrationOperation.objects.create(
            integration=integration, name="Criar", slug="criar-projeto", http_method=HttpMethod.POST, path="/projects"
        )

    @patch("requests.adapters.HTTPAdapter.send", side_effect=fake_engine_response)
    def test_mede_as_leituras_e_pula_sem_parametro(self, _send):
        out = StringIO()
        call_command("medir_desempenho", "--repeticoes", "2", stdout=out, stderr=StringIO())
        text = out.getvalue()
        self.assertIn("budget-engine/listar-projetos", text)
        self.assertIn("budget-engine/consultar-orcamento: budget_id", text)
        self.assertNotIn("criar-projeto", text)
        samples = PerfSample.objects.filter(source=PerfSample.Source.BENCHMARK)
        self.assertEqual(samples.count(), 2)
        self.assertTrue(all(sample.deep_queries == 4 for sample in samples))

        call_command("medir_desempenho", "--param", "budget_id=3", "--operacao", "consultar", stdout=StringIO(), stderr=StringIO())
        self.assertTrue(PerfSample.objects.filter(operation="budget-engine/consultar-orcamento").exists())

        out = StringIO()
        call_command("resumo_desempenho", stdout=out)
        self.assertIn("budget-engine/listar-projetos", out.getvalue())


class SwitchTests(TestCase):
    def tearDown(self):
        switch.forget()

    def test_desligada_nao_mede_nem_guarda(self):
        switch.turn(False, None, "a@example.com")
        request = RequestFactory().get("/api/auth/me/")
        response = ManifoldPerfMiddleware(lambda request: HttpResponse("ok"))(request)
        self.assertFalse(response.has_header("Server-Timing"))
        self.assertFalse(PerfSample.objects.exists())

    def test_prazo_vencido_desliga_sozinha(self):
        from django.utils import timezone

        from apps.perf.models import PerfSwitch

        switch.turn(True, 1, "a@example.com")
        self.assertTrue(switch.is_on())
        PerfSwitch.objects.filter(pk=1).update(until=timezone.now() - timezone.timedelta(minutes=1))
        switch.forget()
        self.assertFalse(switch.is_on())

    @patch("requests.adapters.HTTPAdapter.send", side_effect=fake_engine_response)
    def test_marca_as_chamadas_aos_motores(self, send):
        switch.turn(True, None, "a@example.com")
        request = RequestFactory().get("/api/integrations/budget-engine/listar/")
        request.user = User.objects.create_user(email="b@example.com", password="x")

        def view(request):
            requests.get("http://budget.local/x")
            return HttpResponse("ok")

        ManifoldPerfMiddleware(view)(request)
        sent = send.call_args.args[0]
        self.assertEqual(sent.headers["X-Perf"], "1")

    def test_botoes_do_admin(self):
        admin = User.objects.create_superuser(email="adm@example.com", password="x")
        self.client.force_login(admin)
        page = self.client.get("/admin/perf/perfsample/")
        self.assertContains(page, "desligada")
        self.assertContains(page, 'value="Ligar"')

        response = self.client.post("/admin/perf/perfsample/chave/", {"acao": "ligar", "horas": "4"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(switch.is_on())
        self.assertContains(self.client.get("/admin/perf/perfsample/"), 'value="Desligar"')

        self.client.post("/admin/perf/perfsample/chave/", {"acao": "desligar"})
        self.assertFalse(switch.is_on())
        self.assertEqual(self.client.get("/admin/perf/perfsample/chave/").status_code, 405)
