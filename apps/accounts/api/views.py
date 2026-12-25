from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import (
    AuthenticationService,
    AuthenticationStatus,
)

from .throttling import (
    AccountLinkIPThrottle,
    LoginEmailThrottle,
    LoginIPThrottle,
    PasswordResetEmailThrottle,
    PasswordResetIPThrottle,
    SignupEmailThrottle,
    SignupIPThrottle,
    TwoFactorIPThrottle,
)
from .serializers import (
    AuthenticationResponseSerializer,
    LoginSerializer,
    TwoFactorVerifySerializer,
)


class AuthenticationResponseMixin:
    STATUS_HTTP_MAPPING = {
        AuthenticationStatus.INVALID_CREDENTIALS: status.HTTP_401_UNAUTHORIZED,
        AuthenticationStatus.INACTIVE_USER: status.HTTP_403_FORBIDDEN,
        AuthenticationStatus.TWO_FACTOR_REQUIRED: status.HTTP_200_OK,
        AuthenticationStatus.TWO_FACTOR_INVALID_CODE: status.HTTP_400_BAD_REQUEST,
        AuthenticationStatus.TWO_FACTOR_EXPIRED: status.HTTP_400_BAD_REQUEST,
        AuthenticationStatus.TWO_FACTOR_EXHAUSTED: status.HTTP_400_BAD_REQUEST,
        AuthenticationStatus.TWO_FACTOR_REVOKED: status.HTTP_400_BAD_REQUEST,
        AuthenticationStatus.EMAIL_DELIVERY_FAILED: (
            status.HTTP_503_SERVICE_UNAVAILABLE
        ),
        AuthenticationStatus.AUTHENTICATED: status.HTTP_200_OK,
    }

    @classmethod
    def _build_response(cls, result):
        data = {
            "status": result.status.value,
            "challenge_id": result.challenge_id,
            "attempts_remaining": result.attempts_remaining,
            "token": result.token,
        }

        serializer = AuthenticationResponseSerializer(data=data)
        serializer.is_valid(raise_exception=True)

        http_status = cls.STATUS_HTTP_MAPPING.get(
            result.status,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

        return Response(
            serializer.data,
            status=http_status,
        )


class LoginView(AuthenticationResponseMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginEmailThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = AuthenticationService.login(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        return self._build_response(result)


class TwoFactorVerifyView(AuthenticationResponseMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [TwoFactorIPThrottle]

    def post(self, request):
        serializer = TwoFactorVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = AuthenticationService.verify_two_factor(
            challenge_id=serializer.validated_data["challenge_id"],
            code=serializer.validated_data["code"],
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        return self._build_response(result)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = request.auth

        if not token:
            return Response(
                {"detail": "Sessão inválida."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        revoked = AuthenticationService.logout(token)

        if not revoked:
            return Response(
                {"detail": "Sessão inválida."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        return Response(
            {"status": "LOGGED_OUT"},
            status=status.HTTP_200_OK,
        )


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        from apps.security.services import user_access

        teams = user.team_memberships.select_related("team").order_by("team__name")
        return Response(
            {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "is_active": user.is_active,
                "is_superuser": user.is_superuser,
                "groups": sorted(user.groups.values_list("name", flat=True)),
                "teams": [{"id": m.team_id, "name": m.team.name, "is_admin": m.is_admin} for m in teams],
                # "integração/operação" que o gateway libera para o usuário.
                "permissions": user_access.allowed_operations(user),
            },
            status=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------
# Convite e redefinição de senha (links por e-mail de uso único)
# ---------------------------------------------------------------------

import re  # noqa: E402

from django.core.exceptions import ValidationError as DjangoValidationError  # noqa: E402
from django.db import transaction  # noqa: E402

from apps.accounts import account_links, signup  # noqa: E402
from apps.accounts.models import Team, TeamMembership, User  # noqa: E402
from apps.billing import limits as billing_limits  # noqa: E402
from apps.billing import switch as billing_switch  # noqa: E402

INVALID_LINK = "Link inválido ou vencido. Peça um novo."


def _password_errors(exc: DjangoValidationError) -> Response:
    return Response({"password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)


class InviteView(APIView):
    """GET ?token= mostra para qual e-mail é o convite; POST cria a senha."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AccountLinkIPThrottle]

    def get(self, request):
        try:
            challenge = account_links.find_link(request.query_params.get("token", ""), account_links.ChallengeType.INVITE)
        except account_links.InvalidLink:
            return Response({"detail": INVALID_LINK}, status=status.HTTP_400_BAD_REQUEST)
        user = challenge.user
        return Response({"email": user.email, "first_name": user.first_name, "last_name": user.last_name})

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            user = account_links.use_link(
                str(data.get("token") or ""),
                account_links.ChallengeType.INVITE,
                str(data.get("password") or ""),
                first_name=data.get("first_name"),
                last_name=data.get("last_name"),
            )
        except account_links.InvalidLink:
            return Response({"detail": INVALID_LINK}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoValidationError as exc:
            return _password_errors(exc)
        return Response({"status": "ACTIVATED", "email": user.email})


class SignupView(APIView):
    """Cadastro público. GET: se está aberto e a versão dos termos. POST
    {email, name, accept_terms}: sempre a mesma resposta, exista ou não
    conta com o e-mail (não revela quem tem conta)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [SignupIPThrottle, SignupEmailThrottle]

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        return Response({"open": billing_switch.signup_on(), "terms_version": signup.terms_version()})

    def post(self, request):
        if not billing_switch.signup_on():
            return Response(
                {"detail": "O cadastro público está fechado.", "code": "cadastro_fechado"},
                status=status.HTTP_403_FORBIDDEN,
            )
        data = request.data if isinstance(request.data, dict) else {}
        try:
            signup.request_signup(data)
        except signup.SignupError as exc:
            return Response(exc.errors, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"detail": "Se o e-mail puder ser cadastrado, enviamos um link para confirmar. Confira a caixa de entrada."},
            status=status.HTTP_202_ACCEPTED,
        )


class SignupConfirmView(APIView):
    """GET ?token= mostra o e-mail do cadastro; POST {token, password}
    confirma o e-mail, cria a senha e ativa a conta (começa o teste)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AccountLinkIPThrottle]

    def get(self, request):
        try:
            challenge = account_links.find_link(request.query_params.get("token", ""), account_links.ChallengeType.SIGNUP)
        except account_links.InvalidLink:
            return Response({"detail": INVALID_LINK}, status=status.HTTP_400_BAD_REQUEST)
        user = challenge.user
        return Response({"email": user.email, "name": user.first_name})

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            user = account_links.use_link(
                str(data.get("token") or ""),
                account_links.ChallengeType.SIGNUP,
                str(data.get("password") or ""),
            )
        except account_links.InvalidLink:
            return Response({"detail": INVALID_LINK}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoValidationError as exc:
            return _password_errors(exc)
        return Response({"status": "ACTIVATED", "email": user.email})


class PasswordResetRequestView(APIView):
    """Sempre 200: não revela se o e-mail tem conta."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PasswordResetIPThrottle, PasswordResetEmailThrottle]

    def post(self, request):
        email = request.data.get("email") if isinstance(request.data, dict) else ""
        account_links.request_password_reset(str(email or ""))
        return Response(
            {"detail": "Se o e-mail tiver uma conta ativa, enviamos um link para redefinir a senha."}
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AccountLinkIPThrottle]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            user = account_links.use_link(
                str(data.get("token") or ""),
                account_links.ChallengeType.PASSWORD_RESET,
                str(data.get("password") or ""),
            )
        except account_links.InvalidLink:
            return Response({"detail": INVALID_LINK}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoValidationError as exc:
            return _password_errors(exc)
        account_links.notify_password_changed(user)
        return Response({"status": "PASSWORD_CHANGED"})


# ---------------------------------------------------------------------
# Equipes
# ---------------------------------------------------------------------


def _team(team: Team, user) -> dict:
    memberships = list(team.memberships.select_related("user").order_by("user__email"))
    return {
        "id": team.id,
        "name": team.name,
        "member_limit": billing_limits.team_limit(team),
        "is_admin": any(m.user_id == user.id and m.is_admin for m in memberships),
        "members": [
            {
                "user_id": m.user_id,
                "email": m.user.email,
                "name": f"{m.user.first_name} {m.user.last_name}".strip(),
                "is_admin": m.is_admin,
                "pending": not m.user.is_active,
            }
            for m in memberships
        ],
    }


def _users_by_email(emails) -> tuple[list[User], list[str]]:
    wanted = {str(email).strip().lower() for email in emails or [] if str(email).strip()}
    found = list(User.objects.filter(is_active=True, email__iregex=r"^(" + "|".join(map(re.escape, wanted)) + r")$")) if wanted else []
    missing = sorted(wanted - {user.email.lower() for user in found})
    return found, missing


class TeamListView(APIView):
    """GET: equipes do usuário. POST {name, member_emails}: cria; quem cria
    entra como administrador da equipe."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        teams = Team.objects.filter(memberships__user=request.user).distinct()
        return Response([_team(team, request.user) for team in teams])

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        name = str(data.get("name") or "").strip()
        if not name:
            return Response({"name": ["Informe o nome da equipe."]}, status=status.HTTP_400_BAD_REQUEST)
        members, missing = _users_by_email(data.get("member_emails") or [])
        if missing:
            return Response(
                {
                    "member_emails": [
                        f"Sem conta ativa: {', '.join(missing)}. Crie a equipe e convide por e-mail na tela da equipe."
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            billing_limits.check_new_team(
                1 + len({user.pk for user in members} - {request.user.pk}), user=request.user
            )
        except billing_limits.MemberLimitReached as exc:
            return Response(exc.as_response_data(), status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            team = Team.objects.create(name=name[:150], created_by=request.user)
            TeamMembership.objects.create(team=team, user=request.user, is_admin=True)
            for user in members:
                if user.pk != request.user.pk:
                    TeamMembership.objects.create(team=team, user=user)
        return Response(_team(team, request.user), status=status.HTTP_201_CREATED)


def _team_for(request, team_id, *, admin=False):
    membership = (
        TeamMembership.objects.select_related("team")
        .filter(team_id=team_id, user=request.user)
        .first()
    )
    if membership is None:
        return None, Response({"detail": "Equipe não encontrada."}, status=status.HTTP_404_NOT_FOUND)
    if admin and not membership.is_admin:
        return None, Response(
            {"detail": "Só quem administra a equipe pode alterá-la."}, status=status.HTTP_403_FORBIDDEN
        )
    return membership.team, None


class TeamDetailView(APIView):
    """PATCH {name}: renomeia; DELETE: apaga (administradores da equipe)."""

    permission_classes = [IsAuthenticated]

    def patch(self, request, team_id):
        team, error = _team_for(request, team_id, admin=True)
        if error:
            return error
        name = str((request.data or {}).get("name") or "").strip()
        if not name:
            return Response({"name": ["Informe o nome da equipe."]}, status=status.HTTP_400_BAD_REQUEST)
        team.name = name[:150]
        team.save(update_fields=["name"])
        return Response(_team(team, request.user))

    def delete(self, request, team_id):
        team, error = _team_for(request, team_id, admin=True)
        if error:
            return error
        team.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamMembersView(APIView):
    """POST {email, is_admin}: inclui um membro (administradores). Sem conta
    com o e-mail, cria a conta inativa e envia o convite (a pessoa entra só
    com o acesso da equipe). Respeita o limite de membros do plano."""

    permission_classes = [IsAuthenticated]

    def post(self, request, team_id):
        team, error = _team_for(request, team_id, admin=True)
        if error:
            return error
        data = request.data if isinstance(request.data, dict) else {}
        users, missing = _users_by_email([data.get("email")])
        target = users[0] if users else User.objects.filter(email__iexact=str(data.get("email") or "").strip()).first()
        already_member = target is not None and team.memberships.filter(user=target).exists()
        if not already_member:
            try:
                billing_limits.check_can_add(team, user=request.user)
            except billing_limits.MemberLimitReached as exc:
                return Response(exc.as_response_data(), status=status.HTTP_400_BAD_REQUEST)
        if missing or not users:
            try:
                signup.invite_to_team(team, str(data.get("email") or ""))
            except signup.InviteError as exc:
                return Response({"email": [exc.detail]}, status=status.HTTP_400_BAD_REQUEST)
            return Response(_team(team, request.user), status=status.HTTP_201_CREATED)
        membership, _ = TeamMembership.objects.get_or_create(team=team, user=users[0])
        membership.is_admin = bool(data.get("is_admin", membership.is_admin))
        membership.save(update_fields=["is_admin"])
        return Response(_team(team, request.user), status=status.HTTP_201_CREATED)


class TeamMemberDetailView(APIView):
    """DELETE: retira o membro (administradores) ou sai da equipe (o próprio).
    A equipe nunca fica sem membro nem sem administrador."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, team_id, user_id):
        leaving = int(user_id) == request.user.pk
        team, error = _team_for(request, team_id, admin=not leaving)
        if error:
            return error
        membership = TeamMembership.objects.filter(team=team, user_id=user_id).first()
        if membership is None:
            return Response({"detail": "Membro não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        others = team.memberships.exclude(pk=membership.pk)
        if not others.exists():
            return Response(
                {"detail": "A equipe precisa de pelo menos um membro: apague a equipe em vez disso."},
                status=status.HTTP_409_CONFLICT,
            )
        if membership.is_admin and not others.filter(is_admin=True).exists():
            return Response(
                {"detail": "A equipe precisa de um administrador: torne outro membro administrador antes."},
                status=status.HTTP_409_CONFLICT,
            )
        membership.delete()
        return Response(_team(team, request.user) if not leaving else {"status": "LEFT"})
