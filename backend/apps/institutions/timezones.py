from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.utils import timezone


def validate_iana_timezone(value):
    try:
        ZoneInfo(value)
    except (TypeError, ValueError, ZoneInfoNotFoundError) as error:
        raise ValidationError(
            'Enter a valid IANA timezone identifier.',
            code='invalid_timezone',
        ) from error


def get_campus_timezone(campus):
    if not campus.timezone:
        raise ValidationError(
            {'timezone': 'This campus has no configured timezone.'},
            code='timezone_not_configured',
        )
    validate_iana_timezone(campus.timezone)
    return ZoneInfo(campus.timezone)


def to_campus_local(value: datetime, campus):
    if not isinstance(value, datetime) or not timezone.is_aware(value):
        raise ValidationError(
            {'datetime': 'A timezone-aware datetime is required.'},
            code='naive_datetime',
        )
    return value.astimezone(get_campus_timezone(campus))
