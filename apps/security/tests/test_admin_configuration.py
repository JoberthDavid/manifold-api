"""Admin de segurança: chaves de assinatura, troca e verificação de tokens, página do serviço."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.security.models import (
    JwtSigningKey,
    Service,
    ServiceCredential,
    ServiceTechnicalEndpoint,
    TechnicalEndpoint,
)
from apps.security.services.jwt_keys import JwtSigningKeyService
from apps.security.services.service_credentials import ServiceCredentialService

User = get_user_model()


class AdminConfigurationTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(email="admin@example.com", password="admin-password-123")
        self.client.force_login(self.admin_user)
        self.service = Service.objects.create(name="Pricebook Engine")

    # Chaves de assinatura -------------------------------------------------

    def test_private_key_is_never_shown(self):
        key = JwtSigningKeyService.generate()
        for url in (
            reverse("admin:security_jwtsigningkey_changelist"),
            reverse("admin:security_jwtsigningkey_change", args=[key.pk]),
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, key.private_key)
            self.assertNotContains(response, 'name="private_key"')
        self.assertContains(self.client.get(reverse("admin:security_jwtsigningkey_changelist")), "Gerar nova chave")

    def test_generate_key_button(self):
        response = self.client.post(reverse("admin:security_jwtsigningkey_generate"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(JwtSigningKey.objects.count(), 1)
        self.assertFalse(self.client.get(reverse("admin:security_jwtsigningkey_add")).status_code == 200)

    def test_retire_keeps_at_least_one_active_key(self):
        only = JwtSigningKeyService.generate()
        url = reverse("admin:security_jwtsigningkey_changelist")
        self.client.post(url, {"action": "retire_keys", "_selected_action": [only.pk]})
        only.refresh_from_db()
        self.assertTrue(only.enabled and only.retired_at is None)

        newer = JwtSigningKeyService.generate()
        self.client.post(url, {"action": "retire_keys", "_selected_action": [only.pk]})
        only.refresh_from_db()
        newer.refresh_from_db()
        self.assertFalse(only.enabled)
        self.assertIsNotNone(only.retired_at)
        self.assertTrue(newer.enabled)

    # Tokens ---------------------------------------------------------------

    def test_token_prefix_is_stored(self):
        credential, token = ServiceCredentialService.create(name="Validação", service=self.service)
        self.assertEqual(credential.token_prefix, token[:6])
        response = self.client.get(reverse("admin:security_servicecredential_changelist"))
        self.assertContains(response, f"{token[:6]}…")
        self.assertContains(response, "Verificar token")

    def test_rotate_token(self):
        credential, old_token = ServiceCredentialService.create(name="Validação", service=self.service)
        response = self.client.post(
            reverse("admin:security_servicecredential_changelist"),
            {"action": "rotate_token", "_selected_action": [credential.pk]},
        )
        self.assertEqual(response.status_code, 200)
        credential.refresh_from_db()
        self.assertFalse(credential.enabled)
        new = ServiceCredential.objects.get(enabled=True)
        self.assertTrue(new.name.startswith("Validação ("))
        token = response.context["token"]
        self.assertEqual(ServiceCredentialService.inspect(token), new)
        self.assertContains(response, f"MANIFOLD_SERVICE_TOKEN={token}")
        self.assertContains(response, "foi desativada")

        # Trocar de novo não acumula datas no nome.
        again, _ = ServiceCredentialService.rotate(new)
        self.assertEqual(again.name.count("("), 1)
        self.assertNotEqual(ServiceCredentialService.inspect(old_token), None)

    def test_inspect_token(self):
        credential, token = ServiceCredentialService.create(name="Validação", service=self.service)
        endpoint = TechnicalEndpoint.objects.create(name="Calcular", http_method="POST", path="/api/x/")
        ServiceTechnicalEndpoint.objects.create(service=self.service, endpoint=endpoint)
        url = reverse("admin:security_servicecredential_inspect")

        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, {"token": f"Bearer {token}"})
        self.assertContains(response, "Pricebook Engine — Validação")
        self.assertContains(response, "ativa")
        self.assertContains(response, "POST /api/x/")
        self.assertNotContains(response, token)
        credential.refresh_from_db()
        self.assertIsNone(credential.last_used_at)  # verificar não conta como uso

        self.assertContains(self.client.post(url, {"token": "nao-existe"}), "Token desconhecido")

    def test_service_page_shows_credentials_and_endpoints(self):
        ServiceCredentialService.create(name="Validação", service=self.service)
        response = self.client.get(reverse("admin:security_service_change", args=[self.service.pk]))
        self.assertContains(response, "Credenciais (tokens) deste serviço")
        self.assertContains(response, "Endpoints que este serviço pode chamar")
