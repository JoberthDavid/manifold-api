# Deploy numa VPS (docker compose)

A estrutura completa numa máquina só: os quatro backends, o worker do pricebook, um Postgres com três bancos e o Caddy, que serve o eng-app e faz o HTTPS. Os arquivos ficam em `deploy/vps/`. O deploy no Railway e no Cloudflare ([`deploy.md`](deploy.md)) continua valendo: os arquivos da VPS ficam em pastas que eles não leem (`docker/` em cada repositório, `deploy/vps/` aqui).

```
                      ┌──────────── VPS ─────────────────────────────┐
navegador ── https ──▶│ Caddy ─┬─ app.        → eng-app (arquivos)   │
                      │        ├─ manifold.   → manifold-api         │
                      │        ├─ pricebook.  → pricebook-engine ─┐  │
                      │        ├─ composition.→ composition-engine│  │
                      │        └─ budget.     → budget-engine     │  │
                      │                 pricebook-worker ◀────────┘  │
                      │                 Postgres (manifold, pricebook, budget)
                      └──────────────────────────────────────────────┘
                                         arquivos do SICRO → S3
```

## 1. Máquina

- **Plano:** 2 vCPU e 8 GB de RAM (na Hostinger, o KVM 2), no data center de **São Paulo**. Com 4 GB também funciona, mas o worker lendo o analítico em PDF é o pico de memória e pode apertar.
- **Sistema:** Ubuntu 24.04. A imagem "Ubuntu com Docker" da Hostinger já traz o Docker; se não usar essa, instale o Docker com `curl -fsSL https://get.docker.com | sh`.
- **Firewall:** libere só as portas 22, 80 e 443, pelo painel da Hostinger ou com `ufw`:
  ```bash
  ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw enable
  ```

## 2. DNS

Domínio: **orcamentoinfra.com.br** (`DOMAIN=orcamentoinfra.com.br` no `.env`). O app fica em `https://app.orcamentoinfra.com.br`, e o domínio puro e o `www` redirecionam para ele.

No painel do domínio (no Registro.br: domínio › DNS › editar zona), crie registros **A** apontando para o IP da VPS:

| Nome | Endereço |
|---|---|
| `app` | `https://app.orcamentoinfra.com.br` (o eng-app) |
| `manifold` | gateway e admin do manifold |
| `pricebook` | admin do pricebook |
| `composition` | composition-engine |
| `budget` | admin do budget-engine |
| `@` (domínio puro) e `www` | redirecionam para `app.` |

Também serve um único registro curinga `*`, mais o `@`. O Caddy só consegue os certificados depois que o DNS responde com o IP da VPS. Para conferir, use `dig +short manifold.orcamentoinfra.com.br`.

## 3. Repositórios

```bash
mkdir -p /opt/eng && cd /opt/eng
for repo in manifold-api pricebook-engine composition-engine budget-engine eng-app; do
  git clone https://github.com/JoberthDavid/$repo.git
done
```

## 4. Variáveis

```bash
cd /opt/eng/manifold-api/deploy/vps
cp .env.example .env
nano .env
```

Preencha conforme os comentários do arquivo: domínio, e-mail, senha do Postgres, os três `SECRET_KEY`, as duas chaves Fernet do manifold e o S3. Os tokens ficam como `pendente` até o passo 6. **Guarde o `.env` num cofre de senhas**, principalmente as chaves Fernet.

## 5. Subir

```bash
docker compose up -d --build
docker compose ps
```

- O primeiro build leva alguns minutos, por causa das imagens do Python e do build do Angular.
- As migrations rodam no start de cada serviço.
- Quando todos estiverem `healthy`, abra `https://manifold.<domínio>/health/` e confira se responde `{"status": "ok"}`.

Depois, crie os superusuários (login por e-mail):

```bash
docker compose exec manifold-api python manage.py createsuperuser
docker compose exec pricebook-engine python manage.py createsuperuser
docker compose exec budget-engine python manage.py createsuperuser
```

## 6. Integrações e tokens

**Pelo admin (depois de criar o superusuário):** `https://manifold.<domínio>/admin/` › Integrações ›
**Ambiente** › **Sincronizar integrações** › **Sincronizar agora**. Os endereços dos serviços vêm preenchidos
pelo domínio e podem ser alterados na mesma tela. Faça isso uma vez, na instalação: é o que gera os tokens.
Se sair um token novo, ele aparece só nessa tela: siga os passos abaixo para o `.env`.

