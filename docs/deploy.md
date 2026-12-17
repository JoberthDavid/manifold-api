# Deploy da estrutura completa

Os quatro backends ficam num projeto do **Railway**, e o eng-app no **Cloudflare Pages**. Os arquivos do SICRO ficam no S3 (AWS), como já é hoje.

```
navegador ──▶ eng-app (Cloudflare Pages)
                 │  https
                 ▼
            manifold-api ──────────────▶ composition-engine
             │   ▲   ▲                        │
             │   │   └──── budget-engine ◀────┘ (todos chamam o manifold)
             ▼   │
        pricebook-engine (web) ── pricebook-engine (worker) ── S3
```

Para rodar tudo numa VPS só (docker compose), veja [`deploy-vps.md`](deploy-vps.md).

O manifold-api é o gateway: o eng-app só fala com ele, e os motores falam entre si através dele, com JWT assinado pelo manifold. Todos se chamam pelos **domínios públicos** (`https://...up.railway.app`).

## 1. Serviços no Railway

Num projeto novo, crie:

| Serviço | Origem | Config | Domínio público |
|---|---|---|---|
| `manifold-db`, `pricebook-db`, `budget-db` | Database › PostgreSQL | — | não |
| `manifold-api` | GitHub `JoberthDavid/manifold-api` | `railway.json` | sim |
| `pricebook-engine` | GitHub `JoberthDavid/pricebook-engine` | `railway.json` | sim |
| `pricebook-worker` | GitHub `JoberthDavid/pricebook-engine` (de novo) | `/railway.worker.json` | não |
| `composition-engine` | GitHub `JoberthDavid/composition-engine` | `railway.json` (Dockerfile) | sim |
| `budget-engine` | GitHub `JoberthDavid/budget-engine` | `railway.json` | sim |

- **Nomes:** dê aos serviços exatamente esses nomes (Settings › Service Name). As variáveis abaixo os usam nas referências `${{...}}`.
- **Worker:** em Settings › Config-as-code › Railway Config File do `pricebook-worker`, coloque `/railway.worker.json`. Sem isso, ele sobe como um segundo servidor web.
- **Domínios:** em Settings › Networking › Generate Domain de cada serviço com domínio público. Gere antes de preencher as variáveis, porque elas usam `RAILWAY_PUBLIC_DOMAIN`.
- **Deploy pelo GitHub:** cada serviço publica a cada push no `main`. Em Settings › Source, ligue **Wait for CI**, para que um push com CI vermelho não chegue à produção.

O que cada `railway.json` faz: o build roda o `collectstatic` (nos Django), o pré-deploy aplica as migrations, o servidor é o gunicorn (uvicorn no composition-engine), e o deploy só entra no ar depois que o `/health` responde 200.

## 2. Variáveis

Cole no Raw Editor de Variables de cada serviço. `${{serviço.VARIÁVEL}}` é referência do Railway: ele preenche com o valor do outro serviço, e o valor acompanha se o domínio mudar.

Segredos: gere cada `SECRET_KEY` com
`python -c "import secrets; print(secrets.token_urlsafe(50))"` e as duas chaves Fernet do manifold com
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
**Guarde as chaves Fernet num cofre de senhas.** Se elas forem trocadas ou perdidas, as chaves dos JWT e as credenciais guardadas no banco do manifold ficam ilegíveis.

### manifold-api

```
DJANGO_SETTINGS_MODULE=config.settings.production
DJANGO_SECRET_KEY=<gerar>
DJANGO_ALLOWED_HOSTS=${{RAILWAY_PUBLIC_DOMAIN}}
DJANGO_CORS_ALLOWED_ORIGINS=https://<projeto>.pages.dev
ENG_APP_URL=https://<projeto>.pages.dev  # links de convite e de redefinição de senha
DATABASE_URL=${{manifold-db.DATABASE_URL}}
MANIFOLD_JWT_KEY_ENCRYPTION_KEY=<gerar>
MANIFOLD_CREDENTIAL_ENCRYPTION_KEY=<gerar>
```

