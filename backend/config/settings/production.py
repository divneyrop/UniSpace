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

CSRF_TRUSTED_ORIGINS = _required_csv('CSRF_TRUSTED_ORIGINS')
for origin in CSRF_TRUSTED_ORIGINS:
    parsed_origin = urlsplit(origin)
    try:
        parsed_origin.port
    except ValueError as exc:
        raise ImproperlyConfigured(f'Invalid port in CSRF trusted origin: {origin!r}.') from exc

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
            'CSRF_TRUSTED_ORIGINS must contain HTTPS origins only, without paths or wildcards.'
        )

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
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31_536_000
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