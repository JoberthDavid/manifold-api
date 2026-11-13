# Padrão de integração de novas APIs ao Manifold

**Projeto:** Sistema Eng-app\
**Repositório:** `manifold-api`\
**Versão:** 1.0 --- 13/11/2026\
**Objetivo:** registrar o procedimento padrão para levantar, cadastrar,
autorizar e validar integrações de novas APIs pelo Manifold, reduzindo
pesquisas repetidas e evitando redescobrir a arquitetura em cada
integração.

> Este documento consolida fatos observados no código e no banco de
> desenvolvimento em 13/11/2026. Valores de ambiente, URLs, registros e
> credenciais devem ser revalidados em cada instalação. Não presumir que
> desenvolvimento, homologação e produção tenham a mesma configuração.

------------------------------------------------------------------------

## 1. Arquitetura e princípio geral

O Manifold atua como gateway. O sistema consumidor chama uma rota
pública do Manifold; o Manifold autentica e autoriza o consumidor,
localiza a rota técnica e a operação cadastradas, monta a requisição ao
sistema de destino e, quando configurado, emite um JWT técnico para
autenticar-se perante a API de destino.

``` text
Sistema consumidor (ex.: Eng-app)
        |
        | HTTP para endpoint público do Manifold
        | autenticação do consumidor
        v
Manifold - IntegrationExecuteView
        |
        | autentica e autoriza
        | localiza TechnicalEndpoint
        | resolve Integration + IntegrationOperation
        | mapeia path/query/headers/body
        | emite JWT técnico, quando configurado
        v
API de destino (ex.: Budget Engine)
        |
        | valida JWT, audience e scopes
        v
Recurso da API
```

**Princípio:** o frontend deve conhecer o Manifold, não a URL interna da
API de destino. Nunca inserir `ServiceCredential`, token técnico,
segredo ou chave privada em código Angular, bundle do navegador ou
armazenamento acessível ao usuário.

**Decisão vigente no desenvolvimento:** manter o acesso de usuário ao
gateway por superusuário, conforme o código examinado. A revisão desse
controle ficará para a futura implantação dos sistemas. Não modificar
essa regra ao cadastrar novas operações, salvo solicitação expressa.

## 2. Objetos do Manifold

Os imports confirmados no repositório inspecionado são:

``` python
from apps.integrations.models import Integration, IntegrationOperation
from apps.security.models import (
    Service,
    ServiceCredential,
    TechnicalEndpoint,
    ServiceTechnicalEndpoint,
)
```

Não usar `from integrations.models ...` ou `from security.models ...`
nesse projeto: os pacotes estão sob `apps`.

### 2.1 `Integration` --- API de destino

Campos observados: `id`, `name`, `slug`, `integration_type`,
`authentication_type`, `base_url`, `enabled`, `timeout`, `created_at`,
`updated_at`.

Representa o sistema/API chamado pelo gateway. Exemplo observado no
ambiente de desenvolvimento:

  Campo                   Budget Engine
  ----------------------- -------------------------
  `slug`                  `budget-engine`
  `integration_type`      `REST_API`
  `authentication_type`   `MANIFOLD_JWT`
  `base_url`              `http://127.0.0.1:8002`
  `enabled`               `True`
  `timeout`               `10`

A `base_url` precisa ser alcançável a partir do processo/container do
Manifold. Não copiar `127.0.0.1` para Docker ou produção sem verificar
rede, DNS, porta, proxy e TLS.

### 2.2 `IntegrationOperation` --- operação no destino

Campos observados: `id`, `integration` (FK), `name`, `slug`,
`http_method`, `path`, `request_schema`, `enabled`, `created_at`,
`updated_at`.

Define a chamada à API de destino: método, caminho relativo à `base_url`
e mapeamento dos parâmetros.

### 2.3 `TechnicalEndpoint` --- rota pública do Manifold

Campos observados: `id`, `name`, `slug`, `http_method`, `path`,
`description`, `enabled`, `created_at`, `updated_at`.

Define a rota pública procurada pelo gateway. Padrão observado:

