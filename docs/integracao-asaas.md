# Integração Asaas no manifold

Desenho consolidado em 25/12/2026. Nenhuma linha implementada ainda.

## 1. Objetivo

Cobrar o acesso ao sistema por assinatura no Asaas, sem guardar no manifold dados de cobrança (CPF/CNPJ, razão social, endereço, cartão). O manifold guarda só os identificadores do Asaas e a situação de cada assinatura.

## 2. Decisões

| Tema | Decisão |
|---|---|
| Quem paga | Usuário (projetos pessoais) e equipe (projetos da equipe). Cada um é um **domínio** de cobrança independente. |
| Usuário com assinatura própria que entra numa equipe | Mantém a própria assinatura e os próprios projetos, separados dos projetos e da assinatura da equipe. |
| Usuário que sai de uma equipe pagante | Perde na hora o acesso aos projetos da equipe e recebe um aviso. Os projetos pessoais não mudam. |
| Formas de pagamento | Cartão, boleto e Pix. A assinatura é criada pela API, e o cliente escolhe a forma na fatura do Asaas. |
| Plano | Plano único de **R$ 249,00/mês**. Sem plano anual por enquanto; o modelo já fica preparado para outros planos. |
| Teste grátis | 14 dias: na conta pessoal de cada usuário e só na primeira equipe que cada usuário criar. |
| Carência | 7 dias após o vencimento de uma cobrança não paga. |
| Acesso bloqueado | **Só leitura e exportação**: o usuário vê e exporta, mas não cria nem altera nada naquele domínio. |
| Nota fiscal | Emitida automaticamente pelo Asaas, se atender o município da empresa (confirmar com o contador e no sandbox). |
| Usuários atuais | Ganham 14 dias de teste a partir da virada. |
| Liga/desliga | **Chave da cobrança** no admin do manifold, com duas opções independentes: integração e bloqueio (seção 6). Ambas começam desligadas. |

## 3. Domínios de cobrança

O budget-engine já separa os projetos em dois domínios:

- **pessoal:** `team_id` nulo, dono em `owner_user_id`;
- **equipe:** `team_id` preenchido.

Os itens próprios (`own_items`) seguem a mesma regra. A cobrança aproveita essa separação: cada domínio tem a sua conta de cobrança, e o que vale para um projeto é a conta do domínio dele.

| Domínio | Conta de cobrança | Quem assina e cancela |
|---|---|---|
| Pessoal | conta do usuário | o próprio usuário |
| Equipe | conta da equipe | administradores da equipe (`TeamMembership.is_admin`) |

Teste grátis:

- conta pessoal: 14 dias a partir do cadastro do usuário;
- conta de equipe: 14 dias a partir da criação da equipe, **apenas para a primeira equipe criada por cada usuário**, para evitar testes infinitos com equipes novas. As equipes seguintes já começam sem teste.

## 4. Visão geral

```
eng-app ──(1) assinar──▶ manifold ──(2) cria cliente e assinatura──▶ Asaas
   ▲                        │                                          │
   │   (3) link da fatura   │                                          │
   └────────────────────────┘                                          │
 cliente paga na fatura do Asaas (cartão, boleto ou Pix) ◀─────────────┘
                            manifold ◀──(4) webhook (eventos)── Asaas
                            JWT leva os domínios liberados
                            budget-engine libera ou bloqueia a escrita por projeto
```

Onde cada parte fica:

- **manifold:** app novo `apps/billing` (contas, cliente Asaas, webhook). Fora dele, só uma alteração cirúrgica: uma claim a mais em `jwt_claims`.
- **budget-engine:** uma verificação de escrita por domínio, reaproveitando o objeto que já lê as equipes do JWT (`who`).
- **eng-app:** tela de Assinatura, avisos e modo somente leitura.

## 5. Modelo de dados (manifold, apps/billing)

**BillingAccount** (conta de cobrança)

| Campo | Uso |
|---|---|
| id (UUID) | também enviado ao Asaas como `externalReference` |
| owner_user (FK, opcional) | conta pessoal |
| owner_team (FK, opcional) | conta da equipe |
| plan | código do plano (hoje `mensal-249`) |
| status | trial, none (sem assinatura), active, past_due, canceled, blocked |
| trial_ends_at | fim do teste grátis (vazio se não houver) |
| paid_until | até quando o último pagamento cobre |
| grace_until | fim da carência, quando há cobrança vencida |
| asaas_customer_id | id do cliente no Asaas (`cus_...`) |
| asaas_subscription_id | id da assinatura no Asaas (`sub_...`) |
| created_at, updated_at | — |

