"""Integrações do Orçamento Infra no manifold-api: criar o que falta e corrigir o resto.

Usado pelo admin (Ambiente › Sincronizar integrações) e pelo script
scripts/configurar_ambiente_local.py. Pode rodar quantas vezes quiser:

1. chave de assinatura dos JWT (se não houver nenhuma ativa);
2. integrações "composition-engine", "pricebook-engine" e "budget-engine",
   com JWT interno do Manifold, e as operações de cada uma, com audience e
   scopes (uma integração antiga com slug "scraper" é renomeada);
3. o endpoint técnico de cada operação;
4. os serviços consumidores e o que cada um pode chamar;
5. um token para cada serviço, só se ele ainda não tiver um ativo. O
   token é devolvido uma vez e nunca gravado em texto;
6. os grupos de usuários (Orçamentista, Revisor, Cotador) e as operações
   de cada um.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlsplit

LOCAL_URLS = {
    "manifold": "http://127.0.0.1:8000",
    "pricebook": "http://127.0.0.1:8003",
    "composition_engine": "http://127.0.0.1:8001",
    "budget_engine": "http://127.0.0.1:8002",
}
ENV_NAMES = {
    "manifold": "CONFIG_MANIFOLD_URL",
    "pricebook": "CONFIG_PRICEBOOK_URL",
    "composition_engine": "CONFIG_COMPOSITION_ENGINE_URL",
    "budget_engine": "CONFIG_BUDGET_ENGINE_URL",
}
SUBDOMAINS = {
    "manifold": "manifold",
    "pricebook": "pricebook",
    "composition_engine": "composition",
    "budget_engine": "budget",
}


@dataclass(frozen=True)
class EnvironmentUrls:
    """Endereços públicos dos quatro serviços, sem barra no fim."""

    manifold: str
    pricebook: str
    composition_engine: str
    budget_engine: str

    def __post_init__(self):
        for name in LOCAL_URLS:
            object.__setattr__(self, name, getattr(self, name).strip().rstrip("/"))

    @classmethod
    def from_env(cls, environ=None) -> "EnvironmentUrls":
        environ = os.environ if environ is None else environ
        return cls(**{name: environ.get(ENV_NAMES[name], LOCAL_URLS[name]) for name in LOCAL_URLS})

    @classmethod
    def from_manifold_url(cls, url: str) -> "EnvironmentUrls":
        """https://manifold.exemplo.com.br → https://pricebook.exemplo.com.br etc.

        Sem o subdomínio manifold. (local, Railway), valem os endereços locais.
        """
        parts = urlsplit(url.strip().rstrip("/"))
        host = parts.hostname or ""
        if not host.startswith("manifold."):
            return cls(**LOCAL_URLS)
        domain = host[len("manifold."):]
        return cls(**{name: f"{parts.scheme}://{sub}.{domain}" for name, sub in SUBDOMAINS.items()})

    def for_integration(self, key: str) -> str:
        return getattr(self, key)


def same_names(*names):
    """Mapeamento em que o parâmetro do gateway tem o mesmo nome no serviço."""
    return {name: name for name in names}


# Campos do corpo das operações de projetos e orçamentos (UC-01).
# Os ids do caminho não podem ter o nome de um campo do corpo: o gateway
# os tira dos mesmos parâmetros (composition_id é o código SICRO no
# corpo; a composição do orçamento é budget_composition_id).
PROJECT_FIELDS = ("code", "description", "team_id")
BUDGET_FIELDS = (
    "description", "source_file_uf", "methodology", "type_system", "monetary_base_date", "status", "domains",
    "quantity_source",
)  # fmt: skip
SERVICE_FIELDS = ("code", "description", "unit", "quantity", "group_id")
# UC12: grupos da estrutura do orçamento e planos de trabalho.
SERVICE_GROUP_FIELDS = ("code", "description", "position")
WORK_PLAN_FIELDS = ("name", "start_date", "end_date", "mode", "source_plan_id")
SCHEDULE_FIELDS = ("duration_months", "start_month", "distributions")
INPUT_VALUE_FIELDS = ("code", "group", "classification", "value", "description", "unit", "justification")
# Cotações: o insumo novo e os valores (equipamento: produtivo e improdutivo).
SUBSTITUTION_FIELDS = (
    "code", "description", "value", "productive_value", "unproductive_value",
    "supplier", "quoted_at", "source_document", "justification",
)
# fit_applies (UC9): a composição recebe o FIT do orçamento.
BUDGET_COMPOSITION_FIELDS = ("composition_id", "unit", "reference_base_date", "factor", "budget_bdi_id", "fit_applies")
QUOTATION_FIELDS = (
    "supplier_location_id", "material_code", "quoted_at", "valid_until", "unit_price", "unit", "status",
    "source_document", "notes", "adjustment_index_id", "unit_conversion_factor",
)  # fmt: skip


def crud_operations(*, singular, plural, label, list_path, item_path, id_name, scope, fields):
    """listar-, criar-, consultar-, atualizar- e excluir- de um recurso."""
    path = same_names(id_name)
    return [
        {"slug": f"listar-{plural}", "name": f"Listar {plural}", "method": "GET", "path": list_path,
         "scopes": [f"{scope}:read"], "schema": {}},
        {"slug": f"criar-{singular}", "name": f"Criar {label}", "method": "POST", "path": list_path,
         "scopes": [f"{scope}:create"], "schema": {"body": same_names(*fields)}},
        {"slug": f"consultar-{singular}", "name": f"Consultar {label}", "method": "GET", "path": item_path,
         "scopes": [f"{scope}:read"], "schema": {"path": path}},
        {"slug": f"atualizar-{singular}", "name": f"Atualizar {label}", "method": "PATCH", "path": item_path,
         "scopes": [f"{scope}:update"], "schema": {"path": path, "body": same_names(*fields)}},
        {"slug": f"excluir-{singular}", "name": f"Excluir {label}", "method": "DELETE", "path": item_path,
         "scopes": [f"{scope}:delete"], "schema": {"path": path}},
    ]  # fmt: skip


# Campos do cadastro de fornecedores e locais (UC15).
SUPPLIER_FIELDS = (
    "legal_name", "trade_name", "cnpj", "phone", "email",
    "legal_representative", "representative_email", "representative_phone", "active",
)  # fmt: skip
LOCATION_FIELDS = (
    "supplier", "name", "street", "number", "complement", "neighborhood",
    "municipality", "state", "postal_code", "latitude", "longitude",
    "source", "external_reference", "active", "nature_ids", "material_ids", "material_codes",
)  # fmt: skip

# Parâmetros que o composition-engine recebe em todas as operações.
COMPOSITION_CONTEXT = {
    name: name
    for name in ("source_file_uf", "type_system", "methodology", "monetary_base_date", "reference_base_date")
}
# As operações de cálculo também recebem o FIT (UC9), fração aplicada sobre o
# custo de execução de cada nó da árvore.
CALCULATION_CONTEXT = {**COMPOSITION_CONTEXT, "fit_percentage": "fit_percentage"}

INTEGRATIONS = [
    {
        "slug": "composition-engine",
        "name": "Composition Engine",
        "url": "composition_engine",
        "timeout": 120,  # um cálculo consulta várias vezes o pricebook-engine
        "audience": "composition-engine",
        "operations": [
            {
                "slug": "calcular-composicao",
                "name": "Calcular composição",
                "method": "POST",
                "path": "/compositions/{composition_code}/calculate",
                "scopes": ["composition:calculate"],
                "schema": {
                    "path": {"composition_code": "composition_code"},
                    "query": CALCULATION_CONTEXT,
                    # 13, passos 1 e 2: valores de insumo e estruturas do orçamento.
                    "body": same_names("input_values", "compositions"),
                },
            },
            {
                # Várias composições do orçamento numa chamada, cada uma com
                # o seu FIT (items); as consultas ao pricebook saem uma vez
                # por código no lote.
                "slug": "calcular-composicoes-lote",
                "name": "Calcular composições em lote",
                "method": "POST",
                "path": "/compositions/calculate-batch",
                "scopes": ["composition:calculate"],
                "schema": {
                    "query": COMPOSITION_CONTEXT,
                    "body": same_names("items", "input_values", "compositions"),
                },
            },
            {
                "slug": "calcular-detalhe-composicao",
                "name": "Calcular detalhe composição",
                "method": "POST",
                "path": "/compositions/{composition_code}/calculate-detail",
                "scopes": ["composition:calculate"],
                "schema": {
                    "path": {"composition_code": "composition_code"},
                    "query": CALCULATION_CONTEXT,
                    # 13, passos 1 e 2: valores de insumo e estruturas do orçamento.
                    "body": same_names("input_values", "compositions"),
                },
            },
            # Insumos explodidos e valorizados (UC7): a curva ABC de insumos
            # do budget-engine chama esta operação para cada composição.
            {
                # Insumos valorizados de várias composições numa chamada
                # (codes); as consultas ao pricebook saem uma vez por código.
                "slug": "valorizar-insumos-composicoes-lote",
                "name": "Valorizar insumos de composições em lote",
                "method": "POST",
                "path": "/compositions/inputs-batch",
                "scopes": ["composition:calculate"],
                "schema": {
                    "query": COMPOSITION_CONTEXT,
                    "body": same_names("codes", "input_values", "compositions"),
                },
            },
            {
                "slug": "valorizar-insumos-composicao",
                "name": "Valorizar insumos da composição",
                "method": "POST",
                "path": "/compositions/{composition_code}/inputs",
                "scopes": ["composition:calculate"],
                "schema": {
                    "path": {"composition_code": "composition_code"},
                    "query": CALCULATION_CONTEXT,
                    # 13, passos 1 e 2: valores de insumo e estruturas do orçamento.
                    "body": same_names("input_values", "compositions"),
                },
            },
            {
                "slug": "explodir-composicao",
                "name": "Explodir composição",
                "method": "GET",
                "path": "/compositions/{composition_code}/explosion",
                "scopes": ["composition:explosion"],
                "schema": {"path": {"composition_code": "composition_code"}, "query": COMPOSITION_CONTEXT},
            },
            # Transportes (UC10): fator (t por unidade da raiz) por item
            # transportado × transporte, de todos os níveis da árvore.
            {
                "slug": "fatores-transporte-composicao",
                "name": "Fatores de transporte da composição",
                "method": "GET",
                "path": "/compositions/{composition_code}/transports",
                "scopes": ["composition:explosion"],
                "schema": {"path": {"composition_code": "composition_code"}, "query": COMPOSITION_CONTEXT},
            },
            # UC-19, passo 3: os mesmos fatores com as estruturas do orçamento
            # (composições próprias e estruturas alteradas) no corpo.
            {
                "slug": "fatores-transporte-composicao-orcamento",
                "name": "Fatores de transporte da composição com as estruturas do orçamento",
                "method": "POST",
                "path": "/compositions/{composition_code}/transports",
                "scopes": ["composition:explosion"],
                "schema": {
                    "path": {"composition_code": "composition_code"},
                    "query": COMPOSITION_CONTEXT,
                    "body": same_names("compositions"),
                },
            },
        ],
    },
    {
        "slug": "pricebook-engine",
        "old_slugs": ["scraper"],
        "name": "Pricebook Engine",
        "url": "pricebook",
        "timeout": 60,
        "audience": "pricebook-engine",
        "operations": [
            # Estações da DNIT 182/2018: o eng-app lista, o budget-engine calcula o NER.
            {
                "slug": "listar-estacoes-pluviometricas",
                "name": "Listar estações pluviométricas",
                "method": "GET",
                "path": "/estacoes-pluviometricas/",
                "scopes": ["ner:read"],
                "schema": {"query": same_names("code", "code__in", "state", "municipality", "search")},
            },
            {
                "slug": "buscar-composicoes",
                "name": "Buscar composições",
                "method": "GET",
                "path": "/composicoes/",
                "scopes": ["sicro:read"],
                "schema": {"query": same_names("generic_item__code__in", "data_base")},
            },
            {
                "slug": "buscar-atividades-composicao",
                "name": "Buscar atividades de composição",
                "method": "GET",
                "path": "/compositions/activities/",
                "scopes": ["sicro:read"],
                "schema": {"query": {name: name for name in ("composition_code__in", "limit", "data_base")}},
            },
            {
                "slug": "buscar-transportes-composicao",
                "name": "Buscar transportes de composição",
                "method": "GET",
                "path": "/compositions/transports/",
                "scopes": ["sicro:read"],
                "schema": {"query": {name: name for name in ("composition_code__in", "limit", "data_base")}},
            },
            {
                "slug": "buscar-valores-monetarios",
                "name": "Buscar valores monetários",
                "method": "GET",
                "path": "/valores-monetarios/",
                "scopes": ["sicro:read"],
                "schema": {
                    "query": {
                        name: name
                        for name in (
                            "generic_item", "generic_item__in", "type_system", "source_file", "source_file_uf",
                            "classification", "group", "unit", "search", "limit", "offset", "ordering",
                        )  # fmt: skip
                    }
                },
            },
            {
                # Massa (t) por unidade dos materiais, tirada dos analíticos do
                # SICRO: sugere a conversão de unidades das cotações.
                "slug": "buscar-massas-unitarias",
                "name": "Buscar massas por unidade dos materiais",
                "method": "GET",
                "path": "/massas-unitarias/",
                "scopes": ["sicro:read"],
                "schema": {"query": same_names("code__in", "data_base")},
            },
            # Instalação de canteiro: finalidades e tipos de contêiner de
            # referência (SICRO) por natureza do canteiro.
            {
                "slug": "listar-instalacoes-canteiro",
                "name": "Listar instalações de referência do canteiro",
                "method": "GET",
                "path": "/canteiros/instalacoes/",
                "scopes": ["sicro:read"],
                "schema": {"query": same_names("nature", "limit", "offset")},
            },
            # Materiais asfálticos (UC11): refinarias e distribuidoras,
            # preços da ANP pela descrição do SICRO (R$/t) e ICMS por UF; o
            # budget-engine calcula o preço posto na obra de cada origem.
            {
                "slug": "buscar-origens-asfalticas",
                "name": "Buscar origens de materiais asfálticos",
                "method": "GET",
                "path": "/origens-asfalticas/",
                "scopes": ["anp:read"],
                "schema": {"query": same_names("id", "id__in", "uf", "uf__in", "active")},
            },
            {
                "slug": "buscar-materiais-asfalticos-sicro",
                "name": "Buscar materiais asfálticos do SICRO",
                "method": "GET",
                "path": "/precos-asfalticos-sicro-materiais/",
                "scopes": ["anp:read"],
                "schema": {"query": same_names("sicro_code", "product", "limit", "offset")},
            },
            {
                "slug": "buscar-precos-asfalticos-sicro",
                "name": "Buscar preços asfálticos da ANP (SICRO)",
                "method": "GET",
                "path": "/precos-asfalticos-sicro/",
                "scopes": ["anp:read"],
                "schema": {
                    "query": same_names(
                        "sicro_code", "scope", "locality", "month", "month_after", "month_before", "limit", "offset"
                    )
                },
            },
            # Produtos asfálticos da ANP e os preços deles (R$/kg): o
            # orçamento vincula cada material do SICRO a um produto da ANP e
            # calcula pelos produtos.
            {
                "slug": "buscar-produtos-asfalticos-anp",
                "name": "Buscar produtos asfálticos da ANP",
                "method": "GET",
                "path": "/precos-asfalticos-produtos/",
                "scopes": ["anp:read"],
                "schema": {"query": same_names("name__icontains", "limit", "offset")},
            },
            {
                "slug": "buscar-precos-asfalticos-anp",
                "name": "Buscar preços asfálticos da ANP por produto",
                "method": "GET",
                "path": "/precos-asfalticos/",
                "scopes": ["anp:read"],
                "schema": {
                    # locality__in: várias UFs ou regiões numa consulta.
                    "query": same_names(
                        "product", "name", "scope", "locality", "locality__in", "month", "month_after",
                        "month_before", "limit", "offset",
                    )
                },
            },
            {
                "slug": "buscar-aliquotas-icms",
                "name": "Buscar alíquotas de ICMS por UF",
                "method": "GET",
                "path": "/aliquotas-icms/",
                "scopes": ["anp:read"],
                "schema": {"query": same_names("uf", "uf__in")},
            },
            # Grafo do ICMS: alíquota de cada par UF de origem → UF de destino.
            {
                "slug": "buscar-aliquotas-icms-interestaduais",
                "name": "Buscar alíquotas de ICMS por origem e destino",
                "method": "GET",
                "path": "/aliquotas-icms-interestaduais/",
                "scopes": ["anp:read"],
                "schema": {
                    "query": same_names("origin_uf", "origin_uf__in", "destination_uf", "destination_uf__in"),
                },
            },
            # UFs e datas-base carregadas (filtros da tela de materiais).
            # Índices de reajustamento do DNIT: o eng-app lista as séries, o
            # budget-engine reajusta as cotações de materiais (UC8).
            {
                "slug": "listar-indices-reajustamento",
                "name": "Listar índices de reajustamento",
                "method": "GET",
                "path": "/indices-reajustamento/",
                "scopes": ["indices:read"],
                "schema": {"query": same_names("name", "base_date", "active", "limit", "offset")},
            },
            {
                "slug": "buscar-valores-indices",
                "name": "Buscar valores de índices de reajustamento",
                "method": "GET",
                "path": "/indices-reajustamento-valores/",
                "scopes": ["indices:read"],
                "schema": {
                    "query": same_names(
                        "index", "name", "base_date", "month", "month__in", "month_after", "month_before",
                        "limit", "offset",
                    )  # fmt: skip
                },
            },
            {
                "slug": "listar-arquivos-base",
                "name": "Listar arquivos-base carregados",
                "method": "GET",
                "path": "/arquivos-base/",
                "scopes": ["sicro:read"],
                "schema": {
                    "query": same_names(
                        "type_file", "uf", "data_base", "methodology", "type_system", "ordering", "limit", "offset"
                    )
                },
            },
            {
                "slug": "buscar-itens",
                "name": "Buscar itens do catálogo SICRO",
                "method": "GET",
                "path": "/itens/",
                "scopes": ["sicro:read"],
                "schema": {
                    "query": same_names(
                        "source_files", "code", "code__in", "descriptions", "descriptions__group", "search", "limit", "offset"
                    )
                },
            },
        ],
    },
    {
        "slug": "budget-engine",
        "name": "Budget Engine",
        "url": "budget_engine",
        "timeout": 120,  # calcular-orcamento calcula várias composições
        "audience": "budget-engine",
        # 400/404/409 do budget-engine (validação, não encontrado, orçamento
        # finalizado) chegam ao eng-app como vieram, em vez de 502.
        "forward_client_errors": True,
        "operations": [
            # NER (as estações ficam no pricebook-engine) ---------------------
            {
                "slug": "criar-calculo-ner",
                "name": "Criar cálculo NER",
                "method": "POST",
                "path": "/ner/calculations",
                "scopes": ["ner:calculations:create"],
                "schema": {
                    "body": same_names(
                        "latitude", "longitude", "station_count", "adjustment", "location_name", "location_description"
                    )
                },
            },
            # NER do orçamento (UC4): referência para os serviços de roçada.
            {
                "slug": "consultar-ner-orcamento",
                "name": "Consultar NER do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/ner",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "vincular-ner-orcamento",
                "name": "Vincular NER ao orçamento",
                "method": "PUT",
                "path": "/budgets/{budget_id}/ner",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names("calculation_id")},
            },
            {
                "slug": "desvincular-ner-orcamento",
                "name": "Desvincular NER do orçamento",
                "method": "DELETE",
                "path": "/budgets/{budget_id}/ner",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            # Curva ABC das composições (UC3): o budget-engine calcula o orçamento.
            {
                "slug": "curva-abc-composicoes",
                "name": "Curva ABC de composições",
                "method": "GET",
                "path": "/budgets/{budget_id}/abc/compositions",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id"), "query": same_names("a_limit", "b_limit")},
            },
            # Curva ABC de insumos (UC7): soma os insumos valorizados de cada
            # composição pela quantidade dela no orçamento. "refresh" ignora o
            # cache das composições no budget-engine.
            {
                "slug": "curva-abc-insumos",
                "name": "Curva ABC de insumos",
                "method": "GET",
                "path": "/budgets/{budget_id}/abc/inputs",
                "scopes": ["budgets:budgets:read"],
                "schema": {
                    "path": same_names("budget_id"),
                    "query": same_names("group", "a_limit", "b_limit", "refresh"),
                },
            },
            # Planos de trabalho (UC12): camada de quantidades sobre a estrutura
            # do orçamento (grupos, serviços e composições), com cálculo e
            # cronograma 1:1 por plano. Com quantity_source=WORK_PLANS a
            # quantidade do orçamento é a soma dos planos.
            {
                "slug": "criar-grupo-servicos",
                "name": "Criar grupo de serviços",
                "method": "POST",
                "path": "/budgets/{budget_id}/service-groups",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names(*SERVICE_GROUP_FIELDS)},
            },
            {
                "slug": "atualizar-grupo-servicos",
                "name": "Atualizar grupo de serviços",
                "method": "PATCH",
                "path": "/service-groups/{group_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("group_id"), "body": same_names(*SERVICE_GROUP_FIELDS)},
            },
            {
                "slug": "excluir-grupo-servicos",
                "name": "Excluir grupo de serviços",
                "method": "DELETE",
                "path": "/service-groups/{group_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("group_id")},
            },
            {
                "slug": "listar-planos-trabalho",
                "name": "Listar planos de trabalho do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/work-plans",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "criar-plano-trabalho",
                "name": "Criar plano de trabalho",
                "method": "POST",
                "path": "/budgets/{budget_id}/work-plans",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names(*WORK_PLAN_FIELDS)},
            },
            {
                "slug": "consultar-plano-trabalho",
                "name": "Consultar plano de trabalho",
                "method": "GET",
                "path": "/work-plans/{plan_id}",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("plan_id")},
            },
            {
                "slug": "atualizar-plano-trabalho",
                "name": "Atualizar plano de trabalho",
                "method": "PATCH",
                "path": "/work-plans/{plan_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("plan_id"), "body": same_names(*WORK_PLAN_FIELDS)},
            },
            {
                "slug": "excluir-plano-trabalho",
                "name": "Excluir plano de trabalho",
                "method": "DELETE",
                "path": "/work-plans/{plan_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("plan_id")},
            },
            # 13, passo 1: valores de insumo do orçamento.
            {
                "slug": "listar-valores-insumo",
                "name": "Listar valores de insumo do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/input-values",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "criar-valor-insumo",
                "name": "Informar valor de insumo do orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/input-values",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names(*INPUT_VALUE_FIELDS)},
            },
            {
                "slug": "adotar-cotacao-valor-insumo",
                "name": "Adotar cotação como valor de insumo",
                "method": "POST",
                "path": "/budgets/{budget_id}/input-values/from-quotation",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names("budget_quotation_id", "justification"),
                },
            },
            {
                "slug": "atualizar-valor-insumo",
                "name": "Alterar valor de insumo do orçamento",
                "method": "PATCH",
                "path": "/input-values/{input_value_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("input_value_id"),
                    "body": same_names("value", "description", "unit", "justification"),
                },
            },
            {
                "slug": "excluir-valor-insumo",
                "name": "Excluir valor de insumo do orçamento",
                "method": "DELETE",
                "path": "/input-values/{input_value_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("input_value_id")},
            },
            # Cotações: insumo novo que substitui item do SICRO no orçamento.
            {
                "slug": "listar-substituicoes-insumo",
                "name": "Listar cotações que substituem insumos do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/input-substitutions",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id"), "query": same_names("group")},
            },
            {
                "slug": "criar-substituicao-insumo",
                "name": "Criar cotação que substitui insumo do orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/input-substitutions",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names("group", "source", "sicro_code", "sicro_description", "sicro_unit",
                                       *SUBSTITUTION_FIELDS),
                },
            },
            {
                "slug": "atualizar-substituicao-insumo",
                "name": "Alterar cotação que substitui insumo do orçamento",
                "method": "PATCH",
                "path": "/input-substitutions/{substitution_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("substitution_id"), "body": same_names(*SUBSTITUTION_FIELDS)},
            },
            {
                "slug": "excluir-substituicao-insumo",
                "name": "Excluir cotação que substitui insumo do orçamento",
                "method": "DELETE",
                "path": "/input-substitutions/{substitution_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("substitution_id")},
            },
            # 13, passo 2: estruturas de composição do orçamento.
            {
                "slug": "listar-estruturas-composicao",
                "name": "Listar estruturas de composição do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/composition-structures",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "copiar-estrutura-composicao",
                "name": "Copiar estrutura de composição do SICRO para o orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/composition-structures",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names("code", "reference_base_date", "justification"),
                },
            },
            {
                "slug": "consultar-estrutura-composicao",
                "name": "Consultar estrutura de composição do orçamento",
                "method": "GET",
                "path": "/composition-structures/{structure_id}",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("structure_id")},
            },
            {
                "slug": "gravar-estrutura-composicao",
                "name": "Gravar estrutura de composição do orçamento",
                "method": "PUT",
                "path": "/composition-structures/{structure_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("structure_id"),
                    "body": same_names("production", "fic", "justification", "items"),
                },
            },
            {
                "slug": "excluir-estrutura-composicao",
                "name": "Excluir estrutura de composição do orçamento",
                "method": "DELETE",
                "path": "/composition-structures/{structure_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("structure_id")},
            },
            # 13, passo 3: finalização do orçamento.
            {
                "slug": "consultar-finalizacao-orcamento",
                "name": "Consultar finalização do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/finalization",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "finalizar-orcamento",
                "name": "Finalizar orçamento (copia o SICRO usado e guarda o resultado)",
                "method": "POST",
                "path": "/budgets/{budget_id}/finalization",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "reabrir-orcamento",
                "name": "Reabrir orçamento finalizado",
                "method": "DELETE",
                "path": "/budgets/{budget_id}/finalization",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            # UC-19: itens próprios (fora do SICRO), no domínio do usuário
            # ou da equipe, e o preço deles em cada projeto.
            {
                "slug": "listar-itens-proprios",
                "name": "Listar itens próprios",
                "method": "GET",
                "path": "/own-items",
                "scopes": ["budgets:budgets:read"],
                "schema": {"query": same_names("kind", "search", "active", "team_id", "project_id")},
            },
            {
                "slug": "sugerir-codigo-item-proprio",
                "name": "Sugerir código de item próprio",
                "method": "GET",
                "path": "/own-items/next-code",
                "scopes": ["budgets:budgets:read"],
                "schema": {"query": same_names("kind", "team_id")},
            },
            {
                "slug": "criar-item-proprio",
                "name": "Criar item próprio",
                "method": "POST",
                "path": "/own-items",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "body": same_names("kind", "code", "description", "unit", "unit_mass", "team_id", "active"),
                },
            },
            {
                "slug": "consultar-item-proprio",
                "name": "Consultar item próprio",
                "method": "GET",
                "path": "/own-items/{own_item_id}",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("own_item_id")},
            },
            {
                "slug": "atualizar-item-proprio",
                "name": "Alterar item próprio",
                "method": "PATCH",
                "path": "/own-items/{own_item_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("own_item_id"),
                    "body": same_names("code", "description", "unit", "unit_mass", "active"),
                },
            },
            {
                "slug": "excluir-item-proprio",
                "name": "Excluir item próprio",
                "method": "DELETE",
                "path": "/own-items/{own_item_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("own_item_id")},
            },
            # Composição própria (UC-19, passo 2): cabeçalho e itens.
            {
                "slug": "consultar-estrutura-composicao-propria",
                "name": "Consultar estrutura da composição própria",
                "method": "GET",
                "path": "/own-items/{own_item_id}/structure",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("own_item_id")},
            },
            {
                "slug": "gravar-estrutura-composicao-propria",
                "name": "Gravar estrutura da composição própria",
                "method": "PUT",
                "path": "/own-items/{own_item_id}/structure",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("own_item_id"),
                    "body": same_names("production", "fic", "composition_group", "items"),
                },
            },
            {
                "slug": "listar-precos-itens-proprios",
                "name": "Listar preços dos itens próprios do projeto",
                "method": "GET",
                "path": "/projects/{project_id}/own-item-prices",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("project_id")},
            },
            {
                "slug": "gravar-preco-item-proprio",
                "name": "Gravar preço de item próprio no projeto",
                "method": "PUT",
                "path": "/projects/{project_id}/own-item-prices/{own_item_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("project_id", "own_item_id"),
                    "body": same_names(
                        "price_date", "adjustment_index_id", "value", "productive_value", "unproductive_value", "source"
                    ),
                },
            },
            {
                "slug": "excluir-preco-item-proprio",
                "name": "Excluir preço de item próprio no projeto",
                "method": "DELETE",
                "path": "/projects/{project_id}/own-item-prices/{own_item_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("project_id", "own_item_id")},
            },
            {
                "slug": "consultar-dados-calculo-orcamento",
                "name": "Consultar valores de insumo e estruturas do orçamento para o cálculo",
                "method": "GET",
                "path": "/budgets/{budget_id}/calculation-data",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "gravar-medicoes-plano-trabalho",
                "name": "Gravar medições do plano de trabalho",
                "method": "PUT",
                "path": "/work-plans/{plan_id}/services",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("plan_id"), "body": same_names("services")},
            },
            {
                "slug": "calcular-plano-trabalho",
                "name": "Calcular plano de trabalho",
                "method": "GET",
                "path": "/work-plans/{plan_id}/calculation",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("plan_id")},
            },
            {
                "slug": "consultar-cronograma-plano-trabalho",
                "name": "Consultar cronograma do plano de trabalho",
                "method": "GET",
                "path": "/work-plans/{plan_id}/schedule",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("plan_id")},
            },
            {
                "slug": "gravar-cronograma-plano-trabalho",
                "name": "Gravar cronograma do plano de trabalho",
                "method": "PUT",
                "path": "/work-plans/{plan_id}/schedule",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("plan_id"), "body": same_names(*SCHEDULE_FIELDS)},
            },
            {
                "slug": "excluir-cronograma-plano-trabalho",
                "name": "Excluir cronograma do plano de trabalho",
                "method": "DELETE",
                "path": "/work-plans/{plan_id}/schedule",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("plan_id")},
            },
            # Cronograma físico-financeiro (UC6): valores sobre o preço com BDI.
            {
                "slug": "consultar-cronograma",
                "name": "Consultar cronograma físico-financeiro",
                "method": "GET",
                "path": "/budgets/{budget_id}/schedule",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "atualizar-cronograma",
                "name": "Atualizar cronograma físico-financeiro",
                "method": "PUT",
                "path": "/budgets/{budget_id}/schedule",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names("duration_months", "start_month", "distributions"),
                },
            },
            # Transportes do orçamento (UC10): relatório auxiliar, rotas por
            # serviço, modo (nas composições ou serviços de transporte).
            {
                "slug": "consultar-transportes-orcamento",
                "name": "Consultar transportes do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/transports",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id"), "query": same_names("refresh")},
            },
            # Comentários do revisor por orçamento: o orçamentista aceita ou
            # recusa.
            {
                "slug": "listar-comentarios-orcamento",
                "name": "Listar comentários do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/comments",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id"), "query": same_names("status")},
            },
            {
                "slug": "criar-comentario-orcamento",
                "name": "Comentar o orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/comments",
                "scopes": ["budgets:comments:create"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names("text", "service_id", "budget_composition_id"),
                },
            },
            {
                "slug": "responder-comentario-orcamento",
                "name": "Aceitar ou recusar comentário do orçamento",
                "method": "PATCH",
                "path": "/budgets/{budget_id}/comments/{comment_id}",
                "scopes": ["budgets:comments:resolve"],
                "schema": {
                    "path": same_names("budget_id", "comment_id"),
                    "body": same_names("status", "response"),
                },
            },
            {
                "slug": "detalhar-transporte-composicao",
                "name": "Detalhar o transporte de uma composição do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/transports/compositions/{composition_id}",
                "scopes": ["budgets:budgets:read"],
                "schema": {
                    "path": same_names("budget_id", "composition_id"),
                    "query": same_names("service_id", "reference_base_date"),
                },
            },
            {
                "slug": "atualizar-modo-transporte",
                "name": "Atualizar modo de transporte do orçamento",
                "method": "PATCH",
                "path": "/budgets/{budget_id}/transports",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names("mode")},
            },
            {
                "slug": "gravar-rotas-transporte",
                "name": "Gravar rotas de transporte",
                "method": "PUT",
                "path": "/budgets/{budget_id}/transports/routes",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names("routes")},
            },
            {
                # Importa as composições de transporte nos serviços da
                # composição principal (o slug ficou do comportamento antigo).
                "slug": "gerar-servicos-transporte",
                "name": "Importar transportes nos serviços",
                "method": "POST",
                "path": "/budgets/{budget_id}/transports/services",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            # FIT (UC9): método, trechos com VMD e centros urbanos; o
            # budget-engine calcula o FIT e o repassa às composições marcadas
            # (fit_applies em atualizar-composicao-orcamento).
            {
                "slug": "consultar-fit-orcamento",
                "name": "Consultar FIT do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/fit",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "gravar-fit-orcamento",
                "name": "Gravar FIT do orçamento",
                "method": "PUT",
                "path": "/budgets/{budget_id}/fit",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names(
                        "method", "base_year", "target_year", "growth_rate", "stretches", "urban_centers",
                    ),
                },
            },
            # Mobilização e desmobilização de equipamentos (UC16): rota da
            # base até a obra e, por equipamento, quantidade, modo e
            # transportador.
            {
                "slug": "consultar-mobilizacao-orcamento",
                "name": "Consultar mobilização de equipamentos do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/mobilization",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id"), "query": same_names("refresh")},
            },
            {
                "slug": "gravar-mobilizacao-orcamento",
                "name": "Gravar mobilização de equipamentos do orçamento",
                "method": "PUT",
                "path": "/budgets/{budget_id}/mobilization",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names(
                        "origin", "supplier_location_id", "destination", "km_ln", "km_rp", "km_pv",
                        "speed_ln", "speed_rp", "speed_pv", "loading_hours", "default_transporter_code",
                        "equipments",
                    ),
                },
            },
            # Instalação de canteiro: quantitativos físicos (instalações e
            # áreas) do orçamento.
            {
                "slug": "consultar-canteiro",
                "name": "Consultar canteiro do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/canteiro",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "atualizar-canteiro",
                "name": "Atualizar canteiro do orçamento",
                "method": "PUT",
                "path": "/budgets/{budget_id}/canteiro",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names(
                        "manual_segment_length_km", "installations", "cmcc", "cmcc_source", "container_life_months",
                        "manual_cp", "site_latitude", "site_longitude",
                    ),
                },
            },
            # Mapa do canteiro de obras (o mesmo ponto no canteiro, nos
            # asfálticos e no NER), com as estações do NER e as origens.
            {
                "slug": "consultar-mapa-canteiro",
                "name": "Consultar mapa do canteiro de obras",
                "method": "GET",
                "path": "/budgets/{budget_id}/site-map",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            # Composição do canteiro (Equação 16 do Manual de Custos, Vol. 06).
            {
                "slug": "criar-composicao-canteiro",
                "name": "Criar composição do canteiro",
                "method": "POST",
                "path": "/budgets/{budget_id}/canteiro/composition",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            # Administração local de conservação rodoviária (Manual de Custos,
            # Vol. 07): dimensionamento, estimativa da mão de obra e composição.
            {
                "slug": "consultar-administracao-local",
                "name": "Consultar administração local do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/local-administration",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "atualizar-administracao-local",
                "name": "Atualizar administração local do orçamento",
                "method": "PUT",
                "path": "/budgets/{budget_id}/local-administration",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names(
                        "dual_carriageway_km", "third_lane_km", "manual_lane_km", "workers_source", "manual_workers",
                        "workers_basis", "adjustments", "extras", "controls",
                    ),
                },
            },
            {
                "slug": "estimar-mao-de-obra-administracao-local",
                "name": "Estimar mão de obra para a administração local",
                "method": "POST",
                "path": "/budgets/{budget_id}/local-administration/workforce",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "criar-composicao-administracao-local",
                "name": "Criar composição da administração local",
                "method": "POST",
                "path": "/budgets/{budget_id}/local-administration/composition",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            # Relatórios do orçamento (planilha XLSX): gerados em segundo
            # plano; o arquivo volta em base64. Só leem o orçamento, então o
            # Revisor também gera (escopo de leitura).
            {
                "slug": "criar-relatorio-orcamento",
                "name": "Gerar relatório do orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/reports",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id"), "body": same_names("sections")},
            },
            {
                "slug": "listar-relatorios-orcamento",
                "name": "Listar relatórios do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/reports",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "consultar-relatorio",
                "name": "Consultar relatório",
                "method": "GET",
                "path": "/reports/{report_id}",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("report_id")},
            },
            {
                "slug": "baixar-relatorio",
                "name": "Baixar arquivo do relatório",
                "method": "GET",
                "path": "/reports/{report_id}/file",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("report_id")},
            },
            {
                "slug": "excluir-relatorio",
                "name": "Excluir relatório",
                "method": "DELETE",
                "path": "/reports/{report_id}",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("report_id")},
            },
            # Vínculo material asfáltico do SICRO → produto da ANP, feito
            # pelo usuário em cada orçamento (app anp do budget-engine).
            {
                "slug": "consultar-materiais-anp-orcamento",
                "name": "Consultar vínculo dos materiais asfálticos SICRO → ANP",
                "method": "GET",
                "path": "/budgets/{budget_id}/anp-materials",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "gravar-materiais-anp-orcamento",
                "name": "Gravar vínculo dos materiais asfálticos SICRO → ANP",
                "method": "PUT",
                "path": "/budgets/{budget_id}/anp-materials",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names("materials")},
            },
            # Materiais asfálticos do orçamento (UC11): preço posto na obra
            # por origem, BDI e série do reajuste, km de cada origem.
            {
                "slug": "consultar-materiais-asfalticos",
                "name": "Consultar materiais asfálticos do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/asphalt-materials",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "atualizar-materiais-asfalticos",
                "name": "Atualizar materiais asfálticos do orçamento",
                "method": "PATCH",
                "path": "/budgets/{budget_id}/asphalt-materials",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names(
                        "budget_bdi_id",
                        # Portaria DNIT 1977/2017: séries do reajuste da
                        # aquisição (CAP, ADP, emulsão) e do transporte
                        # (Pavimentação); PIS e COFINS da aquisição.
                        "index_cap_id",
                        "index_adp_id",
                        "index_emulsion_id",
                        "index_transport_id",
                        "pis_percent",
                        "cofins_percent",
                        "destination",
                        "destination_uf",
                        "icms_regime",
                        "destination_latitude",
                        "destination_longitude",
                        "route_factor",
                    ),
                },
            },
            {
                "slug": "gravar-rotas-materiais-asfalticos",
                "name": "Gravar distâncias das origens de materiais asfálticos",
                "method": "PUT",
                "path": "/budgets/{budget_id}/asphalt-materials/routes",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names("routes")},
            },
            {
                # Composição auxiliar com o transporte calculado e a principal
                # (material + auxiliar) num serviço com fator e BDI.
                "slug": "criar-composicoes-materiais-asfalticos",
                "name": "Criar composições de aquisição e de transporte de material asfáltico",
                "method": "POST",
                "path": "/budgets/{budget_id}/asphalt-materials/compositions",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id"),
                    "body": same_names(
                        "material_code", "kind", "factor", "budget_bdi_id", "service_id", "new_service"
                    ),
                },
            },
            {
                "slug": "excluir-cronograma",
                "name": "Excluir cronograma físico-financeiro",
                "method": "DELETE",
                "path": "/budgets/{budget_id}/schedule",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id")},
            },
            # Cotação de materiais (UC8): cotações dos fornecedores e a pesquisa
            # de preços do orçamento, comparadas com o preço SICRO.
            {
                "slug": "listar-cotacoes",
                "name": "Listar cotações de materiais",
                "method": "GET",
                "path": "/quotations",
                "scopes": ["quotations:quotations:read"],
                "schema": {
                    "query": same_names(
                        "material_code", "supplier_id", "supplier_location_id", "status", "search",
                        "compare_uf", "compare_data_base",
                    )  # fmt: skip
                },
            },
            {
                "slug": "criar-cotacao",
                "name": "Criar cotação de material",
                "method": "POST",
                "path": "/quotations",
                "scopes": ["quotations:quotations:create"],
                "schema": {"body": same_names(*QUOTATION_FIELDS)},
            },
            {
                "slug": "consultar-cotacao",
                "name": "Consultar cotação de material",
                "method": "GET",
                "path": "/quotations/{quotation_id}",
                "scopes": ["quotations:quotations:read"],
                "schema": {"path": same_names("quotation_id")},
            },
            {
                "slug": "atualizar-cotacao",
                "name": "Atualizar cotação de material",
                "method": "PATCH",
                "path": "/quotations/{quotation_id}",
                "scopes": ["quotations:quotations:update"],
                "schema": {
                    "path": same_names("quotation_id"),
                    "body": same_names(
                        "quoted_at", "valid_until", "unit_price", "unit", "status", "source_document", "notes",
                        "adjustment_index_id", "unit_conversion_factor",
                    ),
                },
            },
            {
                "slug": "excluir-cotacao",
                "name": "Excluir cotação de material",
                "method": "DELETE",
                "path": "/quotations/{quotation_id}",
                "scopes": ["quotations:quotations:delete"],
                "schema": {"path": same_names("quotation_id")},
            },
            {
                "slug": "listar-cotacoes-orcamento",
                "name": "Listar cotações do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/quotations",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "vincular-cotacao-orcamento",
                "name": "Usar cotação no orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/quotations",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names("quotation_id", "notes")},
            },
            {
                "slug": "desvincular-cotacao-orcamento",
                "name": "Tirar cotação do orçamento",
                "method": "DELETE",
                "path": "/budgets/{budget_id}/quotations/{link_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id", "link_id")},
            },
            {
                # Frete da cotação até a obra (UC-8b): destino e km por via.
                "slug": "atualizar-frete-cotacao-orcamento",
                "name": "Atualizar frete da cotação no orçamento",
                "method": "PATCH",
                "path": "/budgets/{budget_id}/quotations/{link_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {
                    "path": same_names("budget_id", "link_id"),
                    "body": same_names("destination", "km"),
                },
            },
            # BDI -----------------------------------------------------------
            {
                "slug": "listar-bdis",
                "name": "Listar BDIs",
                "method": "GET",
                "path": "/bdi",
                "scopes": ["bdi:read"],
                "schema": {},
            },
            {
                "slug": "listar-metodos-bdi",
                "name": "Listar métodos de BDI",
                "method": "GET",
                "path": "/bdi/methods",
                "scopes": ["bdi:read"],
                "schema": {},
            },
            {
                "slug": "criar-metodo-bdi",
                "name": "Criar método de BDI",
                "method": "POST",
                "path": "/bdi/methods",
                "scopes": ["bdi:create"],
                "schema": {"body": same_names("method")},
            },
            {
                "slug": "consultar-bdi",
                "name": "Consultar BDI",
                "method": "GET",
                "path": "/bdi/{bdi_id}",
                "scopes": ["bdi:read"],
                "schema": {"path": same_names("bdi_id")},
            },
            {
                "slug": "criar-bdi",
                "name": "Criar BDI",
                "method": "POST",
                "path": "/bdi",
                "scopes": ["bdi:create"],
                "schema": {"body": same_names("name", "slug", "method_id", "observation", "quotas")},
            },
            {
                "slug": "atualizar-bdi",
                "name": "Atualizar BDI",
                "method": "PUT",
                "path": "/bdi/{bdi_id}",
                "scopes": ["bdi:update"],
                "schema": {
                    "path": same_names("bdi_id"),
                    "body": same_names("name", "slug", "method_id", "observation", "quotas"),
                },
            },
            {
                "slug": "excluir-bdi",
                "name": "Excluir BDI",
                "method": "DELETE",
                "path": "/bdi/{bdi_id}",
                "scopes": ["bdi:delete"],
                "schema": {"path": same_names("bdi_id")},
            },
            # Calcula o BDI das parcelas, sem gravar (tela de BDI, UC5).
            {
                "slug": "calcular-bdi",
                "name": "Calcular BDI",
                "method": "POST",
                "path": "/bdi/calculate",
                "scopes": ["bdi:read"],
                "schema": {"body": same_names("quotas")},
            },
            # Ocorrências de materiais --------------------------------------
            {
                "slug": "listar-fornecedores",
                "name": "Listar fornecedores",
                "method": "GET",
                "path": "/occurrences/suppliers",
                "scopes": ["occurrences:suppliers:read"],
                "schema": {"query": same_names("include_inactive")},
            },
            # Cadastro de fornecedores e locais pela tela (UC15). Excluir
            # desativa: cotações e rotas antigas continuam apontando para eles.
            {
                "slug": "consultar-fornecedor",
                "name": "Consultar fornecedor",
                "method": "GET",
                "path": "/occurrences/suppliers/{supplier_id}",
                "scopes": ["occurrences:suppliers:read"],
                "schema": {"path": same_names("supplier_id")},
            },
            {
                "slug": "criar-fornecedor",
                "name": "Criar fornecedor",
                "method": "POST",
                "path": "/occurrences/suppliers",
                "scopes": ["occurrences:suppliers:create"],
                "schema": {"body": same_names(*SUPPLIER_FIELDS)},
            },
            {
                "slug": "atualizar-fornecedor",
                "name": "Atualizar fornecedor",
                "method": "PATCH",
                "path": "/occurrences/suppliers/{supplier_id}",
                "scopes": ["occurrences:suppliers:update"],
                "schema": {"path": same_names("supplier_id"), "body": same_names(*SUPPLIER_FIELDS)},
            },
            {
                "slug": "desativar-fornecedor",
                "name": "Desativar fornecedor",
                "method": "DELETE",
                "path": "/occurrences/suppliers/{supplier_id}",
                "scopes": ["occurrences:suppliers:delete"],
                "schema": {"path": same_names("supplier_id")},
            },
            {
                "slug": "listar-naturezas",
                "name": "Listar naturezas dos locais",
                "method": "GET",
                "path": "/occurrences/natures",
                "scopes": ["occurrences:locations:read"],
                "schema": {},
            },
            {
                "slug": "criar-local",
                "name": "Criar local de fornecimento",
                "method": "POST",
                "path": "/occurrences/locations",
                "scopes": ["occurrences:locations:create"],
                "schema": {"body": same_names(*LOCATION_FIELDS)},
            },
            {
                "slug": "atualizar-local",
                "name": "Atualizar local de fornecimento",
                "method": "PATCH",
                "path": "/occurrences/locations/{location_id}",
                "scopes": ["occurrences:locations:update"],
                "schema": {"path": same_names("location_id"), "body": same_names(*LOCATION_FIELDS)},
            },
            {
                "slug": "desativar-local",
                "name": "Desativar local de fornecimento",
                "method": "DELETE",
                "path": "/occurrences/locations/{location_id}",
                "scopes": ["occurrences:locations:delete"],
                "schema": {"path": same_names("location_id")},
            },
            {
                "slug": "listar-locais",
                "name": "Listar locais de fornecimento",
                "method": "GET",
                "path": "/occurrences/locations",
                "scopes": ["occurrences:locations:read"],
                "schema": {
                    "query": same_names(
                        "supplier_id", "state", "municipality", "material_id", "nature_id", "material_status"
                    )
                },
            },
            {
                "slug": "consultar-local",
                "name": "Consultar local de fornecimento",
                "method": "GET",
                "path": "/occurrences/locations/{location_id}",
                "scopes": ["occurrences:locations:read"],
                "schema": {"path": same_names("location_id")},
            },
            # Projetos (UC-01) ------------------------------------------------
            *crud_operations(
                singular="projeto",
                plural="projetos",
                label="projeto",
                list_path="/projects",
                item_path="/projects/{project_id}",
                id_name="project_id",
                scope="budgets:projects",
                fields=PROJECT_FIELDS,
            ),
            # Orçamentos (UC-01) ----------------------------------------------
            {
                "slug": "listar-orcamentos",
                "name": "Listar orçamentos do projeto",
                "method": "GET",
                "path": "/projects/{project_id}/budgets",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("project_id")},
            },
            {
                "slug": "criar-orcamento",
                "name": "Criar orçamento",
                "method": "POST",
                "path": "/projects/{project_id}/budgets",
                "scopes": ["budgets:budgets:create"],
                "schema": {"path": same_names("project_id"), "body": same_names(*BUDGET_FIELDS)},
            },
            {
                "slug": "consultar-orcamento",
                "name": "Consultar orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "atualizar-orcamento",
                "name": "Atualizar orçamento",
                "method": "PATCH",
                "path": "/budgets/{budget_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names(*BUDGET_FIELDS)},
            },
            {
                "slug": "excluir-orcamento",
                "name": "Excluir orçamento",
                "method": "DELETE",
                "path": "/budgets/{budget_id}",
                "scopes": ["budgets:budgets:delete"],
                "schema": {"path": same_names("budget_id")},
            },
            # Serviços e composições do orçamento (UC-01) -----------------------
            {
                "slug": "criar-servico",
                "name": "Criar serviço do orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/services",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names(*SERVICE_FIELDS)},
            },
            {
                "slug": "atualizar-servico",
                "name": "Atualizar serviço do orçamento",
                "method": "PATCH",
                "path": "/services/{service_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("service_id"), "body": same_names(*SERVICE_FIELDS)},
            },
            {
                "slug": "excluir-servico",
                "name": "Excluir serviço do orçamento",
                "method": "DELETE",
                "path": "/services/{service_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("service_id")},
            },
            {
                "slug": "adicionar-composicao",
                "name": "Adicionar composição ao serviço",
                "method": "POST",
                "path": "/services/{service_id}/compositions",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("service_id"), "body": same_names(*BUDGET_COMPOSITION_FIELDS)},
            },
            {
                "slug": "atualizar-composicao-orcamento",
                "name": "Atualizar composição do orçamento",
                "method": "PATCH",
                "path": "/budget-compositions/{budget_composition_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_composition_id"), "body": same_names(*BUDGET_COMPOSITION_FIELDS)},
            },
            {
                "slug": "remover-composicao",
                "name": "Remover composição do orçamento",
                "method": "DELETE",
                "path": "/budget-compositions/{budget_composition_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_composition_id")},
            },
            # BDIs do orçamento -----------------------------------------------
            {
                "slug": "listar-bdis-orcamento",
                "name": "Listar BDIs do orçamento",
                "method": "GET",
                "path": "/budgets/{budget_id}/bdis",
                "scopes": ["budgets:budgets:read"],
                "schema": {"path": same_names("budget_id")},
            },
            {
                "slug": "vincular-bdi-orcamento",
                "name": "Vincular BDI ao orçamento",
                "method": "POST",
                "path": "/budgets/{budget_id}/bdis",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_id"), "body": same_names("bdi_id")},
            },
            {
                "slug": "desvincular-bdi-orcamento",
                "name": "Desvincular BDI do orçamento",
                "method": "DELETE",
                "path": "/budget-bdis/{budget_bdi_id}",
                "scopes": ["budgets:budgets:update"],
                "schema": {"path": same_names("budget_bdi_id")},
            },
            # Orçamento -------------------------------------------------------
            {
                "slug": "calcular-orcamento",
                "name": "Calcular orçamento",
                "method": "POST",
                "path": "/budgets/calculate",
                "scopes": ["budgets:calculate"],
                "schema": {
                    "body": same_names(
                        "budget_id", "project_id", "source_file_uf", "methodology", "type_system",
                        "monetary_base_date", "services",
                    )  # fmt: skip
                },
            },
        ],
    },
]

# Operações que saíram de uma integração: ficam desativadas (o endpoint
# técnico também), para um banco já configurado não continuar a expô-las.
RETIRED_OPERATIONS = [
    # As estações do NER passaram do budget-engine para o pricebook-engine.
    ("budget-engine", "listar-estacoes-pluviometricas"),
]

# Serviço consumidor -> (variável do .env dele, operações que pode chamar).
SERVICES = {
    "pricebook-engine": {
        "name": "Pricebook Engine",
        "env": "MANIFOLD_SERVICE_TOKEN",
        "calls": [("composition-engine", "calcular-composicao")],
        "audience": "pricebook-engine",
    },
    "composition-engine": {
        "name": "Composition Engine",
        "env": "MANIFOLD_API_TOKEN",
        "calls": [
            ("pricebook-engine", "buscar-composicoes"),
            ("pricebook-engine", "buscar-atividades-composicao"),
            ("pricebook-engine", "buscar-transportes-composicao"),
            ("pricebook-engine", "buscar-valores-monetarios"),
        ],
        "audience": "composition-engine",
    },
    # O composition-engine só aceita o JWT do Manifold: o calcular-orcamento
    # do budget-engine calcula cada composição por este gateway, e a curva
    # ABC de insumos valoriza os insumos de cada uma. O cálculo do NER lê
    # as estações pluviométricas do pricebook-engine, e as cotações de
    # materiais, os preços SICRO, os índices de reajustamento e as massas e
    # transportes dos materiais (frete até a obra).
    "budget-engine": {
        "name": "Budget Engine",
        "env": "MANIFOLD_API_TOKEN",
        "calls": [
            ("composition-engine", "calcular-composicao"),
            ("composition-engine", "calcular-composicoes-lote"),
            ("composition-engine", "valorizar-insumos-composicao"),
            ("composition-engine", "valorizar-insumos-composicoes-lote"),
            # Relatórios: marcha de cálculo de cada composição (principais e auxiliares).
            ("composition-engine", "calcular-detalhe-composicao"),
            ("composition-engine", "fatores-transporte-composicao"),
            ("composition-engine", "fatores-transporte-composicao-orcamento"),
            ("pricebook-engine", "listar-estacoes-pluviometricas"),
            ("pricebook-engine", "buscar-valores-monetarios"),
            ("pricebook-engine", "listar-indices-reajustamento"),
            ("pricebook-engine", "buscar-valores-indices"),
            # Frete da cotação posta na obra (UC-8b).
            ("pricebook-engine", "buscar-massas-unitarias"),
            # Cópia da estrutura de composição para o orçamento (13, passo 2).
            ("pricebook-engine", "buscar-composicoes"),
            # Materiais asfálticos (UC-11).
            ("pricebook-engine", "buscar-origens-asfalticas"),
            ("pricebook-engine", "buscar-materiais-asfalticos-sicro"),
            ("pricebook-engine", "buscar-produtos-asfalticos-anp"),
            ("pricebook-engine", "buscar-precos-asfalticos-anp"),
            ("pricebook-engine", "buscar-aliquotas-icms"),
            ("pricebook-engine", "buscar-aliquotas-icms-interestaduais"),
            # Código de item próprio não pode existir no SICRO (UC-19).
            ("pricebook-engine", "buscar-itens"),
            # Canteiro: a gravação confere as instalações com o catálogo.
            ("pricebook-engine", "listar-instalacoes-canteiro"),
        ],
        "audience": "budget-engine",
    },
}




# Grupos de usuários e as operações que cada um recebe por padrão. A
# sincronização cria o grupo que falta com todas as operações dele e, nas
# seguintes, só acrescenta as operações novas: o que o admin tirar de um
# grupo não volta.
#
# - Orçamentista: tudo.
# - Revisor: lê tudo (inclusive os cálculos, que são POST) e comenta.
# - Cotador: só cotações, o cadastro de fornecedores e locais e as leituras
#   que a tela de cotações usa; não vê orçamentos.
REVIEWER_EXTRA = {
    ("budget-engine", "calcular-orcamento"),
    ("budget-engine", "calcular-bdi"),
    ("budget-engine", "criar-comentario-orcamento"),
    ("budget-engine", "criar-relatorio-orcamento"),
    ("budget-engine", "excluir-relatorio"),
    ("composition-engine", "calcular-composicao"),
    ("composition-engine", "calcular-detalhe-composicao"),
    ("composition-engine", "valorizar-insumos-composicao"),
}
REVIEWER_EXCLUDED = {
    ("budget-engine", "listar-cotacoes-orcamento"),
}
QUOTER_OPERATIONS = {
    ("budget-engine", "listar-cotacoes"),
    ("budget-engine", "criar-cotacao"),
    ("budget-engine", "consultar-cotacao"),
    ("budget-engine", "atualizar-cotacao"),
    ("budget-engine", "excluir-cotacao"),
    ("budget-engine", "listar-fornecedores"),
    ("budget-engine", "listar-locais"),
    ("budget-engine", "consultar-local"),
    # Cadastro de fornecedores e locais (UC15).
    ("budget-engine", "consultar-fornecedor"),
    ("budget-engine", "criar-fornecedor"),
    ("budget-engine", "atualizar-fornecedor"),
    ("budget-engine", "desativar-fornecedor"),
    ("budget-engine", "listar-naturezas"),
    ("budget-engine", "criar-local"),
    ("budget-engine", "atualizar-local"),
    ("budget-engine", "desativar-local"),
    ("pricebook-engine", "listar-indices-reajustamento"),
    ("pricebook-engine", "buscar-valores-indices"),
    ("pricebook-engine", "buscar-massas-unitarias"),
    ("pricebook-engine", "buscar-itens"),
    ("pricebook-engine", "buscar-valores-monetarios"),
    ("pricebook-engine", "listar-arquivos-base"),
}
USER_GROUPS = ("Orçamentista", "Revisor", "Cotador")


def default_groups(integration_slug: str, op: dict) -> list[str]:
    key = (integration_slug, op["slug"])
    groups = ["Orçamentista"]
    if (op["method"] == "GET" or key in REVIEWER_EXTRA) and key not in REVIEWER_EXCLUDED:
        groups.append("Revisor")
    if key in QUOTER_OPERATIONS:
        groups.append("Cotador")
    return groups


def configure(
    urls: EnvironmentUrls, *, log: Callable[[str], None] = print, create_tokens: bool = True
) -> dict[str, str]:
    """Cria ou corrige tudo; devolve os tokens gerados agora (serviço → token).

    Com create_tokens=False (comando sincronizar_integracoes, rodado no
    deploy) nenhum token é gerado: o serviço sem credencial ativa só é
    avisado no log, porque o token não teria onde aparecer.
    """
    from django.db import transaction

    from apps.integrations.models import AuthenticationType, Integration, IntegrationOperation
    from apps.integrations.services import technical_endpoints
    from django.contrib.auth.models import Group

    from apps.security.models import (
        GroupTechnicalEndpoint,
        JwtSigningKey,
        Service,
        ServiceCredential,
        ServiceTechnicalEndpoint,
    )
    from apps.security.services.jwt_keys import JwtSigningKeyService
    from apps.security.services.service_credentials import ServiceCredentialService

    tokens = {}
    with transaction.atomic():
        # 1. Chave de assinatura -----------------------------------------
        if JwtSigningKey.objects.filter(enabled=True, retired_at__isnull=True).exists():
            log("[chave] já existe uma chave de assinatura ativa")
        else:
            key = JwtSigningKeyService.generate()
            log(f"[chave] criada: {key.kid}")

        # 2 e 3. Integrações, operações e endpoints técnicos ----------------
        operations = {}
        new_operations = set()
        defaults_by_operation = {}
        for spec in INTEGRATIONS:
            renamed_from = None
            if not Integration.objects.filter(slug=spec["slug"]).exists():
                old = Integration.objects.filter(slug__in=spec.get("old_slugs", [])).first()
                if old is not None:
                    renamed_from = old.slug
                    old.slug = spec["slug"]
                    old.save(update_fields=["slug"])
            integration, created = Integration.objects.update_or_create(
                slug=spec["slug"],
                defaults={
                    "name": spec["name"],
                    "base_url": urls.for_integration(spec["url"]),
                    "authentication_type": AuthenticationType.MANIFOLD_JWT,
                    "timeout": spec["timeout"],
                    "enabled": True,
                },
            )
            log(f"[integração] {integration.slug} -> {integration.base_url} ({'criada' if created else 'atualizada'})")
            if renamed_from:
                technical_endpoints.rename_integration(integration, renamed_from)
                log(f"  (antes: {renamed_from}; endpoints técnicos e autorizações movidos)")
            for op in spec["operations"]:
                schema = {
                    "authentication": {"audience": spec["audience"], "scopes": op["scopes"]},
                    **op["schema"],
                }
                if spec.get("forward_client_errors"):
                    schema["forward_client_errors"] = True
                operation, created = IntegrationOperation.objects.update_or_create(
                    integration=integration,
                    slug=op["slug"],
                    defaults={
                        "name": op["name"],
                        "http_method": op["method"],
                        "path": op["path"],
                        "request_schema": schema,
                        "enabled": True,
                    },
                )
                endpoint, _ = technical_endpoints.sync(operation)
                operations[(spec["slug"], op["slug"])] = endpoint
                defaults_by_operation[(spec["slug"], op["slug"])] = default_groups(spec["slug"], op)
                if created:
                    new_operations.add((spec["slug"], op["slug"]))
                log(f"  [operação] {op['method']} {endpoint.path} -> {op['path']} (scopes {', '.join(op['scopes'])})")

        for integration_slug, operation_slug in RETIRED_OPERATIONS:
            retired = IntegrationOperation.objects.filter(
                integration__slug=integration_slug, slug=operation_slug, enabled=True
            ).first()
            if retired is not None:
                retired.enabled = False
                retired.save(update_fields=["enabled"])
                technical_endpoints.sync(retired)
                log(f"  [operação desativada] {integration_slug}/{operation_slug}")

        # 4 e 5. Serviços, autorizações e tokens ---------------------------
        for slug, spec in SERVICES.items():
            service = Service.objects.filter(slug=slug).first()
            if service is None:
                service = Service(name=spec["name"], slug=slug)
                service.save()
            if not service.enabled:
                service.enabled = True
                service.save(update_fields=["enabled"])
            log(f"[serviço] {service.slug}")
            for integration_slug, operation_slug in spec["calls"]:
                endpoint = operations[(integration_slug, operation_slug)]
                link, _ = ServiceTechnicalEndpoint.objects.get_or_create(service=service, endpoint=endpoint)
                if not link.enabled:
                    link.enabled = True
                    link.save(update_fields=["enabled"])
                log(f"  [pode chamar] {endpoint}")
            if ServiceCredential.objects.filter(service=service, enabled=True).exists():
                log("  [token] já tem credencial ativa (perdeu o token? admin › Service credentials › Trocar token)")
            elif not create_tokens:
                log("  [token] SEM credencial ativa: gere pelo admin (Ambiente › Sincronizar integrações)")
            else:
                _, token = ServiceCredentialService.create(name="Ambiente local", service=service)
                tokens[slug] = token

        # 6. Grupos de usuários (Orçamentista, Revisor, Cotador) ----------
        for name in USER_GROUPS:
            group, created = Group.objects.get_or_create(name=name)
            keys = [
                key
                for key, groups in defaults_by_operation.items()
                if name in groups and (created or key in new_operations)
            ]
            added = 0
            for key in keys:
                _, linked = GroupTechnicalEndpoint.objects.get_or_create(group=group, endpoint=operations[key])
                added += int(linked)
            total = GroupTechnicalEndpoint.objects.filter(group=group).count()
            log(f"[grupo] {name}: {'criado, ' if created else ''}{added} operação(ões) nova(s), {total} no total")
    return tokens


def env_lines(urls: EnvironmentUrls, tokens: dict[str, str]) -> list[str]:
    """Linhas para o .env de cada motor; token só para quem ganhou um agora."""
    lines = []
    for slug, spec in SERVICES.items():
        lines.append(f"# .env do {slug}")
        lines.append(f"MANIFOLD_API_BASE_URL={urls.manifold}")
        if slug in tokens:
            lines.append(f"{spec['env']}={tokens[slug]}")
        else:
            lines.append(f"# {spec['env']}: mantenha o token atual (nenhum novo foi gerado)")
        lines.append(f"MANIFOLD_JWKS_URL={urls.manifold}/.well-known/jwks.json")
        lines.append("MANIFOLD_JWT_ISSUER=manifold-api")
        lines.append(f"MANIFOLD_JWT_AUDIENCE={spec['audience']}")
        lines.append("")
    return lines
