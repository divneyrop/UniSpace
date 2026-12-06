"""Read-only reporting queries for the analytics API.

Every metric is derived from operational booking records: no analytics store,
no cached aggregates and no separate warehouse. Approved booking intervals are
clipped to the reporting window in Python so the database and Python never apply
two different clipping rules.
"""

import calendar
from collections import defaultdict
from datetime import timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.bookings.models import Booking
from apps.institutions.models import (
    Building,
    Campus,
    InstitutionMembership,
    MembershipCampus,
)
from apps.resources.models import Resource, ResourceType

DEFAULT_WINDOW_DAYS = 30
MAX_WINDOW_DAYS = 366
REPORTING_ROLES = (
    InstitutionMembership.Role.INSTITUTION_ADMIN,
    InstitutionMembership.Role.CAMPUS_MANAGER,
)
ORDERING_CHOICES = (
    'booked_hours',
    '-booked_hours',
    'resource_name',
    '-resource_name',
)


class AnalyticsError(Exception):
    code = 'invalid_analytics_query'

    def __init__(self, detail):
        self.detail = detail
        super().__init__(str(detail))


class AnalyticsValidationError(AnalyticsError):
    code = 'invalid_analytics_query'


class AnalyticsNotFound(AnalyticsError):
    code = 'analytics_not_found'


class AnalyticsCampusTimezoneError(AnalyticsError):
    code = 'campus_timezone_not_configured'


def _parse_aware(value, field_name):
    parsed = parse_datetime(str(value))
    if parsed is None or timezone.is_naive(parsed):
        raise AnalyticsValidationError(
            {field_name: 'An offset-aware ISO 8601 timestamp is required.'}
        )
    return parsed


def parse_window(start=None, end=None, now=None):
    now = now or timezone.now()
    window_end = _parse_aware(end, 'end') if end else now
    window_start = (
        _parse_aware(start, 'start')
        if start
        else window_end - timedelta(days=DEFAULT_WINDOW_DAYS)
    )
    if window_start > window_end:
        raise AnalyticsValidationError(
            {'start': 'The window start must be before its end.'}
        )
    if window_end - window_start > timedelta(days=MAX_WINDOW_DAYS):
        raise AnalyticsValidationError(
            {'end': f'The reporting window cannot exceed {MAX_WINDOW_DAYS} days.'}
        )
    return window_start, window_end


def _parse_uuid(value, field_name):
    if value in (None, ''):
        return None
    try:
        return UUID(str(value))
    except (TypeError, ValueError) as error:
        raise AnalyticsValidationError(
            {field_name: 'Enter a valid UUID.'}
        ) from error


def resolve_filters(query_params):
    return {
        'campus_id': _parse_uuid(query_params.get('campus_id'), 'campus_id'),
        'building_id': _parse_uuid(query_params.get('building_id'), 'building_id'),
        'resource_type_id': _parse_uuid(
            query_params.get('resource_type_id'), 'resource_type_id'
        ),
    }


def parse_ordering(value):
    ordering = value or '-booked_hours'
    if ordering not in ORDERING_CHOICES:
        raise AnalyticsValidationError(
            {'ordering': f'Order by one of: {", ".join(ORDERING_CHOICES)}.'}
        )
    return ordering


def parse_limit(value, default=None):
    if value in (None, ''):
        return default
    try:
        limit = int(value)
    except (TypeError, ValueError) as error:
        raise AnalyticsValidationError(
            {'limit': 'Enter a positive integer.'}
        ) from error
    if limit < 1:
        raise AnalyticsValidationError({'limit': 'Enter a positive integer.'})
    return limit


def permitted_campuses(membership):
    campuses = Campus.objects.filter(institution_id=membership.institution_id)
    if membership.role == InstitutionMembership.Role.CAMPUS_MANAGER:
        campuses = campuses.filter(
            membership_assignments__membership=membership,
        )
    return campuses


