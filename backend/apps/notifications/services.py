import logging
from datetime import timezone as datetime_timezone
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone

from apps.bookings.models import BookingEvent
from apps.institutions.models import Institution, InstitutionMembership

from .models import Notification

logger = logging.getLogger(__name__)

REVIEWER_NOTIFICATION_TYPES = {
    BookingEvent.Type.BOOKING_CREATED: Notification.Type.BOOKING_SUBMITTED,
    BookingEvent.Type.AMENDMENT_REQUESTED: Notification.Type.AMENDMENT_REQUESTED,
}

REQUESTER_NOTIFICATION_TYPES = {
    BookingEvent.Type.BOOKING_APPROVED: Notification.Type.BOOKING_APPROVED,
    BookingEvent.Type.BOOKING_REJECTED: Notification.Type.BOOKING_REJECTED,
    BookingEvent.Type.BOOKING_CANCELLED: Notification.Type.BOOKING_CANCELLED,
    BookingEvent.Type.AMENDMENT_APPROVED: Notification.Type.AMENDMENT_APPROVED,
    BookingEvent.Type.AMENDMENT_REJECTED: Notification.Type.AMENDMENT_REJECTED,
}

NOTIFICATION_TYPES = {
    **REVIEWER_NOTIFICATION_TYPES,
    **REQUESTER_NOTIFICATION_TYPES,
}


def _campus_interval(booking):
    campus = booking.resource.building.campus
    try:
        campus_timezone = ZoneInfo(campus.timezone) if campus.timezone else None
    except (KeyError, ValueError):
        campus_timezone = None
    if campus_timezone is None:
        campus_timezone = datetime_timezone.utc
    start_at = timezone.localtime(booking.start_at, campus_timezone)
    end_at = timezone.localtime(booking.end_at, campus_timezone)
    label = campus.timezone or 'UTC'
    return f'{start_at:%Y-%m-%d %H:%M}-{end_at:%H:%M} {label}'


def _message(event, booking, interval):
    resource = booking.resource.name
    campus = booking.resource.building.campus.name
    if event.event_type == BookingEvent.Type.BOOKING_CREATED:
        return f'New booking request: {resource}, {campus}, {interval}.'
    if event.event_type == BookingEvent.Type.BOOKING_APPROVED:
        return f'Booking approved: {resource}, {campus}, {interval}.'
    if event.event_type == BookingEvent.Type.BOOKING_REJECTED:
        return (
            f'Booking rejected: {resource}, {campus}, {interval}. '
            f'Reason: {event.reason}'
        )
    if event.event_type == BookingEvent.Type.BOOKING_CANCELLED:
        return f'Booking cancelled: {resource}, {campus}, {interval}.'
    if event.event_type == BookingEvent.Type.AMENDMENT_REQUESTED:
        return f'Amendment requested: {resource}, {campus}, {interval}.'
    if event.event_type == BookingEvent.Type.AMENDMENT_APPROVED:
        return f'Amendment approved: {resource}, {campus}, {interval}.'
    return (
        f'Amendment rejected: {resource}, {campus}, {interval}. '
        f'Reason: {event.reason}'
    )


def reviewer_recipients(booking, actor_id=None):
    campus = booking.resource.building.campus
    memberships = (
        InstitutionMembership.objects.filter(
            institution_id=campus.institution_id,
            status=InstitutionMembership.Status.ACTIVE,
            institution__status=Institution.Status.ACTIVE,
            user__is_active=True,
        )
        .exclude(user_id=actor_id)
        .filter(
            Q(role=InstitutionMembership.Role.INSTITUTION_ADMIN)
            | Q(
                role=InstitutionMembership.Role.CAMPUS_MANAGER,
                campus_assignments__campus_id=campus.pk,
            )
        )
        .select_related('user')
    )
    return {membership.user for membership in memberships}


def requester_recipient(booking):
    membership = booking.requester_membership
    if membership.status != InstitutionMembership.Status.ACTIVE:
        return None
    if not membership.user.is_active:
        return None
    return membership.user


def notify_booking_event(event_id):
    event = (
        BookingEvent.objects.select_related(
            'booking__resource__building__campus',
            'booking__requester_membership__user',
        )
        .filter(pk=event_id)
        .first()
    )
    if event is None:
        return []

    notification_type = NOTIFICATION_TYPES.get(event.event_type)
    if notification_type is None:
        return []

    booking = event.booking
    if event.event_type in REVIEWER_NOTIFICATION_TYPES:
        recipients = reviewer_recipients(booking, actor_id=event.actor_id)
    else:
        recipient = requester_recipient(booking)
        recipients = {recipient} if recipient is not None else set()

    message = _message(event, booking, _campus_interval(booking))
    created = []
    for user in recipients:
        notification, was_created = Notification.objects.get_or_create(
            user=user,
            source_event=event,
            defaults={
                'institution_id': booking.resource.building.campus.institution_id,
                'type': notification_type,
                'message': message,
                'target_type': 'booking',
                'target_id': booking.pk,
            },
        )
        if was_created:
            created.append(notification)
            from .email import queue_delivery

            queue_delivery(notification.pk)
    return created