``` text
/api/integrations/<integration_slug>/<operation_slug>/
```

Exemplo:

``` text
/api/integrations/budget-engine/list-locations/
```

**Não confundir:** `IntegrationOperation.path` é o caminho no destino;
`TechnicalEndpoint.path` é o caminho público no Manifold. O método e o
`path` do endpoint técnico devem corresponder exatamente ao que a view
do gateway procura em `request.path`, inclusive barra final.

### 2.4 `Service` --- consumidor técnico

Campos observados: `id`, `name`, `slug`, `enabled`, `created_at`,
`updated_at`.

Representa um sistema consumidor que pode chamar endpoints técnicos. É
diferente de `Integration`: `Service` identifica o consumidor;
`Integration` identifica o destino.

### 2.5 `ServiceCredential` --- credencial do consumidor

Campos observados: `id`, `service` (FK), `name`, `token_hash`,
`enabled`, `expires_at`, `created_at`, `last_used_at`.

O banco guarda hash, não o token em texto puro. O segredo original deve
ser exibido/entregue somente no fluxo seguro de criação. Nunca solicitar
nem imprimir tokens, hashes, senhas, chaves privadas ou segredos em
conversa ou logs.

Não criar `ServiceCredential` automaticamente para toda integração.
Primeiro determinar como o consumidor autentica no Manifold.

### 2.6 `ServiceTechnicalEndpoint` --- autorização do consumidor

Campos observados: `id`, `service` (FK), `endpoint` (FK), `enabled`,
`created_at`, `updated_at`.

Associa um consumidor a uma rota pública técnica. Para chamadas
autenticadas por `ServiceCredential`, verificar se o `Service` está
ativo e possui vínculo ativo com o `TechnicalEndpoint`.

### 2.7 `IntegrationCredential`

Pode ser necessário quando a API de destino exige credencial externa
própria. Para `MANIFOLD_JWT`, normalmente não é necessário: o Manifold
emite o JWT técnico. Confirmar a implementação atual antes de cadastrar
credenciais.

## 3. Autenticação: duas camadas distintas

### 3.1 Consumidor → Manifold

O gateway examinado possui fluxo de usuário e fluxo de
`ServiceCredential`. Na implementação consultada, usuário autenticado só
executa integração se `request.user.is_superuser`; serviço é autorizado
pelo vínculo `ServiceTechnicalEndpoint`.

Decisão atual: durante o desenvolvimento, o Eng-app continuará usando o
fluxo de superusuário. A revisão de autorização para usuários comuns
será feita futuramente, antes da implantação. Não colocar credencial
técnica no Angular como alternativa.

Para integração serviço-a-serviço, documentar o `Service` consumidor, a
forma segura de provisionar sua credencial, armazenamento, rotação,
revogação e endpoints autorizados.

### 3.2 Manifold → API de destino

Para `MANIFOLD_JWT`, o `request_schema` da operação contém, por exemplo:

``` json
{
  "authentication": {
    "audience": "budget-engine",
    "scopes": ["occurrences:locations:read"]
  }
}
```

O gateway usa esses dados para emitir o JWT técnico e enviá-lo como
Bearer token à API de destino.

Confirmar na API de destino: - audience esperada; - issuer esperado; -
algoritmo/chaves e validação; - scopes aceitos por endpoint; - expiração
e demais claims.

Não presumir que audience seja sempre igual ao slug da integração. O
valor `budget-engine` foi observado nas operações existentes do Budget
Engine, mas cada API pode ter configuração própria.

Foram identificados no gateway tipos como `NONE`, `API_KEY`,
`BEARER_TOKEN`, `BASIC_AUTH`, `OAUTH2` e `MANIFOLD_JWT`. Confirmar no
código atual quais estão implementados e operacionais antes de
selecionar um.

## 4. `request_schema`: mapeamento das requisições

O schema declara quais dados recebidos pelo Manifold serão encaminhados
ao destino. Declarar somente parâmetros necessários.

### Query

