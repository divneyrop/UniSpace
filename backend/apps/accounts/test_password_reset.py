import copy
import re
from datetime import datetime, timedelta
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.institutions.models import Institution, InstitutionMembership

STRONG_PASSWORD = 'A-strong-test-password-2026'
RESET_LINK_RE = re.compile(r'/#reset\?uid=(?P<uid>[^&\s]+)&token=(?P<token>\S+)')
GENERIC_DETAIL = (
    'If that email address belongs to an active account, a password reset link '
    'has been sent.'
)


def throttle_settings(**rates):
    config = copy.deepcopy(settings.REST_FRAMEWORK)
    config['DEFAULT_THROTTLE_RATES'] = {
        **config['DEFAULT_THROTTLE_RATES'],
        **rates,
    }
    return override_settings(REST_FRAMEWORK=config)


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []
        self.client = APIClient()
        self.institution = Institution.objects.create(
            name='Reset University',
            status=Institution.Status.ACTIVE,
        )
        self.user = get_user_model().objects.create_user(
            'student@example.edu',
            STRONG_PASSWORD,
            first_name='Ada',
        )
        self.membership = InstitutionMembership.objects.create(
            user=self.user,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )

    def request_reset(self, email=None):
        return self.client.post(
            reverse('password_reset_request'),
            {'email': email or self.user.email},
            format='json',
        )

    def confirm(self, uid, token, new_password=STRONG_PASSWORD + '-new'):
        return self.client.post(
            reverse('password_reset_confirm'),
            {'uid': uid, 'token': token, 'new_password': new_password},
            format='json',
        )

    def reset_token(self):
        response = self.request_reset()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(mail.outbox), 1)
        match = RESET_LINK_RE.search(mail.outbox[0].body)
        self.assertIsNotNone(match, mail.outbox[0].body)
        return match.group('uid'), match.group('token')

    def test_known_email_sends_one_link_and_returns_the_generic_message(self):
        response = self.request_reset()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['detail'], GENERIC_DETAIL)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn('/#reset?uid=', mail.outbox[0].body)

    def test_unknown_inactive_and_suspended_addresses_are_indistinguishable(self):
        known = self.request_reset()
        known_content = known.content
        mail.outbox = []

        inactive = get_user_model().objects.create_user(
            'inactive@example.edu',
            STRONG_PASSWORD,
        )
        inactive.is_active = False
        inactive.save(update_fields=['is_active'])

        suspended = get_user_model().objects.create_user(
            'suspended@example.edu',
            STRONG_PASSWORD,
        )
        InstitutionMembership.objects.create(
            user=suspended,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.SUSPENDED,
        )

        for email in (
            'missing@example.edu',
            inactive.email,
            suspended.email,
        ):
            with self.subTest(email=email):
                response = self.request_reset(email)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.content, known_content)
                self.assertEqual(response.data['detail'], GENERIC_DETAIL)

        self.assertEqual(mail.outbox, [])

    def test_valid_token_resets_the_password_once(self):
        uid, token = self.reset_token()

        response = self.confirm(uid, token, 'A-brand-new-password-2026')

        self.assertEqual(response.status_code, 204, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('A-brand-new-password-2026'))
        self.assertFalse(self.user.check_password(STRONG_PASSWORD))

        reuse = self.confirm(uid, token, 'Another-brand-new-password-2026')
        self.assertEqual(reuse.status_code, 400)
        self.assertEqual(reuse.data['code'], 'invalid_password_reset')

    def test_expired_token_uses_the_generic_invalid_error(self):
        uid, token = self.reset_token()
        expired_now = datetime.now() + timedelta(hours=2)

        with mock.patch.object(
            PasswordResetTokenGenerator,
            '_now',
            return_value=expired_now,
        ):
            response = self.confirm(uid, token)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'invalid_password_reset')
        self.assertEqual(
            response.data['detail'],
            'This password reset link is invalid or has expired.',
        )

    def test_tampered_uid_and_token_are_rejected_with_the_same_error(self):
        uid, token = self.reset_token()
        tampered_token = token[:-1] + ('a' if token[-1] != 'a' else 'b')

        for bad_uid, bad_token in (
            (uid, tampered_token),
            ('not-a-uid', token),
            ('', token),
        ):
            with self.subTest(uid=bad_uid):
                response = self.confirm(bad_uid, bad_token)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data['code'], 'invalid_password_reset')

    def test_weak_password_returns_field_errors_and_keeps_the_old_password(self):
        uid, token = self.reset_token()

        response = self.confirm(uid, token, '12345678')

        self.assertEqual(response.status_code, 400)
        self.assertIn('new_password', response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(STRONG_PASSWORD))

    def test_email_failure_keeps_the_generic_response_and_logs_no_token(self):
        with mock.patch(
            'apps.accounts.views.send_mail',
            side_effect=Exception('smtp unavailable'),
        ):
            with self.assertLogs('apps.accounts.views', level='WARNING') as logs:
                response = self.request_reset()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['detail'], GENERIC_DETAIL)
        logged = ' '.join(logs.output)
        self.assertNotIn('token', logged.lower())
        self.assertNotIn('uid', logged.lower())

    def test_generic_response_is_byte_identical_for_all_address_states(self):
        inactive = get_user_model().objects.create_user(
            'dormant@example.edu',
            STRONG_PASSWORD,
            is_active=False,
        )
        suspended = get_user_model().objects.create_user(
            'paused@example.edu',
            STRONG_PASSWORD,
        )
        InstitutionMembership.objects.create(
            user=suspended,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.SUSPENDED,
        )

        responses = [
            self.request_reset(email)
            for email in (
                self.user.email,
                'unknown@example.edu',
                inactive.email,
                suspended.email,
            )
        ]

        self.assertEqual(len({response.content for response in responses}), 1)
        self.assertEqual(len(mail.outbox), 1)


