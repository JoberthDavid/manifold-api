from django.urls import path

from .views import (
    InviteView,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    SignupConfirmView,
    SignupView,
    TeamDetailView,
    TeamListView,
    TeamMemberDetailView,
    TeamMembersView,
    TwoFactorVerifyView,
)


app_name = "accounts-api"

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("2fa/verify/", TwoFactorVerifyView.as_view(), name="two-factor-verify"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("me/", MeView.as_view(), name="me"),
    path("invite/", InviteView.as_view(), name="invite"),
    path("signup/", SignupView.as_view(), name="signup"),
    path("signup/confirm/", SignupConfirmView.as_view(), name="signup-confirm"),
    path("password/reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    path("password/reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("teams/", TeamListView.as_view(), name="teams"),
    path("teams/<int:team_id>/", TeamDetailView.as_view(), name="team"),
    path("teams/<int:team_id>/members/", TeamMembersView.as_view(), name="team-members"),
    path("teams/<int:team_id>/members/<int:user_id>/", TeamMemberDetailView.as_view(), name="team-member"),
]
