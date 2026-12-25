import json
import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent.parent

load_dotenv(BASE_DIR / ".env")


SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-development-only-change-me",
)

DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() == "true"

def env_list(name: str, default: str = "") -> list[str]:
    """Variável com valores separados por vírgula."""
    return [
        value.strip()
        for value in os.environ.get(name, default).split(",")
        if value.strip()
    ]


ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "rest_framework",
    "corsheaders",

    "apps.accounts",
    "apps.integrations",
    "apps.communications",
    "apps.security",
    "apps.perf",
    "apps.billing",
]


MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


ROOT_URLCONF = "config.urls"


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# Sem DATABASE_URL, SQLite na raiz do projeto (desenvolvimento). Em
# produção, o Postgres do Railway (DATABASE_URL=${{Postgres.DATABASE_URL}}).
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
        conn_health_checks=True,
    ),
}


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "MinimumLengthValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "CommonPasswordValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "NumericPasswordValidator"
        ),
    },
]


LANGUAGE_CODE = "pt-br"

TIME_ZONE = "America/Sao_Paulo"

USE_I18N = True
USE_TZ = True


STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Estáticos do admin servidos pelo próprio Django (WhiteNoise), com nomes
# com hash gerados pelo collectstatic do build.
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
    "apps.accounts.api.authentication.SessionAuthentication",
    ],
    # Limite de tentativas nas rotas públicas de conta
    # (apps/accounts/api/throttling.py). Acima do limite: 429 com
    # Retry-After.
    "DEFAULT_THROTTLE_RATES": {
        "login_ip": os.environ.get("MANIFOLD_THROTTLE_LOGIN_IP", "60/hour"),
        "login_email": os.environ.get("MANIFOLD_THROTTLE_LOGIN_EMAIL", "10/hour"),
        "two_factor_ip": os.environ.get("MANIFOLD_THROTTLE_TWO_FACTOR_IP", "60/hour"),
        "password_reset_ip": os.environ.get("MANIFOLD_THROTTLE_PASSWORD_RESET_IP", "10/hour"),
        "password_reset_email": os.environ.get("MANIFOLD_THROTTLE_PASSWORD_RESET_EMAIL", "3/hour"),
        "account_link_ip": os.environ.get("MANIFOLD_THROTTLE_ACCOUNT_LINK_IP", "30/hour"),
        "signup_ip": os.environ.get("MANIFOLD_THROTTLE_SIGNUP_IP", "10/hour"),
        "signup_email": os.environ.get("MANIFOLD_THROTTLE_SIGNUP_EMAIL", "3/hour"),
    },
    # Proxies na frente do manifold que acrescentam o IP do cliente ao
    # X-Forwarded-For (Caddy na VPS, borda do Railway). 0 usa o
    # REMOTE_ADDR; produção usa 1 (ver production.py).
    "NUM_PROXIES": int(os.environ.get("MANIFOLD_NUM_PROXIES", "0")),
}

# Os contadores do limite de tentativas precisam ser os mesmos em todos os
# workers do gunicorn: ficam no banco. A tabela é criada pela migration
# accounts.0007 (createcachetable).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "manifold_cache",
    }
}


# 2FA por e-mail no login do eng-app (código de 6 dígitos). Ligado por
# padrão; desligue (False) só numa emergência, se o e-mail parar.
MANIFOLD_REQUIRE_2FA = os.environ.get("MANIFOLD_REQUIRE_2FA", "True").lower() == "true"

# Endereço do eng-app: links de convite e de redefinição de senha.
ENG_APP_URL = os.environ.get("ENG_APP_URL", "http://localhost:4200")


EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend",
)

EMAIL_HOST = os.environ.get(
    "EMAIL_HOST",
    "",
)

EMAIL_PORT = int(
    os.environ.get(
        "EMAIL_PORT",
        "587",
    )
)

EMAIL_HOST_USER = os.environ.get(
    "EMAIL_HOST_USER",
    "",
)

EMAIL_HOST_PASSWORD = os.environ.get(
    "EMAIL_HOST_PASSWORD",
    "",
)

EMAIL_USE_TLS = os.environ.get(
    "EMAIL_USE_TLS",
    "True",
).lower() == "true"

EMAIL_USE_SSL = os.environ.get(
    "EMAIL_USE_SSL",
    "False",
).lower() == "true"

DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL",
    "Manifold <noreply@example.com>",
)

EMAIL_TIMEOUT = int(
    os.environ.get(
        "EMAIL_TIMEOUT",
        "10",
    )
)

