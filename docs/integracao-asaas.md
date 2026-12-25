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
| Plano | Plano único de **R$ 249,00/mês**: no domínio pessoal, para o próprio usuário; no domínio da equipe, para **até 3 membros**, contando o administrador (seção 10.1). Sem plano anual por enquanto; o modelo já fica preparado para outros planos. |
| Teste grátis | 14 dias: na conta pessoal de cada usuário e só na primeira equipe que cada usuário criar. |
| Carência | 7 dias após o vencimento de uma cobrança não paga. |
| Acesso bloqueado | **Só leitura e exportação**: o usuário vê e exporta, mas não cria nem altera nada naquele domínio. |
| Nota fiscal | Emitida automaticamente pelo Asaas, se atender o município da empresa (confirmar com o contador e no sandbox). |
| Usuários atuais | Ganham 14 dias de teste a partir da virada. |
| Entrada de usuários | **Cadastro público** no eng-app, com confirmação do e-mail. O convite pelo admin do manifold continua para casos especiais. |
| Convidado pelo administrador da equipe | Fica **só com o acesso da equipe**: a conta pessoal começa sem assinatura e sem teste. |
| Liga/desliga | **Chave da cobrança** no admin do manifold, com duas opções independentes: integração e bloqueio (seção 7). Ambas começam desligadas. |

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

- conta pessoal de quem se cadastra pelo eng-app ou é convidado pelo admin do manifold: 14 dias a partir da **ativação da conta** (confirmação do e-mail ou aceite do convite), e não da criação, para o prazo do link não consumir o teste;
- conta pessoal de quem é convidado pelo administrador de uma equipe: **sem teste** (situação none); a pessoa trabalha nos projetos da equipe pela assinatura dela e pode assinar o domínio pessoal quando quiser;
- conta de equipe: 14 dias a partir da criação da equipe, **apenas para a primeira equipe criada por cada usuário**, para evitar testes infinitos com equipes novas. As equipes seguintes já começam sem teste.

## 4. Entrada de usuários

O Asaas não participa da entrada de usuários: os links de cadastro e de convite são enviados pelo manifold, com o mecanismo que já existe (`account_links`: token de uso único, só o hash no banco, link novo revoga o anterior).

### 4.1 Cadastro público (novo)

1. No eng-app, tela **Criar conta**: e-mail, nome de exibição e aceite dos termos de uso e da política de privacidade. O manifold guarda a data e a versão dos termos aceitos (`MANIFOLD_TERMS_VERSION`).
2. O manifold cria o usuário **inativo** e envia o link de confirmação (novo tipo de link, `confirmacao`, válido por 72 horas).
3. Ao abrir o link, a pessoa cria a senha (com as regras de senha que já existem), a conta é ativada e o teste pessoal de 14 dias começa. A senha só é definida no link: nada é guardado antes de a pessoa provar que o e-mail é dela, e ninguém consegue trocar a senha de um cadastro alheio ainda não confirmado.
4. Proteções: limite de tentativas por IP e por e-mail (como o login e a redefinição de senha), resposta igual para e-mail novo e já cadastrado (não revela quem tem conta) e reenvio do link no máximo a cada 2 minutos.
5. Conta inativa sem confirmação por 7 dias é apagada pelo comando `limpar_cadastros_pendentes` (cron diário; `--simular` só lista), para não guardar e-mails de quem não seguiu adiante.
6. O cadastro abre e fecha na chave da cobrança no admin (seção 7.0) e começa **fechado**.

Rotas: `GET/POST /api/auth/signup/` e `GET/POST /api/auth/signup/confirm/`.

O usuário entra sem grupos. Os grupos que liberam as operações do gateway para quem se cadastra ficam numa configuração do manifold (`MANIFOLD_SIGNUP_GROUPS`), para o cadastro público dar acesso às mesmas telas de um orçamentista.

### 4.2 Convite pelo administrador da equipe (novo)

1. Na tela da equipe, o administrador informa o e-mail.
2. Se já existe conta ativa, entra na equipe como hoje.
3. Se não existe, o manifold cria o usuário inativo com a conta pessoal **sem teste**, cria o vínculo com a equipe e envia o link de convite (o mesmo de hoje, 72 horas).
4. Ao aceitar, a pessoa define a senha e já vê os projetos da equipe.
5. Limite de convites por equipe e por dia, para a função não virar envio de e-mail em massa.

### 4.3 Convite pelo admin do manifold (existente)

Continua como está. O teste pessoal passa a começar no aceite do convite.

### 4.4 E-mails de cobrança

A fatura, os lembretes de vencimento e a nota fiscal são enviados pelo próprio Asaas ao e-mail de cobrança. O manifold não duplica esses e-mails; só mostra os avisos no eng-app (faixa de teste e de pagamento pendente).

## 5. Visão geral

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

## 6. Modelo de dados (manifold, apps/billing)

**BillingAccount** (conta de cobrança)

