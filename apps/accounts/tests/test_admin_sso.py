"""Login integrado: o admin do Manifold abre o admin de outro app com um JWT de uso único."""

import jwt
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AdminApplication, AdminApplicationAccess
from apps.security.services.jwt_keys import JwtSigningKeyService

User = get_user_model()


class AdminSsoTests(TestCase):
    def setUp(self):
        JwtSigningKeyService.generate()
        self.app = AdminApplication.objects.create(
            slug="pricebook-engine", name="Pricebook Engine",
            login_url="http://127.0.0.1:8003/admin/sso/", audience="pricebook-engine-admin",
        )  # fmt: skip
        self.staff = User.objects.create_user(
            email="ana@example.com", password="senha-forte-123", first_name="Ana", last_name="Lima", is_staff=True
        )

    def open(self, user):
        self.client.force_login(user)
        return self.client.get(reverse("admin_open_application", args=[self.app.slug]))

    def claims(self, response):
        token = response.context["token"]
        return jwt.decode(token, options={"verify_signature": False}, audience="pricebook-engine-admin")

    def test_user_without_access_is_refused(self):
        self.assertEqual(self.open(self.staff).status_code, 403)

    def test_user_with_access_gets_a_short_one_time_token(self):
        AdminApplicationAccess.objects.create(user=self.staff, application=self.app, is_admin=False)
        response = self.open(self.staff)

        self.assertContains(response, 'action="http://127.0.0.1:8003/admin/sso/"')
        claims = self.claims(response)
        self.assertEqual(claims["sub"], f"user:{self.staff.pk}")
        self.assertEqual(claims["aud"], "pricebook-engine-admin")
        self.assertEqual(claims["scope"], ["admin:login"])
        self.assertEqual((claims["email"], claims["given_name"], claims["family_name"]), ("ana@example.com", "Ana", "Lima"))
        self.assertFalse(claims["app_admin"])
        self.assertLessEqual(claims["exp"] - claims["iat"], 60)
        self.assertTrue(claims["jti"])

    def test_disabled_access_or_app_is_refused(self):
        AdminApplicationAccess.objects.create(user=self.staff, application=self.app, enabled=False)
        self.assertEqual(self.open(self.staff).status_code, 403)
        self.app.enabled = False
        self.app.save()
        superuser = User.objects.create_superuser(email="root@example.com", password="senha-forte-123")
        self.assertEqual(self.open(superuser).status_code, 404)

    def test_manifold_superuser_enters_as_admin(self):
        superuser = User.objects.create_superuser(email="root@example.com", password="senha-forte-123")
        self.assertTrue(self.claims(self.open(superuser))["app_admin"])

    def test_admin_index_lists_the_apps_the_user_can_open(self):
        AdminApplicationAccess.objects.create(user=self.staff, application=self.app)
        self.staff.is_superuser = True
        self.staff.save()
        self.client.force_login(self.staff)
        index = self.client.get(reverse("admin:index"))
        self.assertContains(index, "Abrir outro admin")
        self.assertContains(index, reverse("admin_open_application", args=["pricebook-engine"]))

    def test_anonymous_goes_to_login(self):
        response = self.client.get(reverse("admin_open_application", args=[self.app.slug]))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_reserved_claims_cannot_be_overridden(self):
        from apps.security.services.jwt_tokens import JwtTokenService

        with self.assertRaises(ValueError):
            JwtTokenService.issue(subject="user:1", audience="x", scopes=["a"], extra_claims={"aud": "outro"})
