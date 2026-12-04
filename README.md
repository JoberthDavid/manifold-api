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

## Testes e lint

```bash
pip install -r requirements-dev.txt
ruff check .
pytest                                              # testes unitários
RUN_EXTERNAL_INTEGRATION_TESTS=1 pytest -m integration  # chama o VGEO/DNIT real
```

Os testes usam `config.settings.test`, com chaves de criptografia fictícias, e não precisam de `.env`. O `python manage.py test` também funciona, com `DJANGO_SETTINGS_MODULE=config.settings.test`.

O CI (`.github/workflows/ci.yml`) roda lint, `manage.py check`, verificação de migrations pendentes e testes unitários em Python 3.12 e 3.10 a cada push na `main` e em cada pull request. Os testes de integração rodam só sob demanda, pela aba Actions (Run workflow, marcando "Rodar também os testes de integração").

## Documentação

- `docs/architecture/JWT_MANIFOLD_ENGINES.md`: autenticação JWT entre o Manifold e os engines.
- `docs/integrations/`: como integrar um serviço novo e como cadastrá-lo no Manifold.