| Campo | Uso |
|---|---|
| id (UUID) | também enviado ao Asaas como `externalReference` |
| owner_user (FK, opcional) | conta pessoal |
| owner_team (FK, opcional) | conta da equipe |
| plan | código do plano (hoje `mensal-249`) |
| status | trial, none (sem assinatura), active, past_due, canceled, blocked |
| trial_ends_at | fim do teste grátis (vazio se não houver) |
| trial_pending | o teste ainda não começou: começa na ativação da conta (confirmação do e-mail ou aceite do convite) |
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

## 7. Chave da cobrança e regra de acesso

### 7.0 Chave no admin

Painel no topo da lista de contas de cobrança, com um botão para cada opção:

| Integração | Bloqueio | Para quê |
|---|---|---|
| desligada | desligado | situação de hoje |
| ligada | desligado | testar ou vender sem bloquear ninguém |
| ligada | ligado | cobrança valendo |

- **Integração:** liga a tela de Assinatura, a criação de clientes e assinaturas no Asaas e o processamento dos webhooks. Desligada, os webhooks só são registrados, sem efeito nas contas. Vale na hora.
- **Bloqueio:** liga o modo somente leitura dos domínios sem conta válida. Chega aos usuários pelo JWT, que vale 5 minutos, então o efeito leva até 5 minutos, sem reiniciar nada.
- **Cadastro público:** terceiro botão do painel, independente dos outros dois. Começa fechado.
- Bloqueio ligado com integração desligada é impedido: o cliente seria bloqueado sem ter como pagar. Desligar a integração com o bloqueio ligado também é impedido; desligue o bloqueio antes.
- Desligar a chave **não** cancela nem pausa as assinaturas no Asaas, que continuam cobrando. O painel mostra esse aviso.
- A chave é lida do banco no máximo a cada 5 segundos por processo.
- As chaves secretas do Asaas continuam no `.env` e não aparecem no admin.

### 7.1 Conta válida

Calculada pelas datas no momento da consulta, sem depender de tarefa agendada:

- trial e `agora < trial_ends_at`;
- active e `agora < paid_until`;
- past_due e `agora < grace_until`;
- canceled e `agora < paid_until` (usa até o fim do período pago);
- none (sem assinatura e sem teste): nunca;
- blocked: nunca.

Usuários e equipes que já existiam antes da virada: enquanto a conta estiver em trial, o teste termina no mais tarde entre o seu próprio fim e `first_enforced_at + 14 dias`. Assim os atuais ganham 14 dias a partir da virada sem nenhuma atualização em massa.

Com o bloqueio desligado, toda conta conta como válida. Superusuário e staff têm sempre todos os domínios liberados.

### 7.2 Claim no JWT (manifold)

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

### 7.3 Escrita bloqueada (budget-engine)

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

## 8. Fluxo de assinatura

1. No eng-app, tela **Assinatura**: o usuário escolhe "meus projetos" ou "projetos da equipe X" (só administradores) e informa CPF/CNPJ, nome ou razão social e e-mail de cobrança.
2. O manifold chama `POST /v3/customers` com esses dados e `externalReference` = id da conta. Guarda só o `cus_...`. O CPF/CNPJ não é gravado nem registrado em log.
3. O manifold chama `POST /v3/subscriptions` com o cliente, R$ 249,00, ciclo mensal, primeiro vencimento e forma de pagamento "perguntar ao cliente", e guarda o `sub_...`.
4. O manifold busca a primeira cobrança da assinatura e devolve o link da fatura. O eng-app abre a fatura do Asaas.
5. A liberação vem pelo webhook, nunca pelo retorno da tela.

Se o teste ainda estiver em curso, o primeiro vencimento é o fim do teste, para o cliente não perder os dias restantes.

Cancelamento: `DELETE /v3/subscriptions/{id}`, a pedido do dono ou de um administrador da equipe. A conta passa a canceled e o acesso continua até `paid_until`.

Os nomes de campos e valores (`externalReference`, a forma "perguntar ao cliente", a listagem de cobranças da assinatura) serão conferidos no sandbox antes de implementar.

## 9. Webhook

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

## 10. Mudanças de equipe

- **Usuário sai da equipe:** a equipe some de `teams` e de `billing.teams` no próximo token. O eng-app mostra o aviso "você não faz mais parte da equipe X". Os projetos pessoais e a conta pessoal não mudam.
- **Usuário com assinatura própria entra numa equipe:** nada muda na conta pessoal. Os projetos pessoais seguem a conta pessoal, e os da equipe seguem a conta da equipe.
- **Equipe excluída com assinatura ativa:** a exclusão cancela a assinatura no Asaas antes de apagar a equipe.

### 10.1 Limite de membros

O plano de R$ 249,00/mês da equipe vale para **até 3 membros**, contando o administrador.

- **O que conta:** membros da equipe mais convites pendentes (contas criadas pelo convite da equipe e ainda não ativadas).
- **Onde é verificado:** ao criar a equipe com membros, ao adicionar membro e ao convidar por e-mail. Acima do limite, o manifold responde 400 com o código `limite_de_membros`, e o eng-app mostra "3 de 3 membros: o plano permite até 3".
- **Equipes em teste:** o mesmo limite, para o teste mostrar o plano como ele é.
- **Quando vale:** com o bloqueio ligado na chave da cobrança. Desligado, não há limite, como hoje.
- **Equipes que já têm mais de 3 membros na virada:** ninguém é removido. A equipe só não aceita membros novos até ficar dentro do limite, e o admin do manifold mostra essas equipes.
- **Superusuário:** sem limite.
- **Configuração:** o limite fica por plano (`BILLING_PLAN_MEMBERS`, hoje `{"mensal": 3}`), para um plano maior no futuro ser só uma linha a mais.