def scoped_resources(membership, campus_id=None, building_id=None, resource_type_id=None):
    campuses = permitted_campuses(membership)
    resources = Resource.objects.select_related(
        'building__campus',
        'resource_type',
    ).filter(building__campus_id__in=campuses.values('pk'))

    if campus_id is not None:
        if not campuses.filter(pk=campus_id).exists():
            raise AnalyticsNotFound('Campus not found.')
        resources = resources.filter(building__campus_id=campus_id)

    if building_id is not None:
        building = Building.objects.filter(
            pk=building_id,
            campus__institution_id=membership.institution_id,
        ).first()
        if building is None or not campuses.filter(pk=building.campus_id).exists():
            raise AnalyticsNotFound('Building not found.')
        resources = resources.filter(building_id=building_id)

    if resource_type_id is not None:
        resource_type = (
            ResourceType.objects.filter(pk=resource_type_id)
            .filter(
                Q(institution__isnull=True)
                | Q(institution_id=membership.institution_id)
            )
            .first()
        )
        if resource_type is None:
            raise AnalyticsNotFound('Resource type not found.')
        resources = resources.filter(resource_type_id=resource_type_id)

    return resources.filter(status=Resource.Status.ACTIVE)


def _clipped_hours(interval_start, interval_end, window_start, window_end):
    start = max(interval_start, window_start)
    end = min(interval_end, window_end)
    if end <= start:
        return 0.0
    return (end - start).total_seconds() / 3600


def _bookings(resources, window_start, window_end, status):
    return Booking.objects.filter(
        resource_id__in=resources.values('pk'),
        status=status,
        start_at__lt=window_end,
        end_at__gt=window_start,
    )


def _window_payload(window_start, window_end):
    return {'start': window_start.isoformat(), 'end': window_end.isoformat()}


def overview_report(membership, window_start, window_end, filters=None):
    resources = scoped_resources(membership, **(filters or {}))
    approved = list(
        _bookings(
            resources,
            window_start,
            window_end,
            Booking.Status.APPROVED,
        ).values('start_at', 'end_at')
    )
    booked_hours = sum(
        _clipped_hours(row['start_at'], row['end_at'], window_start, window_end)
        for row in approved
    )
    pending_count = _bookings(
        resources,
        window_start,
        window_end,
        Booking.Status.PENDING,
    ).count()

    return {
        'window': _window_payload(window_start, window_end),
        'active_resources': resources.count(),
        'approved_bookings': len(approved),
        'booked_hours': round(booked_hours, 2),
        'pending_demand': pending_count,
        # D-14 stays deferred: no opening-hour calendars exist to define the
        # available-hours denominator.
        'utilisation': 'deferred',
    }


def resource_report(
    membership,
    window_start,
    window_end,
    filters=None,
    ordering='-booked_hours',
    limit=None,
):
    resources = list(
        scoped_resources(membership, **(filters or {})).values(
            'pk',
            'name',
            'building__campus_id',
            'building__campus__name',
            'resource_type__name',
        )
    )
    aggregates = {
        row['pk']: {'approved_bookings': 0, 'booked_hours': 0.0}
        for row in resources
    }
    for booking in _bookings(
        scoped_resources(membership, **(filters or {})),
        window_start,
        window_end,
        Booking.Status.APPROVED,
    ).values('resource_id', 'start_at', 'end_at'):
        aggregate = aggregates.get(booking['resource_id'])
        if aggregate is None:
            continue
        aggregate['approved_bookings'] += 1
        aggregate['booked_hours'] += _clipped_hours(
            booking['start_at'],
            booking['end_at'],
            window_start,
            window_end,
        )

    rows = [
        {
            'resource_id': str(row['pk']),
            'resource_name': row['name'],
            'campus_id': str(row['building__campus_id']),
            'campus_name': row['building__campus__name'],
            'resource_type_name': row['resource_type__name'],
            'approved_bookings': aggregates[row['pk']]['approved_bookings'],
            'booked_hours': round(aggregates[row['pk']]['booked_hours'], 2),
        }
        for row in resources
    ]

    order_hours = -1 if ordering.startswith('-') else 1
    order_name = -1 if ordering == '-resource_name' else 1
    rows.sort(
        key=lambda row: (
            order_hours * row['booked_hours'],
            order_name * row['resource_name'].lower(),
            row['resource_id'],
        )
    )
    if limit is not None:
        rows = rows[:limit]

    return {
        'window': _window_payload(window_start, window_end),
        'ordering': ordering,
        'count': len(rows),
        'results': rows,
    }