Restrições: exatamente um entre owner_user e owner_team; uma conta por dono.

**BillingEvent** (registro dos webhooks)

| Campo | Uso |
|---|---|
| asaas_event_id (único) | descarta repetições |
| event | ex.: PAYMENT_CONFIRMED |
| resource_id | id da cobrança ou da assinatura |
| account (FK, opcional) | conta afetada |
| received_at, processed_at | — |
| error | texto curto, se o processamento falhou |

O conteúdo completo do webhook **não** é gravado, porque traz dados do pagador.

**BillingSwitch** (chave da cobrança, uma linha só, como a `PerfSwitch`)

| Campo | Uso |
|---|---|
| integration_enabled | integração com o Asaas ligada |
| enforcement_enabled | bloqueio ligado |
| first_enforced_at | primeira vez que o bloqueio foi ligado (a "virada"); nunca é apagado |
| changed_by, changed_at | quem mudou e quando |

## 6. Chave da cobrança e regra de acesso

### 6.0 Chave no admin

Painel no topo da lista de contas de cobrança, com um botão para cada opção:

| Integração | Bloqueio | Para quê |
|---|---|---|
| desligada | desligado | situação de hoje |
| ligada | desligado | testar ou vender sem bloquear ninguém |
| ligada | ligado | cobrança valendo |

- **Integração:** liga a tela de Assinatura, a criação de clientes e assinaturas no Asaas e o processamento dos webhooks. Desligada, os webhooks só são registrados, sem efeito nas contas. Vale na hora.
- **Bloqueio:** liga o modo somente leitura dos domínios sem conta válida. Chega aos usuários pelo JWT, que vale 5 minutos, então o efeito leva até 5 minutos, sem reiniciar nada.
- Bloqueio ligado com integração desligada é impedido: o cliente seria bloqueado sem ter como pagar. Desligar a integração com o bloqueio ligado também é impedido; desligue o bloqueio antes.
- Desligar a chave **não** cancela nem pausa as assinaturas no Asaas, que continuam cobrando. O painel mostra esse aviso.
- A chave é lida do banco no máximo a cada 5 segundos por processo.
- As chaves secretas do Asaas continuam no `.env` e não aparecem no admin.

### 6.1 Conta válida

Calculada pelas datas no momento da consulta, sem depender de tarefa agendada:

- trial e `agora < trial_ends_at`;
- active e `agora < paid_until`;
- past_due e `agora < grace_until`;
- canceled e `agora < paid_until` (usa até o fim do período pago);
- none (sem assinatura e sem teste): nunca;
- blocked: nunca.

Usuários e equipes que já existiam antes da virada: enquanto a conta estiver em trial, o teste termina no mais tarde entre o seu próprio fim e `first_enforced_at + 14 dias`. Assim os atuais ganham 14 dias a partir da virada sem nenhuma atualização em massa.

Com o bloqueio desligado, toda conta conta como válida. Superusuário e staff têm sempre todos os domínios liberados.

### 6.2 Claim no JWT (manifold)

`jwt_claims` ganha:

```json
"billing": {
  "enforced": true,
  "personal": true,
  "teams": [3, 7],
  "domains": {
    "personal": {"status": "trial", "until": "2027-01-24T10:00:00-03:00"},
    "3": {"status": "active", "until": "2027-02-10T00:00:00-03:00"},
    "7": {"status": "past_due", "until": "2027-01-02T00:00:00-03:00"}
  }
}
```

- `personal`: a conta pessoal é válida;
- `teams`: equipes do usuário cuja conta é válida (subconjunto de `teams`);
- `domains`: situação e data-limite de cada domínio, só para o eng-app mostrar avisos.

Com o bloqueio desligado, a claim é só `{"enforced": false}` e não custa nenhuma consulta.

O login, o 2FA, as sessões e o `can_use` do gateway não mudam: a leitura continua liberada em qualquer situação.

### 6.3 Escrita bloqueada (budget-engine)

Novo método no objeto que já lê o JWT (`who`):