## 11. Configuração e operação

Variáveis no `.env` da VPS:

- `ASAAS_BASE_URL`: `https://api-sandbox.asaas.com/v3` no sandbox, `https://api.asaas.com/v3` na produção.
- `ASAAS_API_KEY`: entre **aspas simples**, porque a chave começa com `$` e o docker compose interpreta o `$`. Prefixo `$aact_hmlg_` no sandbox e `$aact_prod_` na produção.
- `ASAAS_WEBHOOK_TOKEN`: de 32 a 255 caracteres, sem espaços, diferente da chave da API.
- `BILLING_PLAN_VALUE=249.00`, `BILLING_TRIAL_DAYS=14`, `BILLING_GRACE_DAYS=7`, `BILLING_PLAN_MEMBERS` (padrão `{"mensal": 3}`).

Cliente HTTP: reaproveita a sessão compartilhada do gateway, com os cabeçalhos `access_token` e `User-Agent: orcamentoinfra-manifold` (obrigatório para contas novas).

Comando `testar_asaas`, no estilo do `testar_email`: confirma que a chave pertence ao ambiente configurado.

Admin do manifold: lista de contas com domínio, situação, datas e ids do Asaas; lista de eventos recebidos; ação "Sincronizar com o Asaas" por conta.

Opcional: restringir o endpoint do webhook no nginx aos IPs oficiais do Asaas.

A chave expira depois de 6 meses sem uso; os eventos ACCESS_TOKEN_* avisam antes.

Sandbox:

- a conta de testes é separada da conta de produção (sandbox.asaas.com);
- o webhook é cadastrado separadamente em cada ambiente (limite de 10 por conta);
- o token de ação crítica no sandbox é `000000`.

## 12. eng-app

- Telas **Criar conta** (link na tela de login) e **Confirmar e-mail** (aberta pelo link).
- Na tela da equipe: convite por e-mail e contador de membros ("2 de 3").
- Tela **Assinatura** no menu do usuário: um quadro para "meus projetos" e um para cada equipe que ele administra, com situação, datas, botão assinar, link da fatura em aberto e botão cancelar.
- Faixa de aviso no topo durante o teste ("faltam N dias") e na carência ("pagamento pendente").
- **Modo somente leitura** por domínio: lendo `billing` do token, os ícones de novo, editar e excluir ficam desabilitados nos projetos de domínio bloqueado, com um aviso e um link para a Assinatura.
- O interceptor HTTP trata o 402 `assinatura_inativa` como segurança extra e leva à tela de Assinatura.

## 13. LGPD: o que fica onde

| Dado | Asaas | Manifold |
|---|---|---|
| CPF/CNPJ, razão social, endereço | sim | não (só de passagem) |
| Cartão | sim | nunca passa pelo manifold |
| E-mail de cobrança | sim | não |
| Nome de exibição e e-mail de login | não | sim (criptografados, em etapa própria) |
| Ids do cliente e da assinatura | sim | sim |
| Situação e datas da assinatura | sim | sim |
| Conteúdo dos webhooks | — | não |

## 14. Etapas de implementação

1. **manifold, app billing:** modelos, migrations, contas de cobrança (teste para usuários novos e para a primeira equipe de cada usuário; contas para os usuários e equipes atuais), regra de conta válida e claim `billing` no JWT. Chave da cobrança no admin, começando desligada. Testes.
2. **manifold, entrada de usuários:** teste a partir da ativação, cadastro público com confirmação do e-mail, convite pelo administrador da equipe (conta pessoal sem teste), limite de 3 membros por equipe, limites de tentativas e limpeza das contas não confirmadas. Testes.
3. **manifold, cliente Asaas:** `testar_asaas` e as operações de assinar, consultar e cancelar, por domínio.
4. **budget-engine:** `who.can_write` e a verificação em cada operação de escrita (levantamento completo das views; conferir também os outros motores). Testes.
5. **manifold, webhook:** endpoint, idempotência, tabela de eventos e `sincronizar_assinaturas`.
6. **eng-app:** telas Criar conta e confirmação, convite e contador de membros ("2 de 3") na tela da equipe, tela de Assinatura, faixa de aviso, modo somente leitura e tratamento do 402.
7. **Sandbox na VPS:** criar a conta no sandbox, cadastrar o webhook, simular pagamento, atraso, estorno e cancelamento.
8. **Virada:** chave e webhook de produção, conferir a nota fiscal no município, ligar a integração e depois o bloqueio na chave do admin (os usuários atuais ganham os 14 dias a partir desse momento).

## 15. Pendências

- Confirmar com o contador a emissão de nota fiscal pelo Asaas no município.
- Conferir no sandbox os nomes de campos citados no fluxo de assinatura.
