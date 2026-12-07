import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase


BACKEND_DIR = Path(__file__).resolve().parents[1]
SECRET_PLACEHOLDER = 'phase-one-test-secret-' + ('x' * 50)


def production_environment():
    environment = os.environ.copy()
    environment.update(
        {
            'DJANGO_SECRET_KEY': SECRET_PLACEHOLDER,
            'DJANGO_DEBUG': 'False',
            'DJANGO_ALLOWED_HOSTS': 'api.example.test',
            'DATABASE_URL': 'postgresql://test:test@db.example.test:5432/unispace',
            'CORS_ALLOWED_ORIGINS': 'https://app.example.test',
            'CSRF_TRUSTED_ORIGINS': 'https://app.example.test',
            'FRONTEND_BASE_URL': 'https://app.example.test',
            'EMAIL_BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
            'EMAIL_HOST': 'smtp.example.test',
            'EMAIL_PORT': '587',
            'EMAIL_HOST_USER': 'mailer',
            'EMAIL_HOST_PASSWORD': 'placeholder-password',
            'DEFAULT_FROM_EMAIL': 'UniSpace <no-reply@example.test>',
            'SECURE_HSTS_SECONDS': '1234',
        }
    )
    return environment


def import_production_settings(environment):
    return subprocess.run(
        [
            sys.executable,
            '-c',
            'import config.settings.production',
        ],
        cwd=BACKEND_DIR,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


class ProductionSettingsTests(SimpleTestCase):
    def test_required_environment_errors_name_the_variable_without_echoing_secrets(self):
        required_variables = (
            'DJANGO_DEBUG',
            'DJANGO_ALLOWED_HOSTS',
            'DATABASE_URL',
            'CORS_ALLOWED_ORIGINS',
            'CSRF_TRUSTED_ORIGINS',
            'FRONTEND_BASE_URL',
        )
        for variable in required_variables:
            with self.subTest(variable=variable):
                environment = production_environment()
                environment[variable] = ''
                result = import_production_settings(environment)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn(variable, result.stderr)
                self.assertNotIn(SECRET_PLACEHOLDER, result.stderr)

    def test_rejects_debug_http_frontend_and_console_mail_backend(self):
        cases = (
            ('DJANGO_DEBUG', 'True', 'DJANGO_DEBUG'),
            ('FRONTEND_BASE_URL', 'http://app.example.test', 'FRONTEND_BASE_URL'),
            (
                'EMAIL_BACKEND',
                'django.core.mail.backends.console.EmailBackend',
                'EMAIL_BACKEND',
            ),
        )
        for variable, value, expected_error in cases:
            with self.subTest(variable=variable):
                environment = production_environment()
                environment[variable] = value
                result = import_production_settings(environment)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected_error, result.stderr)
                self.assertNotIn(SECRET_PLACEHOLDER, result.stderr)

    def test_smtp_backend_requires_host_and_valid_port(self):
        for variable, value in (('EMAIL_HOST', ''), ('EMAIL_PORT', '70000')):
            with self.subTest(variable=variable):
                environment = production_environment()
                environment[variable] = value
                result = import_production_settings(environment)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn(variable, result.stderr)

    def test_complete_environment_applies_production_security_and_tls(self):
        environment = production_environment()
        result = subprocess.run(
            [
                sys.executable,
                '-c',
                (
                    'from config.settings import production as s; '
                    'assert s.DEBUG is False; '
                    'assert s.SECURE_SSL_REDIRECT is True; '
                    'assert s.SESSION_COOKIE_SECURE is True; '
                    'assert s.SESSION_COOKIE_HTTPONLY is True; '
                    'assert s.CSRF_COOKIE_SECURE is True; '
                    'assert s.SECURE_HSTS_SECONDS == 1234; '
                    'assert s.SECURE_HSTS_INCLUDE_SUBDOMAINS is False; '
                    'assert s.SECURE_HSTS_PRELOAD is False; '
                    'assert s.SECURE_PROXY_SSL_HEADER == '
                    "('HTTP_X_FORWARDED_PROTO', 'https'); "
                    'assert s.DATABASES["default"]["OPTIONS"]["sslmode"] == "require"; '
                    'assert s.CORS_ALLOWED_ORIGINS == ["https://app.example.test"]; '
                    'assert s.CSRF_TRUSTED_ORIGINS == ["https://app.example.test"]'
                ),
            ],
            cwd=BACKEND_DIR,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_development_settings_parse_origins_without_forcing_https(self):
        environment = os.environ.copy()
        environment.update(
            {
                'DJANGO_SECRET_KEY': SECRET_PLACEHOLDER,
                'CSRF_TRUSTED_ORIGINS': ' http://localhost:5173, http://127.0.0.1:5173 ',
                'CORS_ALLOWED_ORIGINS': ' http://localhost:5173, http://127.0.0.1:5173 ',
            }
        )
        result = subprocess.run(
            [
                sys.executable,
                '-c',
                (
                    'from config.settings import development as s; '
                    'assert s.SECURE_SSL_REDIRECT is False; '
                    'assert s.CSRF_TRUSTED_ORIGINS == '
                    '["http://localhost:5173", "http://127.0.0.1:5173"]; '
                    'assert s.CORS_ALLOWED_ORIGINS == '
                    '["http://localhost:5173", "http://127.0.0.1:5173"]'
                ),
            ],
            cwd=BACKEND_DIR,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
