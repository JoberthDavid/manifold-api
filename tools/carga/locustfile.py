"""Teste de carga do Orçamento Infra (docs/teste-de-carga.md).

Simula pessoas usando o eng-app: listam projetos e orçamentos, abrem um
orçamento, calculam, veem curva ABC e cronograma, e ajustam uma composição.
Todas as chamadas passam pelo gateway do manifold, como no navegador.

Uso, no seu computador:

    pip install locust
    locust -f locustfile.py

e abra http://localhost:8089. O arquivo tokens.json (gerado na VPS pelo
comando ``teste_carga criar``) fica na mesma pasta, ou em LOCUST_TOKENS.

Ajustes por variável de ambiente:

    LOCUST_TOKENS       caminho do tokens.json (padrão: ./tokens.json)
    LOCUST_ESPERA_MIN   espera mínima entre ações, em segundos (padrão: 3)
    LOCUST_ESPERA_MAX   espera máxima entre ações, em segundos (padrão: 12)
    LOCUST_SEM_ESCRITA  1 para não fazer nenhuma alteração (padrão: com)

A única escrita grava numa composição o mesmo fator que ela já tem: o
orçamento não muda, mas o caminho de gravação (e o cache do cálculo) é
exercitado como no uso real.
"""

import itertools
import json
import os
import random
import threading
from pathlib import Path

from locust import HttpUser, between, events, task

TOKENS_FILE = Path(os.environ.get("LOCUST_TOKENS", Path(__file__).with_name("tokens.json")))
WAIT_MIN = float(os.environ.get("LOCUST_ESPERA_MIN", "3"))
WAIT_MAX = float(os.environ.get("LOCUST_ESPERA_MAX", "12"))
READ_ONLY = os.environ.get("LOCUST_SEM_ESCRITA") == "1"
GATEWAY = "/api/integrations/budget-engine"

_config = json.loads(TOKENS_FILE.read_text(encoding="utf-8"))
_tokens = itertools.cycle(_config["tokens"])
_lock = threading.Lock()


@events.init_command_line_parser.add_listener
def _default_host(parser):
    parser.set_defaults(host=_config["url"])


def op(name: str) -> str:
    return f"{GATEWAY}/{name}/"


def calculation_request(budget: dict) -> dict:
    """O mesmo pedido que o eng-app monta (project.service.ts, toCalculationRequest)."""
    return {
        "budget_id": str(budget["id"]),
        "project_id": str(budget["project_id"]),
        "source_file_uf": budget["source_file_uf"],
        "methodology": budget["methodology"],
        "type_system": budget["type_system"],
        "monetary_base_date": budget["monetary_base_date"],
        "services": [
            {
                "id": str(service["id"]),
                "code": service["code"],
                "description": service["description"],
                "unit": service["unit"],
                "quantity": str(service["quantity"]),
                "compositions": [
                    {
                        "composition_id": composition["composition_id"],
                        "reference_base_date": composition["reference_base_date"],
                        "factor": str(composition["factor"]),
                        "budget_bdi_id": (
                            None if composition.get("budget_bdi_id") is None else str(composition["budget_bdi_id"])
                        ),
                    }
                    for composition in service["compositions"]
                ],
            }
            for service in budget.get("services", [])
        ],
    }


class EngAppUser(HttpUser):
    wait_time = between(WAIT_MIN, WAIT_MAX)

    def on_start(self):
        with _lock:
            token = next(_tokens)
        self.client.headers["Authorization"] = f"Bearer {token}"
        self.budget_ids = []
        self.budget = None
        self._discover()

    # -- preparação ---------------------------------------------------

    def _discover(self):
        """Orçamentos que o usuário enxerga (os da equipe do teste)."""
        projects = self.client.get(op("listar-projetos"), name="listar-projetos")
        if not projects.ok:
            return
        team_id = _config.get("team_id")
        for project in projects.json():
            if team_id and project.get("team_id") != team_id:
                continue
            budgets = self.client.get(op("listar-orcamentos"), params={"project_id": project["id"]}, name="listar-orcamentos")
            if budgets.ok:
                self.budget_ids.extend(item["id"] for item in budgets.json())

    def _open_budget(self):
        if not self.budget_ids:
            return None
        budget_id = random.choice(self.budget_ids)
        response = self.client.get(op("consultar-orcamento"), params={"budget_id": budget_id}, name="consultar-orcamento")
        self.budget = response.json() if response.ok else None
        return self.budget

    def _current(self):
        return self.budget or self._open_budget()

    # -- o que a pessoa faz (peso = frequência relativa) ---------------

    @task(2)
    def lista_projetos(self):
        self.client.get(op("listar-projetos"), name="listar-projetos")

    @task(4)
    def abre_orcamento(self):
        self._open_budget()

    @task(3)
    def calcula(self):
        budget = self._current()
        if budget and budget.get("services"):
            self.client.post(op("calcular-orcamento"), json=calculation_request(budget), name="calcular-orcamento")

    @task(1)
    def curva_abc_composicoes(self):
        budget = self._current()
        if budget:
            self.client.get(op("curva-abc-composicoes"), params={"budget_id": budget["id"]}, name="curva-abc-composicoes")

    @task(1)
    def curva_abc_insumos(self):
        budget = self._current()
        if budget:
            self.client.get(op("curva-abc-insumos"), params={"budget_id": budget["id"]}, name="curva-abc-insumos")

    @task(1)
    def cronograma(self):
        budget = self._current()
        if budget:
            self.client.get(op("consultar-cronograma"), params={"budget_id": budget["id"]}, name="consultar-cronograma")

    @task(1)
    def dados_do_calculo(self):
        budget = self._current()
        if budget:
            self.client.get(
                op("consultar-dados-calculo-orcamento"),
                params={"budget_id": budget["id"]},
                name="consultar-dados-calculo-orcamento",
            )

    @task(1)
    def ajusta_composicao(self):
        if READ_ONLY:
            return
        budget = self._current()
        if not budget or budget.get("status") == "FINALIZED":  # finalizado recusa alteração (409)
            return
        compositions = [c for s in budget.get("services", []) for c in s["compositions"]]
        if not compositions:
            return
        composition = random.choice(compositions)
        self.client.patch(
            op("atualizar-composicao-orcamento"),
            json={"budget_composition_id": composition["id"], "factor": str(composition["factor"])},
            name="atualizar-composicao-orcamento",
        )