```python
def can_write(self, team_id: int | None) -> bool:
    billing = self.billing
    if not billing.get("enforced") or self.superuser:
        return True
    if team_id is None:
        return bool(billing.get("personal"))
    return team_id in billing.get("teams", [])
```

Usado em toda operação que **cria ou altera** projeto, orçamento, plano de trabalho, item próprio etc. A verificação usa o `team_id` do projeto (ou o informado na criação). Se não puder escrever, a resposta é **402** com o código `assinatura_inativa` e o domínio afetado.

Leitura, cálculo, relatórios e exportação XLSX continuam liberados.

A lista exata das operações de escrita sai do levantamento das views do budget-engine (e dos demais motores que gravem dados por usuário ou equipe) na etapa 3.

## 7. Fluxo de assinatura

1. No eng-app, tela **Assinatura**: o usuário escolhe "meus projetos" ou "projetos da equipe X" (só administradores) e informa CPF/CNPJ, nome ou razão social e e-mail de cobrança.
2. O manifold chama `POST /v3/customers` com esses dados e `externalReference` = id da conta. Guarda só o `cus_...`. O CPF/CNPJ não é gravado nem registrado em log.
3. O manifold chama `POST /v3/subscriptions` com o cliente, R$ 249,00, ciclo mensal, primeiro vencimento e forma de pagamento "perguntar ao cliente", e guarda o `sub_...`.
4. O manifold busca a primeira cobrança da assinatura e devolve o link da fatura. O eng-app abre a fatura do Asaas.
5. A liberação vem pelo webhook, nunca pelo retorno da tela.

Se o teste ainda estiver em curso, o primeiro vencimento é o fim do teste, para o cliente não perder os dias restantes.

Cancelamento: `DELETE /v3/subscriptions/{id}`, a pedido do dono ou de um administrador da equipe. A conta passa a canceled e o acesso continua até `paid_until`.

Os nomes de campos e valores (`externalReference`, a forma "perguntar ao cliente", a listagem de cobranças da assinatura) serão conferidos no sandbox antes de implementar.

## 8. Webhook

Endpoint: `POST /api/billing/asaas/webhook/`, cadastrado no Asaas **com a barra final**, porque o Asaas não segue redirecionamentos 301/302 (o `APPEND_SLASH` do Django faria o webhook falhar).

Recebimento:

1. Compara o cabeçalho `asaas-access-token` com `ASAAS_WEBHOOK_TOKEN` em tempo constante. Se for diferente, responde 401.
2. Se o `id` do evento já existe em BillingEvent, responde 200 e não faz nada.
3. Localiza a conta pela assinatura (`sub_...`) ou pelo `externalReference`.
4. Aplica a regra abaixo, grava o BillingEvent e responde 200. É só uma atualização no banco, então cabe na própria requisição. Se der erro, grava o erro e responde 200 mesmo assim, para não travar a fila do Asaas; a reconciliação diária corrige.

| Evento | Efeito na conta |
|---|---|
| PAYMENT_CONFIRMED | active; paid_until = vencimento da cobrança + 1 ciclo; limpa grace_until |
| PAYMENT_RECEIVED | mesmo efeito, se o anterior não chegou |
| PAYMENT_OVERDUE | past_due; grace_until = vencimento + 7 dias |
| PAYMENT_REFUNDED, PAYMENT_CHARGEBACK_* | blocked |
| SUBSCRIPTION_INACTIVATED, SUBSCRIPTION_DELETED | canceled |
| ACCESS_TOKEN_DISABLED, ACCESS_TOKEN_EXPIRED, ACCESS_TOKEN_EXPIRING_SOON | e-mail de alerta ao administrador |

O acesso é liberado no CONFIRMED, porque o RECEIVED pode chegar até 32 dias depois no cartão.

Reconciliação: comando `sincronizar_assinaturas`, rodado uma vez por dia pelo cron da VPS. Ele consulta no Asaas cada assinatura e corrige o que um webhook perdido deixou errado.

## 9. Mudanças de equipe

- **Usuário sai da equipe:** a equipe some de `teams` e de `billing.teams` no próximo token. O eng-app mostra o aviso "você não faz mais parte da equipe X". Os projetos pessoais e a conta pessoal não mudam.
- **Usuário com assinatura própria entra numa equipe:** nada muda na conta pessoal. Os projetos pessoais seguem a conta pessoal, e os da equipe seguem a conta da equipe.
- **Equipe excluída com assinatura ativa:** a exclusão cancela a assinatura no Asaas antes de apagar a equipe.

