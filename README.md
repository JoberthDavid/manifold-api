# Manifold API

API central de orquestração e administração da plataforma Manifold (Django REST Framework). Cuida do login dos usuários, emite os tokens JWT usados pelos serviços (com JWKS público em `/.well-known/jwks.json`), guarda as credenciais das integrações criptografadas e funciona como gateway para o composition-engine, o budget-engine e o pricebook-engine (SICRO, índices e preços ANP).

## Configuração

Crie um `.env` a partir do `.env.example`. As mais importantes:

- `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`
- `MANIFOLD_JWT_KEY_ENCRYPTION_KEY` e `MANIFOLD_CREDENTIAL_ENCRYPTION_KEY`: chaves Fernet que protegem as chaves JWT e as credenciais no banco. Gere cada uma com:
  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- Dados de e-mail (`EMAIL_*`) e, para rotacionar credenciais no Railway, as variáveis `RAILWAY_*`.
- Limite de tentativas (opcional): login, 2FA, convite e "esqueci a senha" respondem 429 com `Retry-After` acima do limite. Padrões: login 60/hora por IP e 10/hora por e-mail; 2FA 60/hora por IP; pedido de nova senha 10/hora por IP e 3/hora por e-mail; links de convite e de nova senha 30/hora por IP. Para mudar, `MANIFOLD_THROTTLE_LOGIN_IP`, `MANIFOLD_THROTTLE_LOGIN_EMAIL`, `MANIFOLD_THROTTLE_TWO_FACTOR_IP`, `MANIFOLD_THROTTLE_PASSWORD_RESET_IP`, `MANIFOLD_THROTTLE_PASSWORD_RESET_EMAIL` e `MANIFOLD_THROTTLE_ACCOUNT_LINK_IP` (formato `10/hour`, `5/minute`). Os contadores ficam no banco (tabela `manifold_cache`, criada pela migration). Em produção o IP vem do último endereço do `X-Forwarded-For`, o que o proxy acrescenta; `MANIFOLD_NUM_PROXIES` (padrão 1) diz quantos proxies há na frente.

Os endereços dos serviços integrados não vêm do `.env`: ficam cadastrados no banco (integrações e endpoints técnicos). Veja `docs/integrations/MAN-INF-OPS-001-cadastro-servicos-manifold.md`.

## Execução

```bash
pip install -e .
python manage.py migrate
python manage.py runserver 8000
```

Por padrão o `manage.py` usa `config.settings.development`; o wsgi/asgi usa `config.settings.production`.

## Produção

Railway (`railway.json`): `collectstatic` no build, migrations no pré-deploy, gunicorn, e o deploy só entra no ar quando `GET /health/` responde. `config.settings.production` exige `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` e as duas chaves Fernet, e usa o Postgres de `DATABASE_URL`. O passo a passo da estrutura toda (os cinco repositórios, as variáveis de cada serviço, os tokens e o eng-app no Cloudflare Pages) está em [`docs/deploy.md`](docs/deploy.md).

## Configurar no admin

Um serviço (por exemplo, o pricebook-engine) chama uma API de destino (por exemplo, o composition-engine) pelo Manifold assim:

1. **Integração** (Integrations › Integrações): a API de destino, com URL base e autenticação. Com "JWT interno do Manifold", cada operação precisa de `authentication.audience` e `authentication.scopes` no schema; o admin recusa o schema incompleto.
2. **Operação**: método, caminho no destino e schema. Ao salvar, o **endpoint técnico** (`/api/integrations/<integração>/<operação>/`) é criado sozinho, e a operação mostra a URL no Manifold. Para operações antigas, use a ação "Criar ou atualizar os endpoints técnicos das operações" na lista de integrações. O botão **Testar operação** executa a chamada e mostra a resposta ou o erro do destino.
3. **Service** (Segurança › Services): o consumidor. Na página dele ficam as credenciais e os endpoints que ele pode chamar.
4. **Service credential**: o token do serviço, mostrado uma única vez, com o trecho pronto para o `.env`. A lista mostra o início de cada token; **Verificar token** diz de qual credencial é um token colado; a ação **Trocar token** desativa a credencial e gera outra.
5. **Jwt signing keys**: a chave que assina os JWT enviados aos destinos. A chave privada não aparece; use **Gerar nova chave** e a ação **Aposentar** (o admin não deixa aposentar a última chave ativa). O JWKS público fica em `/.well-known/jwks.json`.

Quando o destino recusa ou falha, a resposta do Manifold (502) e o teste da operação trazem o status e o motivo dado pelo destino.

## Testes e lint

```bash
pip install -r requirements-dev.txt
ruff check .
pytest                                              # testes unitários
RUN_EXTERNAL_INTEGRATION_TESTS=1 pytest -m integration  # chama o VGEO/DNIT real
```

Os testes usam sempre `config.settings.test` (o `pyproject.toml` passa `--ds`, que vale mais que um `DJANGO_SETTINGS_MODULE` exportado no shell), com chaves de criptografia fictícias, e não precisam de `.env`. O `python manage.py test` também usa os settings de teste. Os testes não acessam a rede: o `conftest.py` reprova o teste que tentar chamar um host de fora (simule a resposta com `mock`); só os marcados com `integration` chamam serviços reais.

O CI (`.github/workflows/ci.yml`) roda lint, `manage.py check`, verificação de migrations pendentes e testes unitários em Python 3.12 a cada push na `main` e em cada pull request. Os testes de integração rodam só sob demanda, pela aba Actions (Run workflow, marcando "Rodar também os testes de integração").

## Documentação

- `docs/architecture/JWT_MANIFOLD_ENGINES.md`: autenticação JWT entre o Manifold e os engines.
- `docs/integrations/`: como integrar um serviço novo e como cadastrá-lo no Manifold.
