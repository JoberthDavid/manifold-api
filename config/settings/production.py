"""
Produção (Railway). DJANGO_SETTINGS_MODULE=config.settings.production é o
padrão do wsgi/asgi; manage.py continua em development, então defina a
variável no serviço para os comandos (migrate, createsuperuser, shell).
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *


DEBUG = False

_missing = [
    name
    for name, value in (
        ("DJANGO_SECRET_KEY", os.environ.get("DJANGO_SECRET_KEY", "")),
        ("DJANGO_ALLOWED_HOSTS", ALLOWED_HOSTS),
        ("MANIFOLD_JWT_KEY_ENCRYPTION_KEY", MANIFOLD_JWT_KEY_ENCRYPTION_KEY),
        ("MANIFOLD_CREDENTIAL_ENCRYPTION_KEY", MANIFOLD_CREDENTIAL_ENCRYPTION_KEY),
    )
    if not value
]
if _missing:
    raise ImproperlyConfigured(
        "Variáveis obrigatórias em produção ausentes: " + ", ".join(_missing)
    )

# Verificação de saúde do Railway: host próprio e HTTP direto no container.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "healthcheck.railway.app"]

# O Railway termina o HTTPS e repassa o esquema original neste cabeçalho.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Um proxy na frente (Caddy ou a borda do Railway): o limite de tentativas
# usa o último IP do X-Forwarded-For, o que o proxy acrescentou. Sem isso,
# todos os clientes teriam o IP do proxy.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "NUM_PROXIES": int(os.environ.get("MANIFOLD_NUM_PROXIES", "1")),
}
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# Formulários do admin quando o domínio público não é o host da requisição
# (domínio próprio na frente do Railway, por exemplo).
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# Pré-carregar o HSTS no navegador é um compromisso à parte, fora do
# Django (hstspreload.org): não é exigido aqui.
SILENCED_SYSTEM_CHECKS = ["security.W021"]
