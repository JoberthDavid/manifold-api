from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import ReadOnlyPasswordHashField
from django.contrib.auth.models import Group

from . import account_links
from .models import Team, TeamMembership, User
from .services import SessionService


class UserCreationForm(forms.ModelForm):
    """Novo usuário: por convite (padrão) ou com senha definida aqui."""

    send_invite = forms.BooleanField(
        label="Enviar convite por e-mail",
        required=False,
        initial=True,
        help_text=(
            "A pessoa recebe um link (válido por 72 h) para criar a senha; a conta fica inativa até lá. "
            "Desmarque para definir a senha aqui."
        ),
    )
    password1 = forms.CharField(
        label="Senha",
        widget=forms.PasswordInput,
        required=False,
    )
    password2 = forms.CharField(
        label="Confirmação de senha",
        widget=forms.PasswordInput,
        required=False,
    )
    groups = forms.ModelMultipleChoiceField(
        label="Grupos",
        queryset=Group.objects.order_by("name"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Orçamentista, Revisor ou Cotador: o que o usuário pode fazer.",
    )

    class Meta:
        model = User
        fields = ("email", "first_name", "last_name")

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")

        if password1 != password2:
            self.add_error("password2", "As senhas não coincidem.")
        if not cleaned.get("send_invite") and not password1:
            self.add_error("password1", "Informe a senha ou marque Enviar convite.")

        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("send_invite"):
            user.set_unusable_password()
            user.is_active = False
        else:
            user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()
            self.save_m2m()

        return user

    def save_m2m(self):
        self.instance.groups.set(self.cleaned_data.get("groups") or [])


class UserChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(
        label="Senha",
        help_text=(
            "Senhas armazenadas não podem ser exibidas. "
            "Use a alteração de senha para definir uma nova senha."
        ),
    )

    class Meta:
        model = User
        fields = (
            "email",
            "password",
            "first_name",
            "last_name",
            "is_active",
            "is_staff",
            "is_superuser",
            "groups",
            "user_permissions",
        )


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    add_form = UserCreationForm
    form = UserChangeForm
    model = User

    list_display = (
        "email",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
    )

    list_filter = (
        "is_active",
        "is_staff",
        "is_superuser",
    )

    ordering = ("email",)

    search_fields = (
        "email",
        "first_name",
        "last_name",
    )

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "email",
                    "password",
                )
            },
        ),
        (
            "Informações pessoais",
            {
                "fields": (
                    "first_name",
                    "last_name",
                )
            },
        ),
        (
            "Permissões",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Datas",
            {
                "fields": (
                    "last_login",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "groups",
                    "send_invite",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    readonly_fields = (
        "last_login",
        "created_at",
        "updated_at",
    )

    actions = ("send_invites", "send_password_resets", "revoke_sessions")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change and form.cleaned_data.get("send_invite"):
            self._invite(request, obj)

    def _invite(self, request, user):
        _, result = account_links.send_invite(user)
        if result.is_sent:
            messages.success(request, f"Convite enviado para {user.email}.")
        else:
            messages.error(request, f"Não foi possível enviar o convite para {user.email}: {result.error}")

    @admin.action(description="Enviar convite (criar senha e ativar)")
    def send_invites(self, request, queryset):
        for user in queryset:
            self._invite(request, user)

    @admin.action(description="Enviar link de redefinição de senha")
    def send_password_resets(self, request, queryset):
        for user in queryset:
            link = account_links.issue_link(user, account_links.ChallengeType.PASSWORD_RESET)
            result = account_links._send(
                user.email,
                "Redefinição de senha — Orçamento Infra",
                (
                    "O administrador pediu a redefinição da sua senha.\n\n"
                    f"{link.url}\n\n"
                    "O link vale por 1 hora e pode ser usado uma vez."
                ),
            )
            if result.is_sent:
                messages.success(request, f"Link de redefinição enviado para {user.email}.")
            else:
                messages.error(request, f"Não foi possível enviar para {user.email}: {result.error}")

    @admin.action(description="Encerrar as sessões abertas")
    def revoke_sessions(self, request, queryset):
        total = sum(SessionService.revoke_active_sessions(user) for user in queryset)
        messages.success(request, f"{total} sessão(ões) encerrada(s).")


class TeamMembershipInline(admin.TabularInline):
    model = TeamMembership
    extra = 1
    autocomplete_fields = ("user",)
    fields = ("user", "is_admin", "created_at")
    readonly_fields = ("created_at",)


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "member_count", "created_by", "created_at")
    search_fields = ("name", "memberships__user__email")
    readonly_fields = ("created_by", "created_at")
    inlines = (TeamMembershipInline,)

    @admin.display(description="Membros")
    def member_count(self, team):
        return team.memberships.count()

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
