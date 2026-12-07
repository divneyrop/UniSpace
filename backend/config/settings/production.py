import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from .base import *

DEBUG = False


def _required_csv(name: str) -> list[str]:
    raw_value = os.environ.get(name, '').strip()
    if not raw_value:
        raise ImproperlyConfigured(f'{name} must be a non-empty comma-separated value.')

    values = [value.strip() for value in raw_value.split(',')]
    if any(not value for value in values):
        raise ImproperlyConfigured(f'{name} must not contain empty entries.')
    if len(set(values)) != len(values):
        raise ImproperlyConfigured(f'{name} must not contain duplicate entries.')
    return values


def _validate_https_origins(name: str, origins: list[str]) -> None:
    for origin in origins:
        try:
            parsed_origin = urlsplit(origin)
            parsed_origin.port
        except ValueError as error:
            raise ImproperlyConfigured(f'{name} contains an invalid origin.') from error

        if (
            parsed_origin.scheme != 'https'
            or not parsed_origin.hostname
            or any(character.isspace() for character in origin)
            or parsed_origin.username is not None
            or parsed_origin.password is not None
            or parsed_origin.path
            or parsed_origin.query
            or parsed_origin.fragment
            or '*' in parsed_origin.netloc
        ):
            raise ImproperlyConfigured(
                f'{name} must contain HTTPS origins only, without paths or wildcards.'
            )


debug_value = os.environ.get('DJANGO_DEBUG', '').strip().lower()
if debug_value not in {'false', '0', 'no', 'off'}:
    raise ImproperlyConfigured('DJANGO_DEBUG must be explicitly disabled in production.')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '').strip()
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured('DJANGO_SECRET_KEY must contain at least 50 characters in production.')

ALLOWED_HOSTS = _required_csv('DJANGO_ALLOWED_HOSTS')
if any(
    '*' in host
    or '://' in host
    or any(character.isspace() for character in host)
    or any(character in host for character in '/?#@')
    for host in ALLOWED_HOSTS
):
    raise ImproperlyConfigured(
        'DJANGO_ALLOWED_HOSTS must contain hostnames only, without schemes, paths, or wildcards.'
    )

database_url = os.environ.get('DATABASE_URL', '').strip()
if not database_url:
    raise ImproperlyConfigured('DATABASE_URL is required in production.')

CORS_ALLOWED_ORIGINS = _required_csv('CORS_ALLOWED_ORIGINS')
_validate_https_origins('CORS_ALLOWED_ORIGINS', CORS_ALLOWED_ORIGINS)

CSRF_TRUSTED_ORIGINS = _required_csv('CSRF_TRUSTED_ORIGINS')
_validate_https_origins('CSRF_TRUSTED_ORIGINS', CSRF_TRUSTED_ORIGINS)

FRONTEND_BASE_URL = os.environ.get('FRONTEND_BASE_URL', '').strip().rstrip('/')
if not FRONTEND_BASE_URL:
    raise ImproperlyConfigured('FRONTEND_BASE_URL is required in production.')
_validate_https_origins('FRONTEND_BASE_URL', [FRONTEND_BASE_URL])

if not EMAIL_BACKEND:
    raise ImproperlyConfigured('EMAIL_BACKEND must be set in production.')
if EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend':
    raise ImproperlyConfigured('EMAIL_BACKEND must not use the console backend in production.')
if EMAIL_BACKEND == 'django.core.mail.backends.smtp.EmailBackend':
    if not EMAIL_HOST:
        raise ImproperlyConfigured('EMAIL_HOST is required for the SMTP email backend.')
    if not 1 <= EMAIL_PORT <= 65535:
        raise ImproperlyConfigured('EMAIL_PORT must be between 1 and 65535.')
if not DEFAULT_FROM_EMAIL.strip():
    raise ImproperlyConfigured('DEFAULT_FROM_EMAIL is required in production.')

default_database = DATABASES['default']
if default_database['ENGINE'] != 'django.db.backends.postgresql':
    raise ImproperlyConfigured('Production requires DATABASE_URL to configure PostgreSQL.')

database_options = default_database.setdefault('OPTIONS', {})
sslmode = str(database_options.get('sslmode') or 'require').lower()
if sslmode not in {'require', 'verify-ca', 'verify-full'}:
    raise ImproperlyConfigured(
        'Production PostgreSQL DATABASE_URL must use sslmode=require, verify-ca, or verify-full.'
    )
database_options['sslmode'] = sslmode

SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = True
try:
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '31536000').strip())
except ValueError as error:
    raise ImproperlyConfigured('SECURE_HSTS_SECONDS must be an integer.') from error
if SECURE_HSTS_SECONDS < 0:
    raise ImproperlyConfigured('SECURE_HSTS_SECONDS must not be negative.')
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

STATIC_ROOT = BASE_DIR / 'staticfiles'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'console': {
            'format': '{levelname} {asctime} {name}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'stream': 'ext://sys.stderr',
            'formatter': 'console',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}