## 10. Configuração e operação

Variáveis no `.env` da VPS:

- `ASAAS_BASE_URL`: `https://api-sandbox.asaas.com/v3` no sandbox, `https://api.asaas.com/v3` na produção.
- `ASAAS_API_KEY`: entre **aspas simples**, porque a chave começa com `$` e o docker compose interpreta o `$`. Prefixo `$aact_hmlg_` no sandbox e `$aact_prod_` na produção.
- `ASAAS_WEBHOOK_TOKEN`: de 32 a 255 caracteres, sem espaços, diferente da chave da API.
- `BILLING_PLAN_VALUE=249.00`, `BILLING_TRIAL_DAYS=14`, `BILLING_GRACE_DAYS=7`.

Cliente HTTP: reaproveita a sessão compartilhada do gateway, com os cabeçalhos `access_token` e `User-Agent: orcamentoinfra-manifold` (obrigatório para contas novas).

Comando `testar_asaas`, no estilo do `testar_email`: confirma que a chave pertence ao ambiente configurado.

Admin do manifold: lista de contas com domínio, situação, datas e ids do Asaas; lista de eventos recebidos; ação "Sincronizar com o Asaas" por conta.

Opcional: restringir o endpoint do webhook no nginx aos IPs oficiais do Asaas.

A chave expira depois de 6 meses sem uso; os eventos ACCESS_TOKEN_* avisam antes.

Sandbox:

- a conta de testes é separada da conta de produção (sandbox.asaas.com);
- o webhook é cadastrado separadamente em cada ambiente (limite de 10 por conta);
- o token de ação crítica no sandbox é `000000`.

## 11. eng-app

- Tela **Assinatura** no menu do usuário: um quadro para "meus projetos" e um para cada equipe que ele administra, com situação, datas, botão assinar, link da fatura em aberto e botão cancelar.
- Faixa de aviso no topo durante o teste ("faltam N dias") e na carência ("pagamento pendente").
- **Modo somente leitura** por domínio: lendo `billing` do token, os ícones de novo, editar e excluir ficam desabilitados nos projetos de domínio bloqueado, com um aviso e um link para a Assinatura.
- O interceptor HTTP trata o 402 `assinatura_inativa` como segurança extra e leva à tela de Assinatura.

## 12. LGPD: o que fica onde

| Dado | Asaas | Manifold |
|---|---|---|
| CPF/CNPJ, razão social, endereço | sim | não (só de passagem) |
| Cartão | sim | nunca passa pelo manifold |
| E-mail de cobrança | sim | não |
| Nome de exibição e e-mail de login | não | sim (criptografados, em etapa própria) |
| Ids do cliente e da assinatura | sim | sim |
| Situação e datas da assinatura | sim | sim |
| Conteúdo dos webhooks | — | não |

## 13. Etapas de implementação

1. **manifold, app billing:** modelos, migrations, contas de cobrança (teste para usuários novos e para a primeira equipe de cada usuário; contas para os usuários e equipes atuais), regra de conta válida e claim `billing` no JWT. Chave da cobrança no admin, começando desligada. Testes.
2. **manifold, cliente Asaas:** `testar_asaas` e as operações de assinar, consultar e cancelar, por domínio.
3. **budget-engine:** `who.can_write` e a verificação em cada operação de escrita (levantamento completo das views; conferir também os outros motores). Testes.
4. **manifold, webhook:** endpoint, idempotência, tabela de eventos e `sincronizar_assinaturas`.
5. **eng-app:** tela de Assinatura, faixa de aviso, modo somente leitura e tratamento do 402.
6. **Sandbox na VPS:** criar a conta no sandbox, cadastrar o webhook, simular pagamento, atraso, estorno e cancelamento.
7. **Virada:** chave e webhook de produção, conferir a nota fiscal no município, ligar a integração e depois o bloqueio na chave do admin (os usuários atuais ganham os 14 dias a partir desse momento).

## 14. Pendências

- Confirmar com o contador a emissão de nota fiscal pelo Asaas no município.
- Conferir no sandbox os nomes de campos citados no fluxo de assinatura.
