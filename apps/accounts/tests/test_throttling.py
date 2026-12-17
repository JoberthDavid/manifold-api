"""Limite de tentativas nas rotas públicas de conta (R2)."""

from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import User

RATES = {
    "login_ip": "5/hour",
    "login_email": "3/hour",
    "two_factor_ip": "3/hour",
    "password_reset_ip": "5/hour",
    "password_reset_email": "2/hour",
    "account_link_ip": "3/hour",
}


@patch.object(SimpleRateThrottle, "THROTTLE_RATES", RATES)
class AccountThrottleTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        User.objects.create_user(email="ana@example.com", password="Senha-forte-123!")

    def _login(self, email, password="errada", **extra):
        return self.client.post(
            "/api/auth/login/", {"email": email, "password": password}, format="json", **extra
        )

    def test_login_limited_by_email_with_retry_after(self):
        for _ in range(3):
            self.assertEqual(self._login("ana@example.com").status_code, 401)

        response = self._login("ANA@example.com ")

        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)
        # A senha certa também espera: o limite vale antes de conferir.
        self.assertEqual(self._login("ana@example.com", "Senha-forte-123!").status_code, 429)

    def test_login_limited_by_ip_across_emails(self):
        for index in range(5):
            self.assertEqual(self._login(f"user{index}@example.com").status_code, 401)

        self.assertEqual(self._login("outro@example.com").status_code, 429)

    def test_other_email_is_not_affected_by_email_limit(self):
        for _ in range(3):
            self._login("ana@example.com")

        self.assertEqual(self._login("bia@example.com").status_code, 401)

    def test_two_factor_verify_limited_by_ip(self):
        payload = {"challenge_id": "00000000-0000-0000-0000-000000000000", "code": "000000"}
        for _ in range(3):
            self.assertNotEqual(
                self.client.post("/api/auth/2fa/verify/", payload, format="json").status_code, 429
            )

        response = self.client.post("/api/auth/2fa/verify/", payload, format="json")

        self.assertEqual(response.status_code, 429)

    def test_password_reset_limited_by_email(self):
        for _ in range(2):
            response = self.client.post(
                "/api/auth/password/reset/", {"email": "ana@example.com"}, format="json"
            )
            self.assertEqual(response.status_code, 200)

        response = self.client.post(
            "/api/auth/password/reset/", {"email": "ana@example.com"}, format="json"
        )

        self.assertEqual(response.status_code, 429)

    def test_invite_and_reset_confirm_share_link_limit(self):
        for _ in range(2):
            self.assertEqual(self.client.get("/api/auth/invite/?token=x").status_code, 400)
        self.assertEqual(
            self.client.post(
                "/api/auth/password/reset/confirm/", {"token": "x", "password": "y"}, format="json"
            ).status_code,
            400,
        )

        self.assertEqual(self.client.get("/api/auth/invite/?token=x").status_code, 429)

    def test_behind_proxy_each_client_ip_counts_separately(self):
        with override_settings(REST_FRAMEWORK={**_rest_framework(), "NUM_PROXIES": 1}):
            for index in range(5):
                self._login(f"u{index}@example.com", HTTP_X_FORWARDED_FOR="203.0.113.1")
            blocked = self._login("x@example.com", HTTP_X_FORWARDED_FOR="203.0.113.1")
            # Um IP forjado pelo cliente antes do proxy não escapa do limite:
            # vale o último, o que o proxy acrescentou.
            spoofed = self._login("y@example.com", HTTP_X_FORWARDED_FOR="10.9.9.9, 203.0.113.1")
            other = self._login("z@example.com", HTTP_X_FORWARDED_FOR="198.51.100.7")

        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(spoofed.status_code, 429)
        self.assertEqual(other.status_code, 401)


def _rest_framework():
    from django.conf import settings

    return dict(settings.REST_FRAMEWORK)


class ThrottleSettingsTests(TestCase):
    def test_default_rates_are_configured(self):
        rates = api_settings.DEFAULT_THROTTLE_RATES
        for scope in RATES:
            self.assertIn(scope, rates)


@patch.object(SimpleRateThrottle, "THROTTLE_RATES", RATES)
class ThrottleCorsTests(TestCase):
    def test_retry_after_is_exposed_to_the_eng_app(self):
        client = APIClient()
        origin = {"HTTP_ORIGIN": "http://localhost:4200"}
        for _ in range(4):
            response = client.post(
                "/api/auth/login/", {"email": "x@example.com", "password": "y"}, format="json", **origin
            )

        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers["Access-Control-Expose-Headers"])