**Nas atualizações não precisa repetir.** O `./atualizar.sh` termina rodando
`python manage.py sincronizar_integracoes`: as operações novas viram endpoints técnicos e entram nos grupos,
sem gerar token. Sem isso as telas novas mostram "Endpoint técnico não encontrado". Para rodar à mão:

```bash
docker compose exec manifold-api python manage.py sincronizar_integracoes
```

**Pelo terminal (o mesmo processo):**

```bash
D=orcamentoinfra.com.br
docker compose exec \
  -e CONFIG_MANIFOLD_URL=https://manifold.$D \
  -e CONFIG_PRICEBOOK_URL=https://pricebook.$D \
  -e CONFIG_COMPOSITION_ENGINE_URL=https://composition.$D \
  -e CONFIG_BUDGET_ENGINE_URL=https://budget.$D \
  manifold-api sh -c "python manage.py shell < scripts/configurar_ambiente_local.py"
```

- No fim, o script mostra um token por serviço, **uma única vez**.
- Coloque cada um no `.env`: `PRICEBOOK_MANIFOLD_TOKEN`, `COMPOSITION_MANIFOLD_TOKEN` e `BUDGET_MANIFOLD_TOKEN`.
- Depois rode `docker compose up -d`. Ele recria só os serviços cujas variáveis mudaram.

### Trocando do sslip.io para o domínio

Para uma VPS que já está no ar com o sslip.io:

1. Crie os registros DNS acima e espere o `dig +short manifold.orcamentoinfra.com.br` responder com o IP da VPS.
2. No `.env`, troque `DOMAIN` para `orcamentoinfra.com.br` e o `DEFAULT_FROM_EMAIL` para o domínio.
3. `docker compose up -d --build`: o Caddy pede os certificados novos, o eng-app é reconstruído com o endereço novo do manifold e os serviços passam a aceitar os hosts novos.
4. Rode o passo 6 de novo, com `D=orcamentoinfra.com.br`, para o manifold apontar as integrações para os endereços novos. Os tokens continuam valendo, e o script não gera tokens novos para quem já tem.
5. Abra `https://app.orcamentoinfra.com.br` e faça login de novo (a sessão do endereço antigo não vale no novo).

### Endereços internos (desempenho)

Os serviços rodam na mesma VPS e devem se chamar pela rede interna do
Docker, sem passar por Caddy e TLS:

- motores → manifold: já vem no compose (`MANIFOLD_API_BASE_URL:
  http://manifold-api:8000` no budget e no composition);
- manifold → motores: no admin, Integrações › **Ambiente**, troque os três
  endereços dos motores e clique em Sincronizar integrações:

  | Campo | Endereço interno |
  |---|---|
  | pricebook-engine | `http://pricebook-engine:8000` |
  | composition-engine | `http://composition-engine:8000` |
  | budget-engine | `http://budget-engine:8000` |

  O endereço do manifold-api continua o público.

As chamadas internas levam `X-Forwarded-Proto: https`, para os serviços não
redirecionarem para o HTTPS público; as portas 8000 não são expostas fora
da VPS. Para voltar ao caminho público, ponha os endereços
`https://<serviço>.<domínio>` de volta no Ambiente e sincronize.

## 7. Usuários, grupos e equipes

**Antes de convidar alguém, configure o e-mail.** Sem SMTP nenhum convite
ou link de senha sai (admin › Comunicações › E-mails enviados mostra
"SMTP não configurado"). No `.env`:

```
EMAIL_HOST=smtp.seuprovedor.com
EMAIL_PORT=587            # 465 com EMAIL_USE_SSL=True e EMAIL_USE_TLS=False
EMAIL_HOST_USER=usuario
EMAIL_HOST_PASSWORD=senha
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
DEFAULT_FROM_EMAIL=Orçamento Infra <noreply@orcamentoinfra.com.br>
```

Depois `docker compose up -d` e o teste:

```bash
docker compose exec manifold-api python manage.py testar_email voce@exemplo.com
```

Com o e-mail funcionando, o login do eng-app pede o código de 6 dígitos
enviado por e-mail (2FA). Se o e-mail parar e ninguém conseguir entrar,
`MANIFOLD_REQUIRE_2FA=False` no `.env` e `docker compose up -d` desligam o
2FA até o conserto. O admin do Django (`/admin/`) não pede código.

