"""
Configura do zero, no manifold-api, as integrações usadas pelo eng-app e
pelos motores (por exemplo, depois de apagar o banco local):

    pricebook-engine ──▶ Manifold ──▶ composition-engine   (calcular composição)
    composition-engine ──▶ Manifold ──▶ pricebook-engine   (ler composições e preços)
    budget-engine ──▶ Manifold ──▶ composition-engine      (recalcular o orçamento)
    budget-engine ──▶ Manifold ──▶ pricebook-engine        (estações do NER, preços SICRO e índices das cotações)
    eng-app ──▶ Manifold ──▶ budget-engine                 (orçamentos, BDI, NER, ocorrências, cotações)
    eng-app ──▶ Manifold ──▶ pricebook-engine              (catálogo SICRO, estações do NER)

Rode na pasta do manifold-api, depois do migrate:

    python manage.py shell < scripts/configurar_ambiente_local.py

O que ele faz (pode rodar de novo: cria o que falta e corrige o resto):

1. chave de assinatura dos JWT (se não houver nenhuma ativa);
2. integrações "composition-engine", "pricebook-engine" e "budget-engine", com JWT
   interno do Manifold, e as operações de cada uma, com audience e
   scopes (uma integração antiga com slug "scraper" é renomeada);
3. o endpoint técnico de cada operação;
4. os serviços consumidores, "pricebook-engine", "composition-engine" e
   "budget-engine", e o que cada um pode chamar;
5. um token para cada serviço, só se ele ainda não tiver um ativo. O
   token aparece UMA vez, no fim, junto com as linhas para o .env de
   cada projeto. Perdeu? No admin, Service credentials › Trocar token.

Os nomes das operações são em português (listar-, consultar-, criar-,
atualizar-, excluir-, buscar-, calcular-). Não cobre outras integrações
(VGEO etc.): cadastre-as pelo admin ou pelos procedimentos em
docs/integrations.

A lógica fica em apps/integrations/environment_setup.py; no admin, o
mesmo processo está em Integrações › Ambiente › Sincronizar integrações,
com os endereços gravados no banco.

Os endereços padrão são os locais. Em produção (ou com outras portas),
passe os endereços por variáveis de ambiente, sem barra no fim:

    CONFIG_MANIFOLD_URL=https://manifold-api-production.up.railway.app \
    CONFIG_PRICEBOOK_URL=https://pricebook-engine-production.up.railway.app \
    CONFIG_COMPOSITION_ENGINE_URL=https://composition-engine-production.up.railway.app \
    CONFIG_BUDGET_ENGINE_URL=https://budget-engine-production.up.railway.app \
    python manage.py shell < scripts/configurar_ambiente_local.py

(passo a passo em docs/deploy.md).
"""

from apps.integrations.environment_setup import EnvironmentUrls, configure, env_lines

URLS = EnvironmentUrls.from_env()
TOKENS = configure(URLS)

print()
print("=" * 72)
for line in env_lines(URLS, TOKENS):
    print(line)
if TOKENS:
    print("Os tokens acima aparecem só agora. Depois de colar, reinicie os serviços.")
print("=" * 72)