``` json
{
  "authentication": {
    "audience": "budget-engine",
    "scopes": ["occurrences:locations:read"]
  },
  "query": {
    "state": "state",
    "municipality": "municipality",
    "supplier_id": "supplier_id"
  }
}
```

A chave identifica o parâmetro recebido pelo Manifold; o valor
identifica o parâmetro encaminhado ao destino.

### Path

``` json
{
  "authentication": {
    "audience": "budget-engine",
    "scopes": ["occurrences:locations:read"]
  },
  "path": {
    "location_id": "location_id"
  }
}
```

No fluxo examinado, o GET público do Manifold recebe query parameters. A
intenção para detalhe é receber `location_id` na query string e
preencher `{location_id}` no caminho de destino, por exemplo:

``` text
/api/integrations/budget-engine/get-location/?location_id=123
```

**Não considerar isso validado apenas pelo schema:** testar o
comportamento de path mapping no gateway antes de liberar a operação.

### Body

``` json
{
  "authentication": {
    "audience": "budget-engine",
    "scopes": ["bdi:create"]
  },
  "body": {
    "name": "name",
    "slug": "slug",
    "method_id": "method_id"
  }
}
```

Mapear apenas os campos aceitos pelo serializer/contrato da API de
destino.

### Headers

Declarar somente quando necessários. Conferir no gateway a composição
dos headers e não sobrescrever o `Authorization` gerado pelo próprio
Manifold.

## 5. Procedimento padrão para uma nova API

### Etapa 1 --- Identificar destino e ambiente

Obter: - nome do sistema/API e finalidade; - repositório e responsável
técnico; - ambiente (local, desenvolvimento, homologação ou produção); -
URL-base alcançável pelo Manifold; - tipo da API (normalmente REST); -
timeout; - tipo de autenticação; - existência de `Integration` já
cadastrada.

### Etapa 2 --- Levantar cada endpoint desejado

Para cada operação, obter: - nome funcional; - método HTTP; - caminho no
destino; - parâmetros de path; - query parameters; - headers; -
body/payload; - resposta de sucesso e códigos HTTP; - paginação, filtros
e ordenação; - scope exigido; - se é leitura ou escrita; - efeitos
colaterais e idempotência; - tratamento de erros.

Fontes de inspeção preferenciais: 1. arquivo de rotas/URLs; 2. roteador
principal que inclui essas rotas; 3. view/controller; 4.
serializer/schema; 5. permission/authentication; 6. testes
automatizados; 7. OpenAPI, se disponível.

A cadeia a confirmar é: **rota → view → serializer → permission →
autenticação**.

### Etapa 3 --- Confirmar o caminho completo

Não deduzir o caminho completo somente pelo `urls.py` do módulo.
Confirmar o prefixo no roteador principal, por exemplo:

``` python
path("occurrences/", include("occurrences.api.urls"))
```

Concatenar prefixo e rota, respeitando conversores, nomes dos parâmetros
e barras finais.

### Etapa 4 --- Confirmar scopes

Ler as classes de permissão da API. Não inventar scopes. Documentar
scope por método HTTP. Para leitura, emitir somente scopes de leitura
necessários.

### Etapa 5 --- Confirmar autenticação técnica e conectividade

Verificar audience, issuer, algoritmo/chaves, scopes, base URL,
conectividade a partir do Manifold, TLS, timeout e variáveis de
ambiente.

### Etapa 6 --- Inspecionar os registros existentes no Manifold

Antes de cadastrar, verificar: - `Integration`; -
`IntegrationOperation`; - `Service`; - `ServiceCredential` (somente
metadados); - `TechnicalEndpoint`; - `ServiceTechnicalEndpoint`; -
`IntegrationCredential`, se pertinente.

Comando de contagem:

``` bash
python manage.py shell -c '
from apps.integrations.models import Integration, IntegrationOperation
from apps.security.models import Service, ServiceCredential, TechnicalEndpoint, ServiceTechnicalEndpoint

print("Integration:", Integration.objects.count())
print("IntegrationOperation:", IntegrationOperation.objects.count())
print("Service:", Service.objects.count())
print("ServiceCredential:", ServiceCredential.objects.count())
print("TechnicalEndpoint:", TechnicalEndpoint.objects.count())
print("ServiceTechnicalEndpoint:", ServiceTechnicalEndpoint.objects.count())
'
```

