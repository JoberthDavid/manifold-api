# Operações Manifold — administração local

Dimensionamento da administração local de conservação rodoviária (Manual de Custos, Vol. 07) no budget-engine. As operações estão em `apps/integrations/environment_setup.py`: `sincronizar_integracoes` (rodado pelo `atualizar.sh` da VPS) cria as operações e os TechnicalEndpoints.

| Operação pública (`budget-engine/`) | Método | Path no serviço | Escopo |
|---|---|---|---|
| `consultar-administracao-local` | GET | `/budgets/{budget_id}/local-administration` | `budgets:budgets:read` |
| `atualizar-administracao-local` | PUT | `/budgets/{budget_id}/local-administration` | `budgets:budgets:update` |
| `estimar-mao-de-obra-administracao-local` | POST | `/budgets/{budget_id}/local-administration/workforce` | `budgets:budgets:update` |
| `criar-composicao-administracao-local` | POST | `/budgets/{budget_id}/local-administration/composition` | `budgets:budgets:update` |

O Orçamentista recebe as quatro; o Revisor, só a consulta.