def _campus_timezone(campus):
    if not campus.timezone:
        raise AnalyticsCampusTimezoneError(
            {'timezone': 'This campus has no configured timezone.'}
        )
    try:
        return ZoneInfo(campus.timezone)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise AnalyticsCampusTimezoneError(
            {'timezone': 'This campus has no configured timezone.'}
        ) from error


def peak_period_report(membership, window_start, window_end, filters=None):
    bookings = _bookings(
        scoped_resources(membership, **(filters or {})),
        window_start,
        window_end,
        Booking.Status.APPROVED,
    ).select_related('resource__building__campus')

    buckets = defaultdict(float)
    for booking in bookings:
        campus_timezone = _campus_timezone(booking.resource.building.campus)
        cursor = max(booking.start_at, window_start).astimezone(campus_timezone)
        local_end = min(booking.end_at, window_end).astimezone(campus_timezone)
        while cursor < local_end:
            next_hour = cursor.replace(
                minute=0,
                second=0,
                microsecond=0,
            ) + timedelta(hours=1)
            segment_end = min(next_hour, local_end)
            buckets[(cursor.weekday(), cursor.hour)] += (
                segment_end - cursor
            ).total_seconds() / 3600
            cursor = segment_end

    rows = [
        {
            'weekday': weekday,
            'weekday_name': calendar.day_name[weekday],
            'hour': hour,
            'booked_hours': round(hours, 2),
        }
        for (weekday, hour), hours in sorted(buckets.items())
        if round(hours, 2) > 0
    ]

    peak = None
    for row in rows:
        if peak is None or row['booked_hours'] > peak['booked_hours']:
            peak = row

    return {
        'window': _window_payload(window_start, window_end),
        'timezone': 'campus_local',
        'peak': peak,
        'results': rows,
    }


def campus_report(membership, window_start, window_end, filters=None):
    filters = filters or {}
    campuses = permitted_campuses(membership)
    if filters.get('campus_id') is not None:
        campus_id = filters['campus_id']
        if not campuses.filter(pk=campus_id).exists():
            raise AnalyticsNotFound('Campus not found.')
        campuses = campuses.filter(pk=campus_id)

    aggregates = defaultdict(lambda: {'approved_bookings': 0, 'booked_hours': 0.0})
    for booking in _bookings(
        scoped_resources(membership, **filters),
        window_start,
        window_end,
        Booking.Status.APPROVED,
    ).values(
        'start_at',
        'end_at',
        'resource__building__campus_id',
    ):
        aggregate = aggregates[booking['resource__building__campus_id']]
        aggregate['approved_bookings'] += 1
        aggregate['booked_hours'] += _clipped_hours(
            booking['start_at'],
            booking['end_at'],
            window_start,
            window_end,
        )

    rows = [
        {
            'campus_id': str(campus.pk),
            'campus_name': campus.name,
            'approved_bookings': aggregates[campus.pk]['approved_bookings'],
            'booked_hours': round(aggregates[campus.pk]['booked_hours'], 2),
        }
        for campus in campuses.order_by('name', 'pk')
    ]

    return {
        'window': _window_payload(window_start, window_end),
        'count': len(rows),
        'results': rows,
    }