Ao imprimir registros, ocultar qualquer campo relacionado a token,
secret, password, credential, private key, hash ou assinatura. Nunca
expor `token_hash`.

### Etapa 7 --- Decidir quais objetos criar ou reutilizar

  -----------------------------------------------------------------------
  Objeto                              Quando criar/reutilizar
  ----------------------------------- -----------------------------------
  `Integration`                       Criar somente se a API de destino
                                      ainda não estiver cadastrada; caso
                                      exista, reutilizar e validar
                                      configuração.

  `IntegrationOperation`              Criar uma por operação do destino.

  `TechnicalEndpoint`                 Criar uma rota pública do Manifold
                                      por operação.

  `Service`                           Criar somente se existir um novo
                                      consumidor técnico ainda não
                                      cadastrado.

  `ServiceCredential`                 Criar somente quando o consumidor
                                      autenticar como serviço e o fluxo
                                      exigir credencial técnica.

  `ServiceTechnicalEndpoint`          Criar vínculo para autorizar o
                                      serviço consumidor a chamar cada
                                      endpoint técnico.

  `IntegrationCredential`             Criar somente se o tipo de
                                      autenticação do destino exigir
                                      credencial externa.
  -----------------------------------------------------------------------

Não criar novo `Service` só porque foi adicionada uma API de destino.
Não confundir a autorização do consumidor perante o Manifold com os
scopes do JWT técnico enviado ao destino.

### Etapa 8 --- Cadastrar com segurança

Scripts de cadastro devem: - usar os imports `apps.integrations.models`
e `apps.security.models`; - executar em `transaction.atomic()`; - usar
`get()` para localizar objetos que devem existir; - usar
`update_or_create()` somente após confirmar constraints e chaves
naturais; - validar conflitos de slug, método e path; - habilitar apenas
os objetos necessários; - informar quais registros foram criados ou
atualizados; - não modificar credenciais existentes sem autorização
explícita.

Antes de executar, apresentar ao usuário o plano completo: nomes, slugs,
métodos, paths, schemas, scopes e vínculos. Não executar migrations como
parte do cadastro, salvo necessidade demonstrada.

## 6. Exemplo de referência: Budget Engine / occurrences

Este exemplo foi levantado em 13/11/2026. É referência concreta, não
configuração universal.

### Integration existente

  Campo            Valor observado
  ---------------- -------------------------
  Nome             Budget Engine
  Slug             `budget-engine`
  Tipo             `REST_API`
  Autenticação     `MANIFOLD_JWT`
  URL-base local   `http://127.0.0.1:8002`
  Timeout          `10`
  Ativa            Sim

Há também um `Service` com slug `budget-engine` e uma
`ServiceCredential` ativa chamada `Budget Engine - Integração local`.
São objetos distintos da `Integration`.

### Rotas confirmadas no Budget Engine

O módulo `occurrences/api/urls.py` declara:

``` python
path("suppliers", list_suppliers, name="list-suppliers")
path("suppliers/<int:supplier_id>", supplier_detail, name="supplier-detail")
path("locations", list_locations, name="list-locations")
path("locations/<int:location_id>", location_detail, name="location-detail")
```

O roteador principal inclui:

``` python
path("occurrences/", include("occurrences.api.urls"))
```

Paths completos:

``` text
/occurrences/locations
/occurrences/locations/{location_id}
/occurrences/suppliers
```

### Scopes confirmados

  Recurso           Método      Scope
  ----------------- ----------- --------------------------------
  locations         GET         `occurrences:locations:read`
  locations         POST        `occurrences:locations:create`
  location detail   GET         `occurrences:locations:read`
  location detail   PUT/PATCH   `occurrences:locations:update`
  location detail   DELETE      `occurrences:locations:delete`
  suppliers         GET         `occurrences:suppliers:read`
  suppliers         POST        `occurrences:suppliers:create`
  supplier detail   GET         `occurrences:suppliers:read`
  supplier detail   PUT/PATCH   `occurrences:suppliers:update`
  supplier detail   DELETE      `occurrences:suppliers:delete`

