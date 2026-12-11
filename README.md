# Manifold API

API central de orquestração e administração da plataforma Manifold (Django REST Framework). Cuida do login dos usuários, emite os tokens JWT usados pelos serviços (com JWKS público em `/.well-known/jwks.json`), guarda as credenciais das integrações criptografadas e funciona como gateway para o composition-engine, o budget-engine e o scraper (SICRO).

## Configuração

Crie um `.env` a partir do `.env.example`. As mais importantes:

- `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`
- `MANIFOLD_JWT_KEY_ENCRYPTION_KEY` e `MANIFOLD_CREDENTIAL_ENCRYPTION_KEY`: chaves Fernet que protegem as chaves JWT e as credenciais no banco. Gere cada uma com:
  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- Dados de e-mail (`EMAIL_*`) e, para rotacionar credenciais no Railway, as variáveis `RAILWAY_*`.

Os endereços dos serviços integrados não vêm do `.env`: ficam cadastrados no banco (integrações e endpoints técnicos). Veja `docs/integrations/MAN-INF-OPS-001-cadastro-servicos-manifold.md`.

## Execução

```bash
pip install -e .
python manage.py migrate
python manage.py runserver 8000
```

Por padrão o `manage.py` usa `config.settings.development`. Em produção, defina `DJANGO_SETTINGS_MODULE=config.settings.production`.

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

Os testes usam `config.settings.test`, com chaves de criptografia fictícias, e não precisam de `.env`. O `python manage.py test` também funciona, com `DJANGO_SETTINGS_MODULE=config.settings.test`.

O CI (`.github/workflows/ci.yml`) roda lint, `manage.py check`, verificação de migrations pendentes e testes unitários em Python 3.10 a cada push na `main` e em cada pull request. Os testes de integração rodam só sob demanda, pela aba Actions (Run workflow, marcando "Rodar também os testes de integração").

## Documentação

- `docs/architecture/JWT_MANIFOLD_ENGINES.md`: autenticação JWT entre o Manifold e os engines.
- `docs/integrations/`: como integrar um serviço novo e como cadastrá-lo no Manifold.

## Abrir o admin de outras aplicações

Em **Aplicações com admin** cadastre cada app (slug, URL `/admin/sso/` da app e audience, por exemplo `pricebook-engine-admin`). No usuário, em **Acessos a outros admins**, libere cada app e marque se entra como administrador. A página inicial do admin lista **Abrir outro admin**; o clique gera um JWT de uso único (60 s, scope `admin:login`) e o envia por POST para a app, que valida pelo JWKS. Superusuário do Manifold entra em todas as apps habilitadas como administrador. `scripts/configurar_ambiente_local.py` já cadastra pricebook (8003) e budget (8002).
