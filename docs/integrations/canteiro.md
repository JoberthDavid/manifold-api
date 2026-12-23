# Operações Manifold — instalação de canteiro

O código dos engines expõe as rotas abaixo. As operações (consultar, atualizar e `criar-composicao-canteiro`, POST que cria a composição pela Equação 16) estão em `apps/integrations/environment_setup.py`: `sincronizar_integracoes` (rodado pelo `atualizar.sh` da VPS) cria as operações e os TechnicalEndpoints.

| Operação pública | Método | Path no serviço | Audiência | Escopo |
|---|---|---|---|---|
| `budget-engine/consultar-canteiro` | GET | `/budgets/{budget_id}/canteiro` | `budget-engine` | `budgets:budgets:read` |
| `budget-engine/atualizar-canteiro` | PUT | `/budgets/{budget_id}/canteiro` | `budget-engine` | `budgets:budgets:update` |
| `pricebook-engine/listar-instalacoes-canteiro` | GET | `/canteiros/instalacoes/` | `pricebook-engine` | `sicro:read` |

O GET do budget recebe `budget_id` na query string. O PUT recebe `budget_id`, `manual_segment_length_km` e a lista de instalações no corpo. O GET do pricebook recebe `nature=ROAD_MAINTENANCE` e retorna paginação DRF (`results`).

Use os schemas de autenticação padrão das integrações existentes: `authentication.audience` e `authentication.scopes` devem corresponder à tabela. Defina cada TechnicalEndpoint com o mesmo método e slug usado pelo Angular. São operações novas.