### Operações iniciais planejadas para o mapa

Escopo inicial somente leitura:

  ------------------------------------------------------------------------------------------------------------------------
  Nome           Slug               Método         Path de destino                          Scope
  -------------- ------------------ -------------- ---------------------------------------- ------------------------------
  Listar         `list-locations`   GET            `/occurrences/locations`                 `occurrences:locations:read`
  unidades de
  ocorrência

  Consultar      `get-location`     GET            `/occurrences/locations/{location_id}`   `occurrences:locations:read`
  unidade de
  ocorrência

  Listar         `list-suppliers`   GET            `/occurrences/suppliers`                 `occurrences:suppliers:read`
  fornecedores
  de ocorrência
  ------------------------------------------------------------------------------------------------------------------------

Schema proposto para listar unidades:

``` json
{
  "authentication": {
    "audience": "budget-engine",
    "scopes": ["occurrences:locations:read"]
  },
  "query": {
    "supplier_id": "supplier_id",
    "state": "state",
    "municipality": "municipality",
    "material_id": "material_id",
    "nature_id": "nature_id",
    "material_status": "material_status"
  }
}
```

Filtros confirmados no código: - `supplier_id`; - `state`; -
`municipality`; - `material_id`; - `nature_id`; - `material_status`
(`all`, `active`, `inactive`).

Schema proposto para consultar unidade:

``` json
{
  "authentication": {
    "audience": "budget-engine",
    "scopes": ["occurrences:locations:read"]
  },
  "path": {
    "location_id": "location_id"
  }
}
```

A forma de fornecer `location_id` na chamada pública e sua resolução no
path de destino precisam ser testadas.

Schema proposto para fornecedores:

``` json
{
  "authentication": {
    "audience": "budget-engine",
    "scopes": ["occurrences:suppliers:read"]
  }
}
```

Endpoints públicos planejados:

``` text
/api/integrations/budget-engine/list-locations/
/api/integrations/budget-engine/get-location/
/api/integrations/budget-engine/list-suppliers/
```

**Estado:** rotas e scopes confirmados no Budget Engine; cadastro e
teste dessas três operações no Manifold ainda pendentes.

## 7. Validação obrigatória após cadastrar

A existência dos objetos no banco não prova que a integração funciona.

### Validação estrutural

-   Integration correta, ativa e com URL-base alcançável;
-   IntegrationOperation correta, ativa e vinculada à Integration;
-   `request_schema` com audience e scopes corretos;
-   TechnicalEndpoint com método e path exatos;
-   autorização ativa do consumidor, quando aplicável;
-   ausência de duplicidade ou conflito.

### Validação funcional de ponta a ponta

Executar chamadas pelo endpoint público do Manifold usando a
autenticação definida para o ambiente. Testar: 1. resposta de sucesso;
2. query parameters e filtros; 3. path parameters; 4. body, se
aplicável; 5. ausência ou invalidade de autenticação; 6. scope
insuficiente; 7. endpoint desabilitado; 8. recurso inexistente; 9. erros
e timeout do destino.

Verificar logs sem expor JWTs, tokens, segredos, chaves ou dados
sensíveis.

### Critério de conclusão

A integração só está pronta quando o Manifold autentica/autoriza o
consumidor, resolve o endpoint técnico, localiza a operação, monta
corretamente a requisição, autentica-se no destino, recebe a resposta
esperada e a devolve ao consumidor.

## 8. Informações que o usuário deve fornecer para uma nova integração

Preencher o máximo possível antes de iniciar:

### Identificação

-   Nome da API/sistema:
-   Repositório:
-   Ambiente:
-   URL-base acessível pelo Manifold:
-   Existe `Integration` cadastrada? Qual slug?
-   Existe `Service` consumidor? Qual slug?

### Autenticação

