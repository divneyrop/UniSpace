from datetime import datetime
from datetime import timezone as datetime_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.dateparse import parse_datetime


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


def parse_campus_datetime(value, campus, field_name):
    if not isinstance(value, str):
        raise ValidationError(
            {field_name: 'An offset-aware ISO 8601 timestamp is required.'}
        )
    parsed = parse_datetime(value)
    if parsed is None or timezone.is_naive(parsed):
        raise ValidationError(
            {field_name: 'An offset-aware ISO 8601 timestamp is required.'}
        )
    campus_timezone = get_campus_timezone(campus)
    campus_local = parsed.astimezone(campus_timezone)
    if (
        parsed.utcoffset() != campus_local.utcoffset()
        or parsed.replace(tzinfo=None) != campus_local.replace(tzinfo=None)
    ):
        raise ValidationError(
            {
                field_name: (
                    'The supplied UTC offset does not match the campus '
                    'timezone at that instant.'
                )
            }
        )
    return parsed.astimezone(datetime_timezone.utc)
