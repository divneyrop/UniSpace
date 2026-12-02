from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase


class UserManagerTests(TestCase):
    def test_create_user_normalizes_email_and_hashes_password(self):
        user = get_user_model().objects.create_user(
            'Student@Example.edu',
            'A-strong-test-password-2026',
        )

        self.assertEqual(user.email, 'student@example.edu')
        self.assertTrue(user.check_password('A-strong-test-password-2026'))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_platform_admin)

    def test_email_is_unique_after_normalization(self):
        user_model = get_user_model()
        user_model.objects.create_user('Student@Example.edu', 'test-password')

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                user_model.objects.create_user('student@example.edu', 'test-password')

    def test_create_superuser_sets_platform_admin_flags(self):
        user = get_user_model().objects.create_superuser(
            'admin@example.edu',
            'A-strong-test-password-2026',
        )

        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_platform_admin)
