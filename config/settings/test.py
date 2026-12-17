from .base import *


# Chaves Fernet fixas, usadas só nos testes. Não protegem nada real e
# permitem rodar a suíte sem .env (inclusive no CI).
MANIFOLD_JWT_KEY_ENCRYPTION_KEY = "lCyNBgSRmuqtUTHb1Kp2fUz9_ICb6eTGdOE4jnrrqsk="
MANIFOLD_CREDENTIAL_ENCRYPTION_KEY = "tKx1N7XLeZ6g5fXr5tg8HVo7Kk8Mv-8WtW2X0BBZ1ak="

# Senhas com hash rápido deixam os testes mais rápidos.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Sem collectstatic nos testes: estáticos sem manifest.
STORAGES = {
    **STORAGES,
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

# Os testes de login sem 2FA ficam como estavam; os de 2FA ligam a chave.
MANIFOLD_REQUIRE_2FA = False

# Contadores do limite de tentativas em memória; o conftest limpa o cache
# antes de cada teste.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "manifold-tests",
    }
}
