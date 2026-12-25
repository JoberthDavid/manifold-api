"""Links por e-mail de uso único: convite e redefinição de senha.

O link leva um token aleatório; o banco guarda só o hash (sha256), como os
códigos do 2FA. Um link novo do mesmo tipo revoga os anteriores. Usar o
link define a senha, ativa a conta (convite) e encerra as sessões abertas.

O endereço das telas vem de ENG_APP_URL (https://app.<domínio>).
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone

from apps.communications.email import EmailMessage
from apps.communications.services import EmailServiceFactory

from .models import AuthenticationChallenge, User

ChallengeType = AuthenticationChallenge.ChallengeType

DURATIONS = {
    ChallengeType.INVITE: timedelta(hours=72),
    ChallengeType.PASSWORD_RESET: timedelta(hours=1),
    ChallengeType.SIGNUP: timedelta(hours=72),
}
PAGES = {
    ChallengeType.INVITE: "convite",
    ChallengeType.PASSWORD_RESET: "redefinir-senha",
    ChallengeType.SIGNUP: "confirmar-email",
}
# Um pedido de redefinição por e-mail a cada 2 minutos.
RESET_COOLDOWN = timedelta(minutes=2)


class InvalidLink(Exception):
    """Link vencido, já usado, revogado ou inexistente."""


@dataclass(frozen=True)
class IssuedLink:
    challenge: AuthenticationChallenge
    url: str


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def app_url() -> str:
    return getattr(settings, "ENG_APP_URL", "http://localhost:4200").rstrip("/")


@transaction.atomic
def issue_link(user: User, challenge_type: str) -> IssuedLink:
    now = timezone.now()
    AuthenticationChallenge.objects.filter(
        user=user,
        challenge_type=challenge_type,
        revoked_at__isnull=True,
        consumed_at__isnull=True,
    ).update(revoked_at=now)

    token = secrets.token_urlsafe(32)
    challenge = AuthenticationChallenge.objects.create(
        user=user,
        challenge_type=challenge_type,
        token_hash=_hash(token),
        expires_at=now + DURATIONS[challenge_type],
        max_attempts=1,
    )
    url = f"{app_url()}/{PAGES[challenge_type]}?{urlencode({'token': token})}"
    return IssuedLink(challenge=challenge, url=url)


def find_link(token: str, challenge_type: str) -> AuthenticationChallenge:
    if not token:
        raise InvalidLink()
    challenge = (
        AuthenticationChallenge.objects.select_related("user")
        .filter(token_hash=_hash(token.strip()), challenge_type=challenge_type)
        .first()
    )
    if (
        challenge is None
        or challenge.revoked_at is not None
        or challenge.consumed_at is not None
        or challenge.expires_at <= timezone.now()
    ):
        raise InvalidLink()
    return challenge


@transaction.atomic
def use_link(token: str, challenge_type: str, password: str, *, first_name=None, last_name=None) -> User:
    """Define a senha pelo link; ValidationError se a senha não passa nas regras."""
    challenge = find_link(token, challenge_type)
    challenge = AuthenticationChallenge.objects.select_for_update().get(pk=challenge.pk)
    user = challenge.user
    validate_password(password, user=user)

    from .services import SessionService

    now = timezone.now()
    user.set_password(password)
    if challenge_type in (ChallengeType.INVITE, ChallengeType.SIGNUP):
        user.is_active = True
        if first_name is not None:
            user.first_name = first_name.strip()[:150]
        if last_name is not None:
            user.last_name = last_name.strip()[:150]
    user.save()
    challenge.consumed_at = now
    challenge.verified_at = now
    challenge.save(update_fields=["consumed_at", "verified_at"])
    SessionService.revoke_active_sessions(user, revoked_at=now)
    return user


def _send(recipient: str, subject: str, body: str):
    return EmailServiceFactory.create().send(EmailMessage(recipient=recipient, subject=subject, body=body))


def send_invite(user: User, team_name: str | None = None):
    """Convite (admin do manifold ou administrador de uma equipe): a conta
    fica inativa até a pessoa definir a senha."""
    if not user.has_usable_password() or not user.is_active:
        user.is_active = False
        user.set_unusable_password()
        user.save(update_fields=["is_active", "password"])
    link = issue_link(user, ChallengeType.INVITE)
    intro = (
        f"Você foi convidado(a) para a equipe {team_name} no Orçamento Infra.\n\n"
        if team_name
        else "Você foi convidado(a) para o Orçamento Infra.\n\n"
    )
    result = _send(
        user.email,
        "Convite para o Orçamento Infra",
        (
            intro
            + "Para criar sua senha e ativar a conta, abra o link abaixo:\n\n"
            f"{link.url}\n\n"
            "O link vale por 72 horas e pode ser usado uma vez.\n"
            "No login, um código de verificação será enviado para este e-mail."
        ),
    )
    return link, result


def request_password_reset(email: str) -> bool:
    """Envia o link se a conta existir e estiver ativa; nunca diz se existe."""
    user = User.objects.filter(email__iexact=(email or "").strip(), is_active=True).first()
    if user is None:
        return False
    recent = AuthenticationChallenge.objects.filter(
        user=user,
        challenge_type=ChallengeType.PASSWORD_RESET,
        created_at__gte=timezone.now() - RESET_COOLDOWN,
    ).exists()
    if recent:
        return False
    link = issue_link(user, ChallengeType.PASSWORD_RESET)
    _send(
        user.email,
        "Redefinição de senha — Orçamento Infra",
        (
            "Recebemos um pedido para redefinir a sua senha.\n\n"
            f"{link.url}\n\n"
            "O link vale por 1 hora e pode ser usado uma vez.\n"
            "Se não foi você, ignore esta mensagem: a senha atual continua valendo."
        ),
    )
    return True


def notify_password_changed(user: User):
    _send(
        user.email,
        "Sua senha foi alterada — Orçamento Infra",
        (
            "A senha da sua conta foi alterada e as sessões abertas foram encerradas.\n"
            "Se não foi você, peça ao administrador para bloquear a conta."
        ),
    )
