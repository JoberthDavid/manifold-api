"""Limite de tentativas nas rotas públicas de conta.

Cada rota tem um limite por IP e, quando a requisição traz um e-mail, outro
por e-mail. O de e-mail segura quem testa senhas de uma conta trocando de IP
e evita encher a caixa de alguém com códigos de 2FA; o de IP segura quem
testa muitas contas de um mesmo lugar.

As taxas ficam em ``REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`` e os
contadores no cache padrão (``CACHES["default"]``), que em produção é o
banco: vale para todos os workers do gunicorn.

Atrás de proxy (Caddy, Railway), o IP vem do X-Forwarded-For conforme
``REST_FRAMEWORK["NUM_PROXIES"]``.
"""

from rest_framework.throttling import SimpleRateThrottle


class _ScopedIPThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class _ScopedEmailThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        data = request.data if isinstance(request.data, dict) else {}
        email = str(data.get("email") or "").strip().lower()
        if not email:
            return None
        return self.cache_format % {"scope": self.scope, "ident": email}


class LoginIPThrottle(_ScopedIPThrottle):
    scope = "login_ip"


class LoginEmailThrottle(_ScopedEmailThrottle):
    scope = "login_email"


class TwoFactorIPThrottle(_ScopedIPThrottle):
    scope = "two_factor_ip"


class PasswordResetIPThrottle(_ScopedIPThrottle):
    scope = "password_reset_ip"


class PasswordResetEmailThrottle(_ScopedEmailThrottle):
    scope = "password_reset_email"


class SignupIPThrottle(_ScopedIPThrottle):
    scope = "signup_ip"


class SignupEmailThrottle(_ScopedEmailThrottle):
    scope = "signup_email"


class AccountLinkIPThrottle(_ScopedIPThrottle):
    """Convite e confirmação da nova senha: tentativas de token por IP."""

    scope = "account_link_ip"
