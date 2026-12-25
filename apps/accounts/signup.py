"""Cadastro público e convite pelo administrador da equipe.

Cadastro: a pessoa informa e-mail e nome de exibição e aceita os termos; o
manifold cria a conta inativa e envia o link de confirmação. A senha é
definida ao abrir o link (como no convite), então nada é guardado antes
de a pessoa provar que o e-mail é dela, e ninguém consegue trocar a senha
de um cadastro alheio ainda não confirmado.

A resposta é sempre a mesma, exista ou não conta com o e-mail.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from . import account_links
from .models import AuthenticationChallenge, Team, TeamMembership, User

ChallengeType = AuthenticationChallenge.ChallengeType

# Reenvio do link do cadastro no máximo a cada 2 minutos por e-mail.
RESEND_COOLDOWN = timedelta(minutes=2)
# Cadastro não confirmado é apagado depois de 7 dias.
PENDING_DAYS = 7


class SignupError(ValueError):
    """Dados do cadastro inválidos (por campo)."""

    def __init__(self, errors: dict[str, list[str]]):
        self.errors = errors
        super().__init__(str(errors))


def terms_version() -> str:
    return str(getattr(settings, "MANIFOLD_TERMS_VERSION", "2026-12"))


def signup_groups() -> list[Group]:
    names = list(getattr(settings, "MANIFOLD_SIGNUP_GROUPS", []) or [])
    return list(Group.objects.filter(name__in=names)) if names else []


def clean_signup(data: dict) -> tuple[str, str]:
    errors: dict[str, list[str]] = {}
    email = str(data.get("email") or "").strip().lower()
    name = str(data.get("name") or "").strip()
    try:
        validate_email(email)
    except ValidationError:
        errors["email"] = ["Informe um e-mail válido."]
    if not name:
        errors["name"] = ["Informe como você quer aparecer no sistema."]
    if data.get("accept_terms") is not True:
        errors["accept_terms"] = ["Aceite os termos de uso e a política de privacidade."]
    if errors:
        raise SignupError(errors)
    return email, name[:150]


def _recent_link(user: User, challenge_type: str) -> bool:
    return AuthenticationChallenge.objects.filter(
        user=user,
        challenge_type=challenge_type,
        created_at__gte=timezone.now() - RESEND_COOLDOWN,
    ).exists()


def _is_pending_signup(user: User) -> bool:
    return (
        not user.is_active
        and user.last_login is None
        and AuthenticationChallenge.objects.filter(user=user, challenge_type=ChallengeType.SIGNUP).exists()
    )


def send_signup_link(user: User):
    link = account_links.issue_link(user, ChallengeType.SIGNUP)
    account_links._send(
        user.email,
        "Confirme seu cadastro — Orçamento Infra",
        (
            "Recebemos um cadastro com este e-mail no Orçamento Infra.\n\n"
            "Para confirmar o e-mail, criar sua senha e começar o teste grátis de 14 dias, abra o link abaixo:\n\n"
            f"{link.url}\n\n"
            "O link vale por 72 horas e pode ser usado uma vez.\n"
            "Se não foi você, ignore esta mensagem: a conta não será criada."
        ),
    )
    return link


def _send_already_registered(user: User) -> None:
    account_links._send(
        user.email,
        "Você já tem conta — Orçamento Infra",
        (
            "Recebemos um pedido de cadastro com este e-mail, mas ele já tem uma conta no Orçamento Infra.\n\n"
            f"Para entrar, use {account_links.app_url()}/login. "
            "Se esqueceu a senha, use a opção \"Esqueci minha senha\" na tela de login.\n"
            "Se não foi você, ignore esta mensagem."
        ),
    )


def request_signup(data: dict) -> str:
    """Cadastra (ou reenvia o link). Devolve o que aconteceu, para testes e
    logs; a API responde sempre a mesma coisa."""
    email, name = clean_signup(data)
    user = User.objects.filter(email__iexact=email).first()

    if user is not None and user.is_active:
        cooldown_key = f"signup:ja-cadastrado:{user.pk}"
        if cache.add(cooldown_key, 1, timeout=int(RESEND_COOLDOWN.total_seconds())):
            _send_already_registered(user)
        return "ALREADY_ACTIVE"

    if user is not None:
        if not _is_pending_signup(user) or _recent_link(user, ChallengeType.SIGNUP):
            return "IGNORED"
        send_signup_link(user)
        return "RESENT"

    with transaction.atomic():
        user = User(email=email, first_name=name, is_active=False)
        user.set_unusable_password()
        user.terms_accepted_at = timezone.now()
        user.terms_version = terms_version()
        user.save()
        groups = signup_groups()
        if groups:
            user.groups.add(*groups)
    send_signup_link(user)
    return "CREATED"


def purge_pending(days: int = PENDING_DAYS, *, dry_run: bool = False) -> list[str]:
    """Apaga os cadastros não confirmados há mais de ``days`` dias."""
    limit = timezone.now() - timedelta(days=days)
    candidates = User.objects.filter(
        is_active=False,
        last_login__isnull=True,
        authentication_challenges__challenge_type=ChallengeType.SIGNUP,
    ).distinct()
    removed = []
    for user in candidates:
        links = AuthenticationChallenge.objects.filter(user=user, challenge_type=ChallengeType.SIGNUP)
        if links.filter(consumed_at__isnull=False).exists() or links.filter(created_at__gte=limit).exists():
            continue
        removed.append(user.email)
        if not dry_run:
            user.delete()
    return removed


# ---------------------------------------------------------------------
# Convite pelo administrador da equipe
# ---------------------------------------------------------------------


class InviteError(ValueError):
    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(detail)


def team_invites_per_day() -> int:
    return int(getattr(settings, "MANIFOLD_TEAM_INVITES_PER_DAY", 10))


def _count_team_invite(team: Team) -> None:
    key = f"convites-equipe:{team.pk}:{timezone.localdate().isoformat()}"
    cache.add(key, 0, timeout=26 * 3600)
    if cache.incr(key) > team_invites_per_day():
        raise InviteError(
            f"Limite de {team_invites_per_day()} convites por dia para esta equipe. Tente de novo amanhã."
        )


def invite_to_team(team: Team, email: str) -> User:
    """Cria a conta inativa (sem teste pessoal), inclui na equipe e envia o
    convite. Para quem tem convite pendente, reenvia."""
    from apps.billing import accounts as billing_accounts

    email = str(email or "").strip().lower()
    try:
        validate_email(email)
    except ValidationError as exc:
        raise InviteError("Informe um e-mail válido.") from exc

    user = User.objects.filter(email__iexact=email).first()
    if user is not None and user.is_active:
        raise InviteError("Esse e-mail já tem conta ativa: inclua como membro.")
    if user is not None and user.last_login is not None:
        raise InviteError("Essa conta foi desativada. Fale com o administrador do sistema.")

    _count_team_invite(team)
    with transaction.atomic():
        if user is None:
            user = User(email=email, is_active=False)
            user.set_unusable_password()
            user.save()
            groups = signup_groups()
            if groups:
                user.groups.add(*groups)
            billing_accounts.without_trial(user)
        TeamMembership.objects.get_or_create(team=team, user=user)
    account_links.send_invite(user, team_name=team.name)
    return user