MANIFOLD_CREDENTIAL_ENCRYPTION_KEY = os.environ.get(
    "MANIFOLD_CREDENTIAL_ENCRYPTION_KEY",
    "",
)

RAILWAY_API_URL = os.environ.get(
    "RAILWAY_API_URL",
    "",
)

RAILWAY_API_TOKEN = os.environ.get(
    "RAILWAY_API_TOKEN",
    "",
)

RAILWAY_PROJECT_ID = os.environ.get(
    "RAILWAY_PROJECT_ID",
    "",
)

RAILWAY_ENVIRONMENT_ID = os.environ.get(
    "RAILWAY_ENVIRONMENT_ID",
    "",
)

# Serviço do composition-engine cujo token a rotação troca. Não é
# RAILWAY_SERVICE_ID: o Railway preenche essa variável com o id do próprio
# manifold-api, e a rotação trocaria a variável e reiniciaria o serviço
# errado. Projeto e ambiente podem vir dos que o Railway preenche.
RAILWAY_SERVICE_ID = os.environ.get(
    "COMPOSITION_ENGINE_RAILWAY_SERVICE_ID",
    "",
)

MANIFOLD_JWT_KEY_ENCRYPTION_KEY = os.environ.get(
    "MANIFOLD_JWT_KEY_ENCRYPTION_KEY",
    "",
)

MANIFOLD_JWKS_URL = os.environ.get(
    "MANIFOLD_JWKS_URL",
    "http://127.0.0.1:8000/.well-known/jwks.json",
)

# Origens do eng-app que podem chamar a API pelo navegador.
CORS_ALLOWED_ORIGINS = env_list(
    "DJANGO_CORS_ALLOWED_ORIGINS",
    "http://localhost:4200,http://127.0.0.1:4200",
)

# O eng-app lê o Retry-After do 429 (limite de tentativas) para dizer
# quantos minutos esperar; sem expor, o navegador esconde o cabeçalho.
CORS_EXPOSE_HEADERS = ["Retry-After"]


# A integração budget-engine tem mais de 100 operações, e cada uma vira uns
# 8 campos no formulário do admin: o limite padrão (1000) devolvia
# "Bad Request (400)" ao salvar.
DATA_UPLOAD_MAX_NUMBER_FIELDS = 10_000


# Medição de desempenho (apps/perf): liga e desliga no admin (Desempenho ›
# Medições). Desligada, o middleware só confere a chave (lida a cada 5 s).
# PERF_ENABLED=True no ambiente força a medição ligada.
from apps.perf.timing import ENABLED as PERF_ENABLED  # noqa: E402, F401

MIDDLEWARE.insert(0, "apps.perf.middleware.ManifoldPerfMiddleware")
CORS_EXPOSE_HEADERS += ["Server-Timing", "X-Perf-Id"]

# Logs no stdout (o Railway guarda o que sai no console). Sem isto, em
# produção (DEBUG=False) o Django não mostra os erros 500 em lugar nenhum.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simples": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simples"},
    },
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}


# Cobrança por assinatura no Asaas (apps/billing, docs/integracao-asaas.md).
# A integração e o bloqueio ligam e desligam no admin (Cobrança › Contas de
# cobrança); aqui ficam só os valores do plano e os prazos.
BILLING_PLAN_VALUE = os.environ.get("BILLING_PLAN_VALUE", "249.00")
BILLING_TRIAL_DAYS = int(os.environ.get("BILLING_TRIAL_DAYS", "14"))
BILLING_GRACE_DAYS = int(os.environ.get("BILLING_GRACE_DAYS", "7"))
# Membros por equipe em cada plano, em JSON (contando o administrador).
BILLING_PLAN_MEMBERS = json.loads(os.environ.get("BILLING_PLAN_MEMBERS", '{"mensal": 3}'))

# Cadastro público (apps/accounts/signup.py): liga e desliga no admin, na
# chave da cobrança. Grupos dados a quem se cadastra ou é convidado por uma
# equipe (nomes separados por vírgula), versão dos termos aceitos e limite
# diário de convites por equipe.
MANIFOLD_SIGNUP_GROUPS = env_list("MANIFOLD_SIGNUP_GROUPS")
MANIFOLD_TERMS_VERSION = os.environ.get("MANIFOLD_TERMS_VERSION", "2026-12")
MANIFOLD_TEAM_INVITES_PER_DAY = int(os.environ.get("MANIFOLD_TEAM_INVITES_PER_DAY", "10"))
