from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User


class CurrentUserProfileTests(TestCase):
    def setUp(self):
        self.old_password = "Current-HR-Password!2026"
        self.user = User.objects.create_user(
            email="hr@example.com",
            password=self.old_password,
            first_name="Harriet",
            last_name="Manager",
            role=User.Role.HR_MANAGER,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_user_can_update_own_name_and_email(self):
        response = self.client.patch(
            "/api/accounts/me/",
            {
                "first_name": "Harper",
                "email": "harper@example.com",
                "current_password": self.old_password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Harper")
        self.assertEqual(self.user.email, "harper@example.com")
        self.assertEqual(response.data["role"], User.Role.HR_MANAGER)

    def test_email_change_requires_current_password_and_unique_address(self):
        User.objects.create_user(
            email="existing@example.com",
            password="Another-HR-Password!2026",
        )

        missing_password = self.client.patch(
            "/api/accounts/me/",
            {"email": "new@example.com"},
            format="json",
        )
        wrong_password = self.client.patch(
            "/api/accounts/me/",
            {
                "email": "new@example.com",
                "current_password": "wrong-password",
            },
            format="json",
        )
        duplicate_email = self.client.patch(
            "/api/accounts/me/",
            {
                "email": "existing@example.com",
                "current_password": self.old_password,
            },
            format="json",
        )

        self.assertEqual(missing_password.status_code, 400)
        self.assertEqual(wrong_password.status_code, 400)
        self.assertEqual(duplicate_email.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "hr@example.com")

    def test_user_cannot_change_own_role(self):
        response = self.client.patch(
            "/api/accounts/me/",
            {"role": User.Role.EMPLOYEE},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, User.Role.HR_MANAGER)

    def test_user_can_change_password_after_current_password_and_policy_checks(self):
        new_password = "Different-HR-Password!2026"
        response = self.client.post(
            "/api/accounts/me/password/",
            {
                "current_password": self.old_password,
                "new_password": new_password,
                "confirm_password": new_password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))
        self.assertFalse(self.user.check_password(self.old_password))

    def test_password_change_rejects_wrong_current_password_and_mismatch(self):
        requests = [
            {
                "current_password": "wrong-password",
                "new_password": "Different-HR-Password!2026",
                "confirm_password": "Different-HR-Password!2026",
            },
            {
                "current_password": self.old_password,
                "new_password": "Different-HR-Password!2026",
                "confirm_password": "Other-HR-Password!2026",
            },
        ]

        for data in requests:
            with self.subTest(data=data):
                response = self.client.post(
                    "/api/accounts/me/password/",
                    data,
                    format="json",
                )
                self.assertEqual(response.status_code, 400)

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.old_password))