Opcionais: `EMAIL_*` (envio de e-mail), `DJANGO_CSRF_TRUSTED_ORIGINS` (só com domínio próprio) e `LOG_LEVEL`. Não defina `RAILWAY_API_TOKEN`, a menos que vá usar a rotação de token do composition-engine pelo admin. Nesse caso, defina também `COMPOSITION_ENGINE_RAILWAY_SERVICE_ID`.

### pricebook-engine (e pricebook-worker, com as mesmas variáveis)

```
SECRET_KEY=<gerar>
DEBUG=False
ALLOWED_HOSTS=${{pricebook-engine.RAILWAY_PUBLIC_DOMAIN}}
DATABASE_URL=${{pricebook-db.DATABASE_URL}}
AWS_ACCESS_KEY_ID=<do IAM>
AWS_SECRET_ACCESS_KEY=<do IAM>
AWS_STORAGE_BUCKET_NAME=<bucket>
AWS_S3_REGION_NAME=<região>
MANIFOLD_API_BASE_URL=https://${{manifold-api.RAILWAY_PUBLIC_DOMAIN}}
MANIFOLD_JWKS_URL=https://${{manifold-api.RAILWAY_PUBLIC_DOMAIN}}/.well-known/jwks.json
MANIFOLD_SERVICE_TOKEN=<passo 4>
```

No `pricebook-worker`, a forma mais simples é preencher cada variável como referência ao web (`SECRET_KEY=${{pricebook-engine.SECRET_KEY}}`, e assim por diante), para que os dois nunca fiquem diferentes.

### composition-engine

```
MANIFOLD_API_BASE_URL=https://${{manifold-api.RAILWAY_PUBLIC_DOMAIN}}
MANIFOLD_JWKS_URL=https://${{manifold-api.RAILWAY_PUBLIC_DOMAIN}}/.well-known/jwks.json
MANIFOLD_API_TOKEN=<passo 4>
```

### budget-engine

```
DJANGO_SETTINGS_MODULE=config.settings_production
DJANGO_SECRET_KEY=<gerar>
DJANGO_ALLOWED_HOSTS=${{RAILWAY_PUBLIC_DOMAIN}}
DATABASE_URL=${{budget-db.DATABASE_URL}}
MANIFOLD_API_BASE_URL=https://${{manifold-api.RAILWAY_PUBLIC_DOMAIN}}
MANIFOLD_JWKS_URL=https://${{manifold-api.RAILWAY_PUBLIC_DOMAIN}}/.well-known/jwks.json
MANIFOLD_API_TOKEN=<passo 4>
```

Os settings de produção do manifold e do budget-engine **recusam subir** sem as variáveis obrigatórias, e a mensagem de erro no log diz quais faltam. Até o passo 4, deixe os tokens com um valor provisório qualquer (por exemplo `pendente`), para o deploy passar.

## 3. Primeiro deploy e usuários do admin

1. Faça o deploy na ordem: manifold-api, depois composition-engine, pricebook-engine (web e worker) e budget-engine. Os quatro sobem mesmo sem os tokens; as chamadas entre eles só funcionam depois do passo 4.
2. Confira o health de cada um. Todos devem responder `{"status": "ok"}`:
   ```bash
   curl https://<manifold>/health/
   curl https://<pricebook>/health/
   curl https://<composition>/health
   curl https://<budget>/health
   ```
3. Crie o superusuário (login por e-mail) no manifold, no pricebook e no budget-engine, por um terminal dentro do container. Instale a CLI do Railway (`npm i -g @railway/cli`) e rode `railway login`. Depois, no painel, clique com o botão direito no serviço, escolha **Copy SSH Command** e cole no terminal. Na primeira vez, a CLI pede para registrar uma chave SSH. Já dentro do container:
   ```bash
   python manage.py createsuperuser
   ```

## 4. Integrações e tokens

