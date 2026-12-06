import logging

from django.core.cache import cache
from django.db import DatabaseError
from rest_framework.exceptions import APIException
from rest_framework.settings import api_settings
from rest_framework.throttling import ScopedRateThrottle

logger = logging.getLogger(__name__)

PROBE_KEY = 'unispace:throttle:probe'
PROBE_VALUE = 'ok'
PROBE_TIMEOUT = 5


class ThrottleCacheUnavailable(APIException):
    status_code = 503

    def __init__(self):
        super().__init__(
            detail={
                'code': 'throttle_cache_unavailable',
                'detail': (
                    'Authentication throttling is not configured. Run '
                    '"python manage.py createcachetable" before serving traffic.'
                ),
            },
            code='throttle_cache_unavailable',
        )


class ConfigurableScopedRateThrottle(ScopedRateThrottle):
    """Scoped throttle that reads its rates from settings on every request.

    ScopedRateThrottle binds `THROTTLE_RATES` at import time; reading the
    settings live keeps environment-configured rates authoritative for the
    running process and makes settings overrides effective without code
    changes.
    """

    @property
    def THROTTLE_RATES(self):
        return api_settings.DEFAULT_THROTTLE_RATES


def ensure_throttle_cache_ready():
    """Fail with a clear configuration error when the cache table is missing."""
    try:
        cache.set(PROBE_KEY, PROBE_VALUE, PROBE_TIMEOUT)
        cache.get(PROBE_KEY)
    except DatabaseError as error:
        logger.error(
            'Authentication throttle cache unavailable: %s',
            error.__class__.__name__,
        )
        raise ThrottleCacheUnavailable() from error


class ThrottleCacheGuardMixin:
    def initial(self, request, *args, **kwargs):
        ensure_throttle_cache_ready()
        super().initial(request, *args, **kwargs)