O remetente precisa ser um endereço que o provedor deixa usar (em geral, o
próprio `EMAIL_HOST_USER` ou um endereço do domínio verificado nele).

O cadastro é só por convite. O manifold manda os e-mails com links para o
eng-app (`ENG_APP_URL`, já definido no compose como `https://app.${DOMAIN}`).

- **Grupos:** a sincronização do passo 6 cria **Orçamentista**, **Revisor** e
  **Cotador** com as operações de cada um. Ajuste em Autenticação › Grupos:
  o que for retirado ali não volta nas próximas sincronizações.
- **Convidar:** admin › Contas › Usuários › Adicionar. Informe o e-mail e os
  grupos e deixe "Enviar convite" marcado. A pessoa cria a senha pelo link
  (vale 72 h) e configura o 2FA no primeiro login. Para reenviar, use a ação
  "Enviar convite" na lista de usuários.
- **Senha esquecida:** a pessoa usa "Esqueci a senha" no login (link de 1 h).
  O admin também pode mandar pela ação "Enviar redefinição de senha".
- **Visibilidade:** cada usuário vê os projetos que criou e os das suas
  equipes. Superusuários veem tudo. As equipes são criadas pelos próprios
  usuários na tela Equipes do eng-app (ou no admin).
- **Projetos de antes desta versão** não têm dono. Atribua-os a um usuário
  (o id está no admin do manifold, na URL do usuário):

  ```bash
  docker compose exec budget-engine python manage.py atribuir_dono_projetos \
    --usuario-id <id> --email <e-mail>
  ```

## 8. Dados

Os bancos começam vazios. No admin do pricebook (`https://pricebook.<domínio>/admin/`), envie os arquivos em Arquivos › Enviar arquivos. O worker processa um por vez; o analítico em PDF leva uns 6 minutos. Para acompanhar:

```bash
docker compose logs -f pricebook-worker
docker stats
```

## Dia a dia

| Tarefa | Comando (em `deploy/vps`) |
|---|---|
| Atualizar tudo (git pull nos cinco repositórios, rebuild e sincronização das integrações) | `./atualizar.sh` |
| Ver logs | `docker compose logs -f <serviço>` |
| Reiniciar um serviço | `docker compose restart <serviço>` |
| Abrir um shell do Django | `docker compose exec manifold-api python manage.py shell` |
| Backup dos bancos | `./backup.sh` |
| Restaurar um backup (num Postgres novo: `docker compose down`, apague o volume `eng_postgres-data`, suba só o `postgres`) | `gunzip -c backups/<arquivo>.sql.gz \| docker compose exec -T postgres psql -U eng -d postgres` |

Backup automático todo dia às 3h (`crontab -e`):

```
0 3 * * * /opt/eng/manifold-api/deploy/vps/backup.sh >> /var/log/eng-backup.log 2>&1
```

O `backup.sh` guarda 14 dias na própria VPS. Copie os backups para fora dela de vez em quando, ou ligue o backup semanal da Hostinger. Os arquivos do SICRO já ficam no S3.

## Observações

- **Sem deploy automático:** um push no GitHub não atualiza a VPS; rode `./atualizar.sh`. O worker termina o arquivo em processamento antes de ser trocado (até 15 minutos).
- **Comunicação interna:** os serviços se chamam pelos endereços públicos, e o Caddy responde por esses nomes dentro da rede do Docker. Assim, as chamadas não saem da VPS.
- **Threads do gunicorn:** os serviços Django sobem com `--threads 8`. Uma chamada pelo gateway passa pelo manifold várias vezes ao mesmo tempo (budget → composition → pricebook, e cada um busca o JWKS nele); com workers sem threads, o manifold ficava sem quem atendesse no meio da cadeia.
- **Portas:** só o Caddy fica exposto (80 e 443). O Postgres e os serviços não têm porta aberta para fora.
- **Teste:** o workflow `VPS (docker compose)` deste repositório sobe essa mesma estrutura no GitHub Actions a cada mudança em `deploy/vps/`, com `DOMAIN=eng.localhost`, e confere cada serviço pelo Caddy.
- **VPS e Railway juntos:** não há conflito, porque cada um tem os próprios bancos. Mas um token gerado num manifold não vale no outro.
