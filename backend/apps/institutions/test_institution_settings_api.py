from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .booking_policies import (
    PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
    PLATFORM_MAX_BOOKING_DURATION_MINUTES,
)
from .models import Institution, InstitutionMembership


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class InstitutionSettingsAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.institution = Institution.objects.create(
            name='Settings University',
            email='settings@example.edu',
            phone='+254700000000',
            status=Institution.Status.ACTIVE,
            max_booking_duration_minutes=120,
            max_advance_booking_days=30,
        )
        self.admin = self.create_member(
            'admin@example.edu', InstitutionMembership.Role.INSTITUTION_ADMIN,
            self.institution,
        )
        self.url = reverse('institution-settings', kwargs={'pk': self.institution.pk})

    def create_member(self, email, role, institution=None):
        institution = institution or self.institution
        user = get_user_model().objects.create_user(email, 'test-password')
        InstitutionMembership.objects.create(
            user=user,
            institution=institution,
            role=role,
            status=InstitutionMembership.Status.ACTIVE,
        )
        return user

    def authenticate(self, user=None, institution=None):
        self.client.force_authenticate(user or self.admin)
        headers = {}
        if institution is not None:
            headers['HTTP_X_INSTITUTION_ID'] = str(institution.pk)
        return headers

    def test_admin_get_returns_settings_and_platform_caps(self):
        response = self.client.get(self.url, **self.authenticate(self.admin, self.institution))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['id'], str(self.institution.pk))
        self.assertEqual(response.data['name'], 'Settings University')
        self.assertEqual(response.data['email'], 'settings@example.edu')
        self.assertEqual(response.data['phone'], '+254700000000')
        self.assertEqual(response.data['status'], 'active')
        self.assertEqual(response.data['max_booking_duration_minutes'], 120)
        self.assertEqual(response.data['max_advance_booking_days'], 30)
        self.assertEqual(
            response.data['platform_max_booking_duration_minutes'],
            PLATFORM_MAX_BOOKING_DURATION_MINUTES,
        )
        self.assertEqual(
            response.data['platform_max_advance_booking_days'],
            PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
        )
        self.assertIn('created_at', response.data)
        self.assertIn('updated_at', response.data)

    def test_admin_patch_normalizes_contact_fields(self):
        response = self.client.patch(
            self.url,
            {'name': 'Updated University', 'email': '  REGISTRAR@EXAMPLE.EDU  ', 'phone': ''},
            format='json',
            **self.authenticate(self.admin, self.institution),
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['name'], 'Updated University')
        self.assertEqual(response.data['email'], 'registrar@example.edu')
        self.assertEqual(response.data['phone'], '')
        self.institution.refresh_from_db()
        self.assertEqual(self.institution.email, 'registrar@example.edu')

    def test_platform_cap_boundaries_are_accepted_and_null_clears_overrides(self):
        response = self.client.patch(
            self.url,
            {
                'max_booking_duration_minutes': 1,
                'max_advance_booking_days': 1,
            },
            format='json',
            **self.authenticate(self.admin, self.institution),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['max_booking_duration_minutes'], 1)
        self.assertEqual(response.data['max_advance_booking_days'], 1)

        response = self.client.patch(
            self.url,
            {
                'max_booking_duration_minutes': PLATFORM_MAX_BOOKING_DURATION_MINUTES,
                'max_advance_booking_days': PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
            },
            format='json',
            **self.authenticate(self.admin, self.institution),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data['max_booking_duration_minutes'],
            PLATFORM_MAX_BOOKING_DURATION_MINUTES,
        )
        self.assertEqual(
            response.data['max_advance_booking_days'],
            PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
        )

        response = self.client.patch(
            self.url,
            {'max_booking_duration_minutes': None, 'max_advance_booking_days': None},
            format='json',
            **self.authenticate(self.admin, self.institution),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data['max_booking_duration_minutes'])
        self.assertIsNone(response.data['max_advance_booking_days'])

    def test_invalid_caps_return_field_errors_without_writing(self):
        invalid_values = (0, 241, -1, 'abc', 1.5)
        for field, value in (
            ('max_booking_duration_minutes', value)
            for value in invalid_values
        ):
            with self.subTest(field=field, value=value):
                response = self.client.patch(
                    self.url,
                    {field: value},
                    format='json',
                    **self.authenticate(self.admin, self.institution),
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data)
                self.institution.refresh_from_db()
                self.assertEqual(self.institution.max_booking_duration_minutes, 120)

        for value in (0, 61, -1, 'abc', 1.5):
            with self.subTest(field='max_advance_booking_days', value=value):
                response = self.client.patch(
                    self.url,
                    {'max_advance_booking_days': value},
                    format='json',
                    **self.authenticate(self.admin, self.institution),
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn('max_advance_booking_days', response.data)
                self.institution.refresh_from_db()
                self.assertEqual(self.institution.max_advance_booking_days, 30)

    def test_managed_fields_are_rejected_before_write(self):
        for field, value in (
            ('id', str(self.institution.pk)),
            ('status', Institution.Status.SUSPENDED),
            ('created_at', '2026-01-01T00:00:00Z'),
            ('updated_at', '2026-01-01T00:00:00Z'),
        ):
            with self.subTest(field=field):
                response = self.client.patch(
                    self.url,
                    {field: value},
                    format='json',
                    **self.authenticate(self.admin, self.institution),
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertIn(field, response.data)

        self.institution.refresh_from_db()
        self.assertEqual(self.institution.status, Institution.Status.ACTIVE)

    def test_active_non_admin_roles_can_read_but_cannot_patch(self):
        for role in (
            InstitutionMembership.Role.CAMPUS_MANAGER,
            InstitutionMembership.Role.LECTURER,
            InstitutionMembership.Role.STUDENT,
        ):
            user = self.create_member(f'{role}@example.edu', role)
            with self.subTest(role=role):
                response = self.client.get(
                    self.url,
                    **self.authenticate(user, self.institution),
                )
                self.assertEqual(response.status_code, 200, response.data)
                response = self.client.patch(
                    self.url,
                    {'name': 'Not allowed'},
                    format='json',
                    **self.authenticate(user, self.institution),
                )
                self.assertEqual(response.status_code, 403, response.data)

    def test_other_institution_identifier_is_not_visible(self):
        other_institution = Institution.objects.create(
            name='Other University', status=Institution.Status.ACTIVE,
        )
        other_admin = self.create_member(
            'other-admin@example.edu',
            InstitutionMembership.Role.INSTITUTION_ADMIN,
            other_institution,
        )
        other_url = reverse('institution-settings', kwargs={'pk': other_institution.pk})

        response = self.client.get(
            other_url,
            **self.authenticate(self.admin, self.institution),
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.patch(
            other_url,
            {'name': 'Changed'},
            format='json',
            **self.authenticate(self.admin, self.institution),
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.get(other_url, **self.authenticate(other_admin, other_institution))
        self.assertEqual(response.status_code, 200)

    def test_authentication_active_context_and_institution_lifecycle(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

        platform_admin = get_user_model().objects.create_user(
            'platform@example.edu', 'test-password', is_platform_admin=True,
        )
        response = self.client.get(self.url, **self.authenticate(platform_admin))
        self.assertEqual(response.status_code, 403)

        second_institution = Institution.objects.create(
            name='Second University', status=Institution.Status.ACTIVE,
        )
        InstitutionMembership.objects.create(
            user=self.admin,
            institution=second_institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )
        response = self.client.get(self.url, **self.authenticate(self.admin))
        self.assertEqual(response.status_code, 400)
        self.assertIn('X-Institution-ID', response.data)

        for status in (Institution.Status.PENDING, Institution.Status.SUSPENDED):
            self.institution.status = status
            self.institution.save(update_fields=['status'])
            response = self.client.get(
                self.url,
                **self.authenticate(self.admin, self.institution),
            )
            self.assertEqual(response.status_code, 403)
        self.institution.status = Institution.Status.ACTIVE
        self.institution.save(update_fields=['status'])

    def test_invalid_email_and_long_name_return_400(self):
        for payload, field in (
            ({'email': 'not-an-email'}, 'email'),
            ({'name': 'x' * 256}, 'name'),
        ):
            response = self.client.patch(
                self.url,
                payload,
                format='json',
                **self.authenticate(self.admin, self.institution),
            )
            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn(field, response.data)

    def test_empty_patch_returns_same_values_without_touching_updated_at(self):
        updated_at = self.institution.updated_at
        response = self.client.patch(
            self.url,
            {},
            format='json',
            **self.authenticate(self.admin, self.institution),
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.institution.refresh_from_db()
        self.assertEqual(self.institution.updated_at, updated_at)
        self.assertEqual(response.data['name'], self.institution.name)