@throttle_settings(
    auth_login='3/min',
    auth_password_reset='2/hour',
    auth_password_reset_confirm='2/hour',
)
@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class AuthenticationThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox = []
        self.client = APIClient()
        self.institution = Institution.objects.create(
            name='Throttle University',
            status=Institution.Status.ACTIVE,
        )
        self.user = get_user_model().objects.create_user(
            'student@example.edu',
            STRONG_PASSWORD,
        )
        InstitutionMembership.objects.create(
            user=self.user,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )

    def login(self, password=STRONG_PASSWORD, client=None):
        return (client or self.client).post(
            reverse('token_obtain_pair'),
            {'email': self.user.email, 'password': password},
            format='json',
        )

    def request_reset(self, client=None):
        return (client or self.client).post(
            reverse('password_reset_request'),
            {'email': self.user.email},
            format='json',
        )

    def test_login_allows_valid_attempts_then_returns_429_with_retry_after(self):
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.login('wrong-password').status_code, 401)
        self.assertEqual(self.login('wrong-password').status_code, 401)

        throttled = self.login()

        self.assertEqual(throttled.status_code, 429)
        self.assertIn('Retry-After', throttled)

    def test_throttle_scopes_are_independent_of_login(self):
        for _ in range(3):
            self.login('wrong-password')
        self.assertEqual(self.login().status_code, 429)

        self.assertEqual(self.request_reset().status_code, 200)
        self.assertEqual(self.request_reset().status_code, 200)
        self.assertEqual(self.request_reset().status_code, 429)

        confirm = self.client.post(
            reverse('password_reset_confirm'),
            {'uid': 'x', 'token': 'y', 'new_password': STRONG_PASSWORD},
            format='json',
        )
        self.assertEqual(confirm.status_code, 400)
        self.assertEqual(confirm.data['code'], 'invalid_password_reset')

    def test_throttle_state_is_shared_across_clients_through_the_database_cache(self):
        self.assertEqual(
            settings.CACHES['default']['BACKEND'],
            'django.core.cache.backends.db.DatabaseCache',
        )
        self.assertIn(
            'unispace_throttle_cache',
            connection.introspection.table_names(),
        )

        first_worker = APIClient()
        second_worker = APIClient()
        self.assertEqual(self.login('wrong-password', first_worker).status_code, 401)
        self.assertEqual(self.login('wrong-password', second_worker).status_code, 401)
        self.assertEqual(self.login('wrong-password', first_worker).status_code, 401)

        self.assertEqual(self.login(client=second_worker).status_code, 429)

    def test_missing_throttle_table_reports_a_configuration_error(self):
        with connection.cursor() as cursor:
            cursor.execute('DROP TABLE IF EXISTS unispace_throttle_cache')

        response = self.login()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['code'], 'throttle_cache_unavailable')
        self.assertIn('createcachetable', response.data['detail'])


@throttle_settings(auth_login='1/min')
@override_settings(
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class ThrottleRateOverrideTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            'student@example.edu',
            STRONG_PASSWORD,
        )

    def test_settings_rates_apply_without_code_changes(self):
        self.assertEqual(
            self.client.post(
                reverse('token_obtain_pair'),
                {'email': self.user.email, 'password': 'wrong-password'},
                format='json',
            ).status_code,
            401,
        )

        self.assertEqual(
            self.client.post(
                reverse('token_obtain_pair'),
                {'email': self.user.email, 'password': STRONG_PASSWORD},
                format='json',
            ).status_code,
            429,
        )