-   Consumidor autentica no Manifold como usuário ou serviço?
-   Se usuário: qual perfil/regra atual será usado?
-   Se serviço: qual `Service` representa o consumidor?
-   `ServiceCredential` já existe?
-   Como o segredo será provisionado e guardado com segurança?
-   Tipo de autenticação Manifold → destino:
-   Audience:
-   Issuer:
-   Scopes:

### Para cada operação

-   Nome funcional:
-   Método:
-   Path completo no destino:
-   Path parameters:
-   Query parameters:
-   Headers:
-   Body/payload:
-   Exemplo de resposta:
-   Serializer/schema:
-   Scope exigido:
-   Paginação:
-   Efeitos colaterais:
-   Leitura ou escrita:

### Ambiente e testes

-   Prefixo no roteador principal confirmado?
-   Hostname, rede e porta confirmados?
-   Timeout:
-   TLS/certificados:
-   Dados de teste disponíveis?
-   Resultado esperado:

**Nunca enviar senhas, tokens, chaves privadas, `token_hash` ou
credenciais em texto puro.**

## 9. Orientações permanentes para o assistente (Aureliano)

Ao conduzir nova integração, o assistente deve:

1.  Ler este documento antes de propor cadastros.
2.  Reutilizar `Integration` e `Service` existentes quando apropriado.
3.  Separar API de destino (`Integration`) de consumidor (`Service`).
4.  Não confundir `IntegrationOperation` com `TechnicalEndpoint`.
5.  Confirmar o prefixo no roteador principal.
6.  Obter scopes das permissões reais da API; nunca inventar.
7.  Confirmar audience e issuer na configuração real do destino.
8.  Inspecionar views e serializers para entender contrato e resposta.
9.  Consultar o gateway quando houver dúvida sobre
    path/query/body/headers.
10. Não presumir que toda integração exige `ServiceCredential`.
11. Nunca colocar credenciais técnicas no frontend.
12. Nunca solicitar ou imprimir segredos em texto puro.
13. Apresentar o plano de alterações antes de executar scripts de
    escrita.
14. Usar transação atômica e idempotência, respeitando constraints
    reais.
15. Não executar migrations nem alterar gateway/autenticação sem
    necessidade demonstrada e autorização.
16. Testar ponta a ponta pelo endpoint público do Manifold.
17. Distinguir fatos confirmados, dados do banco, inferências e itens
    pendentes.
18. Trabalhar incrementalmente e aguardar o resultado dos comandos antes
    de presumir execução.
19. Preservar alterações locais; não fazer commit/push sem solicitação.
20. Atualizar este documento quando um novo padrão ou decisão
    arquitetural for confirmado e aprovado.

## 10. Limites que exigem confirmação no código

Este guia não substitui inspeção quando houver mudança de versão ou
comportamento ainda não comprovado. Confirmar, quando relevante: -
constraints únicas reais; - comportamento de `update_or_create()` diante
dessas constraints; - resolução de path e query no gateway; - query
string repetida/listas; - encaminhamento de headers e body; - paginação
e streaming; - tratamento de erros HTTP; - expiração/renovação de JWT; -
implementação efetiva de OAuth2; - autorização de usuários comuns; -
rede Docker, proxy reverso e produção.

Se a informação não estiver neste guia nem nas evidências disponíveis,
declarar a lacuna e pedir somente a evidência necessária. Não adivinhar.

## 11. Histórico

-   **13/11/2026 --- v1.0:** primeira consolidação a partir da inspeção
    dos modelos e registros do Manifold (`Integration`,
    `IntegrationOperation`, `Service`, `ServiceCredential`,
    `TechnicalEndpoint`, `ServiceTechnicalEndpoint`) e das rotas, views,
    serializers e permissões de `occurrences` no Budget Engine.
-   **Estado de `occurrences`:** contrato de rotas e scopes confirmado;
    cadastro das três operações no Manifold e teste de ponta a ponta
    pendentes.
-   **Próxima atualização:** registrar os scripts finais efetivamente
    utilizados e eventuais particularidades do gateway após a primeira
    integração concluída.
