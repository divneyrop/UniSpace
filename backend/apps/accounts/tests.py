from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.institutions.models import (
    Campus,
    Institution,
    InstitutionMembership,
    MembershipCampus,
)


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


class UserAdminTests(TestCase):
    def test_custom_user_add_page_is_available(self):
        admin_user = get_user_model().objects.create_superuser(
            'admin@example.edu',
            'A-strong-test-password-2026',
        )
        self.client.force_login(admin_user)

        response = self.client.get(reverse('admin:accounts_user_add'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('email', response.context['adminform'].form.fields)


class AuthenticationApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            'student@example.edu',
            'A-strong-test-password-2026',
            first_name='Ada',
            last_name='Student',
        )

    def test_login_returns_access_and_refresh_tokens(self):
        response = self.client.post(
            reverse('token_obtain_pair'),
            {'email': self.user.email, 'password': 'A-strong-test-password-2026'},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_failed_login_does_not_disclose_whether_email_exists(self):
        unknown_email = self.client.post(
            reverse('token_obtain_pair'),
            {'email': 'unknown@example.edu', 'password': 'wrong-password'},
            format='json',
        )
        wrong_password = self.client.post(
            reverse('token_obtain_pair'),
            {'email': self.user.email, 'password': 'wrong-password'},
            format='json',
        )

        self.assertEqual(unknown_email.status_code, 401)
        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(unknown_email.data, wrong_password.data)

    def test_inactive_user_cannot_log_in(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])

        response = self.client.post(
            reverse('token_obtain_pair'),
            {'email': self.user.email, 'password': 'A-strong-test-password-2026'},
            format='json',
        )

        self.assertEqual(response.status_code, 401)

    def test_me_requires_authentication_and_returns_membership_context(self):
        institution = Institution.objects.create(
            name='Example University',
            status=Institution.Status.ACTIVE,
        )
        membership = InstitutionMembership.objects.create(
            user=self.user,
            institution=institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.client.force_authenticate(self.user)

        response = self.client.get(reverse('user_me'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['email'], self.user.email)
        self.assertEqual(response.data['active_institution']['id'], str(institution.id))
        self.assertEqual(response.data['memberships'][0]['id'], str(membership.id))
        self.assertEqual(response.data['memberships'][0]['role'], 'student')
        self.assertEqual(response.data['memberships'][0]['status'], 'active')
        self.assertEqual(response.data['memberships'][0]['campus_assignments'], [])

    def test_me_includes_assigned_campuses(self):
        institution = Institution.objects.create(
            name='Example University',
            status=Institution.Status.ACTIVE,
        )
        membership = InstitutionMembership.objects.create(
            user=self.user,
            institution=institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        campus = Campus.objects.create(institution=institution, name='North Campus')
        MembershipCampus.objects.create(membership=membership, campus=campus)
        self.client.force_authenticate(self.user)

        response = self.client.get(reverse('user_me'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data['memberships'][0]['campus_assignments'],
            [
                {
                    'id': str(campus.id),
                    'name': campus.name,
                    'status': campus.status,
                }
            ],
        )

    def test_me_requires_selection_when_user_has_multiple_institutions(self):
        institutions = [
            Institution.objects.create(
                name='First University',
                status=Institution.Status.ACTIVE,
            ),
            Institution.objects.create(
                name='Second University',
                status=Institution.Status.ACTIVE,
            ),
        ]
        for institution in institutions:
            InstitutionMembership.objects.create(
                user=self.user,
                institution=institution,
                role=InstitutionMembership.Role.STUDENT,
                status=InstitutionMembership.Status.ACTIVE,
            )
        self.client.force_authenticate(self.user)

        response = self.client.get(
            reverse('user_me'),
            HTTP_X_INSTITUTION_ID=str(institutions[1].id),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data['active_institution']['id'],
            str(institutions[1].id),
        )
        self.assertEqual(len(response.data['memberships']), 2)

    def test_me_rejects_an_institution_without_membership(self):
        institution = Institution.objects.create(
            name='Other University',
            status=Institution.Status.ACTIVE,
        )
        self.client.force_authenticate(self.user)

        response = self.client.get(
            reverse('user_me'),
            HTTP_X_INSTITUTION_ID=str(institution.id),
        )

        self.assertEqual(response.status_code, 404)

    def test_me_returns_404_for_nonmember_and_403_for_member_of_inactive_institution(self):
        self.client.force_authenticate(self.user)

        for status in (Institution.Status.PENDING, Institution.Status.SUSPENDED):
            with self.subTest(status=status):
                institution = Institution.objects.create(
                    name=f'{status.title()} University',
                    status=status,
                )
                nonmember_response = self.client.get(
                    reverse('user_me'),
                    HTTP_X_INSTITUTION_ID=str(institution.id),
                )
                self.assertEqual(nonmember_response.status_code, 404)

                InstitutionMembership.objects.create(
                    user=self.user,
                    institution=institution,
                    role=InstitutionMembership.Role.STUDENT,
                    status=InstitutionMembership.Status.ACTIVE,
                )
                member_response = self.client.get(
                    reverse('user_me'),
                    HTTP_X_INSTITUTION_ID=str(institution.id),
                )
                self.assertEqual(member_response.status_code, 403)

    def test_me_rejects_malformed_institution_context(self):
        self.client.force_authenticate(self.user)

        response = self.client.get(
            reverse('user_me'),
            HTTP_X_INSTITUTION_ID='not-a-uuid',
        )

        self.assertEqual(response.status_code, 404)

    def test_logout_blacklists_the_users_refresh_token(self):
        tokens = self.client.post(
            reverse('token_obtain_pair'),
            {'email': self.user.email, 'password': 'A-strong-test-password-2026'},
            format='json',
        ).data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        logout = self.client.post(
            reverse('token_logout'),
            {'refresh': tokens['refresh']},
            format='json',
        )
        refresh = self.client.post(
            reverse('token_refresh'),
            {'refresh': tokens['refresh']},
            format='json',
        )

        self.assertEqual(logout.status_code, 204)
        self.assertEqual(refresh.status_code, 401)

    def test_refresh_rotates_and_blacklists_the_previous_token(self):
        tokens = self.client.post(
            reverse('token_obtain_pair'),
            {'email': self.user.email, 'password': 'A-strong-test-password-2026'},
            format='json',
        ).data

        rotated = self.client.post(
            reverse('token_refresh'),
            {'refresh': tokens['refresh']},
            format='json',
        )
        previous = self.client.post(
            reverse('token_refresh'),
            {'refresh': tokens['refresh']},
            format='json',
        )

        self.assertEqual(rotated.status_code, 200)
        self.assertIn('refresh', rotated.data)
        self.assertEqual(previous.status_code, 401)

    def test_logout_cannot_blacklist_another_users_refresh_token(self):
        other_user = get_user_model().objects.create_user(
            'other@example.edu',
            'A-strong-test-password-2026',
        )
        other_tokens = self.client.post(
            reverse('token_obtain_pair'),
            {'email': other_user.email, 'password': 'A-strong-test-password-2026'},
            format='json',
        ).data
        own_tokens = self.client.post(
            reverse('token_obtain_pair'),
            {'email': self.user.email, 'password': 'A-strong-test-password-2026'},
            format='json',
        ).data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {own_tokens['access']}")

        response = self.client.post(
            reverse('token_logout'),
            {'refresh': other_tokens['refresh']},
            format='json',
        )

        self.assertEqual(response.status_code, 403)

    def test_me_does_not_allow_self_role_updates(self):
        institution = Institution.objects.create(
            name='Example University',
            status=Institution.Status.ACTIVE,
        )
        membership = InstitutionMembership.objects.create(
            user=self.user,
            institution=institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            reverse('user_me'),
            {'role': InstitutionMembership.Role.INSTITUTION_ADMIN},
            format='json',
        )
        membership.refresh_from_db()

        self.assertEqual(response.status_code, 405)
        self.assertEqual(membership.role, InstitutionMembership.Role.STUDENT)