Num terminal dentro do manifold-api (Copy SSH Command, como no passo 3), rode o script de configuração com os endereços de produção. Ele cria a chave de assinatura, as integrações, as operações, os serviços e um token para cada serviço:

```bash
CONFIG_MANIFOLD_URL=https://<manifold> \
CONFIG_PRICEBOOK_URL=https://<pricebook> \
CONFIG_COMPOSITION_ENGINE_URL=https://<composition> \
CONFIG_BUDGET_ENGINE_URL=https://<budget> \
python manage.py shell < scripts/configurar_ambiente_local.py
```

- **Tokens:** no fim, o script mostra o token de cada serviço **uma única vez**. Coloque cada um no serviço correspondente:
  - pricebook: `MANIFOLD_SERVICE_TOKEN` (no web e no worker);
  - composition-engine e budget-engine: `MANIFOLD_API_TOKEN`.

  Mudar a variável já dispara um deploy novo.
- **Perdeu um token?** Gere outro em admin do manifold › Service credentials › Trocar token.
- **Endereços:** use sempre `https://` e sem barra no fim. Se um domínio mudar, rode o script de novo com o endereço novo; ele atualiza as integrações e não gera tokens para quem já tem.

## 5. eng-app no Cloudflare Pages

1. Workers & Pages › Create › Pages › conecte o repositório `JoberthDavid/eng-app`.
2. Comando de build: `npm run build:cloudflare`. Diretório de saída: `dist/eng-app/browser`. O Node vem do `.nvmrc`.
3. Variável de build: `MANIFOLD_API_URL=https://<manifold>`. Se o painel não deixar criá-la (quando o `wrangler.toml` controla a configuração), grave o endereço em `src/environments/environment.ts` e faça commit; não é segredo, vai no bundle de qualquer jeito. O build recusa endereços que não sejam `https`.
4. Ponha o domínio do Pages (`https://<projeto>.pages.dev`, ou o domínio próprio) em `DJANGO_CORS_ALLOWED_ORIGINS` do manifold-api. Para mais de um, separe por vírgula.

## 6. Dados

Os bancos começam vazios. No admin do pricebook-engine, envie de novo os arquivos em Arquivos › Enviar arquivos (SICRO, índices do DNIT e ANP). Eles vão para o S3 e para a fila. O worker processa um arquivo por vez. Um analítico em PDF inteiro leva uns 6 minutos e é o que mais usa memória: acompanhe em Metrics do `pricebook-worker` no primeiro processamento.

## 7. Conferência

- [ ] Os quatro `/health` respondem 200.
- [ ] `https://<manifold>/.well-known/jwks.json` mostra uma chave.
- [ ] Admin de cada serviço abre com CSS (estáticos pelo WhiteNoise).
- [ ] No admin do manifold, "Testar operação" de uma operação de cada integração responde.
- [ ] O eng-app faz login e lista o catálogo SICRO.
- [ ] Uma validação de composições no pricebook termina (passa por manifold → composition-engine → manifold → pricebook).

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| Deploy falha no health check com 400 | Domínio fora de `ALLOWED_HOSTS` / `DJANGO_ALLOWED_HOSTS` (o host do health check do Railway já é aceito pelo código). |
| Deploy falha antes de subir, com `ImproperlyConfigured` no log | Variável obrigatória ausente; a mensagem lista quais. |
| Admin sem CSS | O build não rodou o `collectstatic` (confira se o serviço usa o `railway.json`). |
| Erro de CORS no navegador | Domínio do eng-app fora de `DJANGO_CORS_ALLOWED_ORIGINS` do manifold. |
| 401/503 entre os serviços | `MANIFOLD_JWKS_URL` errado ou token não colado (passo 4). |
| Worker parado / fila sem andar | O `pricebook-worker` não aponta para `/railway.worker.json`, ou está sem as variáveis do web. |
| Arquivo "Em andamento" depois de um deploy | O deploy veio durante um processamento. O worker tem 15 min para terminar (`drainingSeconds`); evite publicar o pricebook enquanto um analítico é processado. |
