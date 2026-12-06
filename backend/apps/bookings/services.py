import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.institutions.models import (
    Institution,
    InstitutionMembership,
)
from apps.institutions.permissions import can_access_campus
from apps.institutions.timezones import (
    get_campus_timezone,
    parse_campus_datetime,
)
from apps.resources.models import Resource

from .availability import (
    assert_resource_available,
    lock_resources_for_availability,
)
from .exceptions import (
    BookingConflict,
    BookingNotFound,
    BookingPermissionDenied,
    BookingStateError,
    BookingValidationError,
)
from .models import Booking, BookingAmendment, BookingEvent

logger = logging.getLogger(__name__)


def _get_resource(resource_id):
    try:
        return Resource.objects.select_related(
            'building__campus__institution'
        ).get(pk=resource_id)
    except Resource.DoesNotExist as error:
        raise BookingNotFound('Resource not found.') from error


def _get_booking(booking_id, *, for_update=False):
    queryset = Booking.objects.select_related(
        'requester_membership__user',
        'requester_membership__institution',
        'resource__building__campus__institution',
    )
    if for_update:
        queryset = queryset.select_for_update(of=('self',))
    try:
        return queryset.get(pk=booking_id)
    except Booking.DoesNotExist as error:
        raise BookingNotFound('Booking not found.') from error


def _get_membership(actor, membership_id, institution_id=None):
    try:
        membership = InstitutionMembership.objects.select_related(
            'institution'
        ).get(pk=membership_id, user=actor)
    except InstitutionMembership.DoesNotExist as error:
        raise BookingPermissionDenied(
            'An active membership belonging to the acting user is required.'
        ) from error
    if (
        membership.status != InstitutionMembership.Status.ACTIVE
        or membership.institution.status != Institution.Status.ACTIVE
    ):
        raise BookingPermissionDenied(
            'An active membership in an active institution is required.'
        )
    if (
        institution_id is not None
        and membership.institution_id != institution_id
    ):
        raise BookingPermissionDenied(
            'The membership does not belong to the booking institution.'
        )
    return membership


def _ensure_resource_access(membership, resource):
    institution_id = resource.building.campus.institution_id
    if membership.institution_id != institution_id:
        raise BookingPermissionDenied(
            'The membership and resource must belong to the same institution.'
        )
    if not can_access_campus(membership, resource.building.campus):
        raise BookingPermissionDenied(
            'The membership is not assigned to the resource campus.'
        )


def _ensure_resource_bookable(resource):
    campus = resource.building.campus
    institution = campus.institution
    if institution.status != Institution.Status.ACTIVE:
        raise BookingValidationError(
            {'resource': 'Bookings require an active institution.'}
        )
    if campus.status != campus.Status.ACTIVE:
        raise BookingValidationError(
            {'resource': 'Bookings require an active campus.'}
        )
    if resource.building.status != resource.building.Status.ACTIVE:
        raise BookingValidationError(
            {'resource': 'Bookings require an active building.'}
        )
    if resource.status != Resource.Status.ACTIVE:
        raise BookingValidationError(
            {'resource': 'Inactive resources cannot be booked.'}
        )
    try:
        get_campus_timezone(campus)
    except DjangoValidationError as error:
        raise BookingValidationError(
            {'timezone': 'A campus timezone must be configured.'}
        ) from error


def _parse_campus_datetime(value, campus, field_name):
    try:
        return parse_campus_datetime(value, campus, field_name)
    except DjangoValidationError as error:
        detail = error.message_dict if hasattr(error, 'message_dict') else error.messages
        raise BookingValidationError(detail) from error


def _parse_interval(start_at, end_at, campus):
    return (
        _parse_campus_datetime(start_at, campus, 'start_at'),
        _parse_campus_datetime(end_at, campus, 'end_at'),
    )


def _clean_model(instance, exclude=None, *, validate_constraints=True):
    try:
        instance.full_clean(
            exclude=exclude,
            validate_constraints=validate_constraints,
        )
    except DjangoValidationError as error:
        detail = error.message_dict if hasattr(error, 'message_dict') else error.messages
        raise BookingValidationError(detail) from error


def _booking_state(booking):
    return {
        'resource_id': str(booking.resource_id),
        'start_at': booking.start_at.isoformat(),
        'end_at': booking.end_at.isoformat(),
        'purpose': booking.purpose,
        'status': booking.status,
    }


def _amendment_state(amendment):
    return {
        'resource_id': str(amendment.proposed_resource_id),
        'start_at': amendment.proposed_start_at.isoformat(),
        'end_at': amendment.proposed_end_at.isoformat(),
        'purpose': amendment.proposed_purpose,
        'status': amendment.status,
    }


def _changed_fields(previous_state, new_state):
    return {
        field: {'old': previous_state.get(field), 'new': new_state.get(field)}
        for field in new_state
        if previous_state.get(field) != new_state.get(field)
    }


def _record_event(
    *,
    booking,
    actor,
    event_type,
    previous_state=None,
    new_state=None,
    changes=None,
    reason='',
    amendment=None,
):
    event = BookingEvent(
        booking=booking,
        amendment=amendment,
        actor=actor,
        event_type=event_type,
        previous_state=previous_state,
        new_state=new_state,
        changes=changes or {},
        reason=reason,
    )
    _clean_model(event)
    event.save(force_insert=True)
    transaction.on_commit(
        lambda: _create_booking_notifications(event.pk)
    )
    return event


def _create_booking_notifications(event_id):
    """Create in-app notifications once the booking transaction commits."""
    from apps.notifications.services import notify_booking_event

    try:
        notify_booking_event(event_id)
    except Exception:
        logger.exception(
            'Could not create notifications for booking event %s',
            event_id,
        )


def _is_overlap_constraint_error(error):
    cause = error.__cause__
    while cause is not None:
        diagnostic = getattr(cause, 'diag', None)
        if (
            getattr(diagnostic, 'constraint_name', None)
            == 'booking_resource_approved_no_overlap'
        ):
            return True
        cause = cause.__cause__
    return False


def _save_booking(booking, update_fields):
    try:
        with transaction.atomic():
            booking.save(update_fields=update_fields)
    except IntegrityError as error:
        if _is_overlap_constraint_error(error):
            raise BookingConflict(
                'The resource is no longer available for the requested interval.'
            ) from error
        raise


def _reviewer_for_resources(actor, membership_id, resources):
    institution_id = resources[0].building.campus.institution_id
    membership = _get_membership(actor, membership_id, institution_id)
    if membership.role not in (
        InstitutionMembership.Role.INSTITUTION_ADMIN,
        InstitutionMembership.Role.CAMPUS_MANAGER,
    ):
        raise BookingPermissionDenied(
            'Only Institution Admins and assigned Campus Managers may review bookings.'
        )
    for resource in resources:
        _ensure_resource_access(membership, resource)
    return membership


def _require_reason(reason, field_name):
    if not isinstance(reason, str) or not reason.strip():
        raise BookingValidationError(
            {field_name: 'A non-empty reason is required.'}
        )
    return reason.strip()


def _normalize_purpose(purpose):
    if not isinstance(purpose, str) or not purpose.strip():
        raise BookingValidationError(
            {'purpose': 'A non-empty booking purpose is required.'}
        )
    return purpose.strip()


@transaction.atomic
def create_booking(
    *,
    actor,
    requester_membership_id,
    resource_id,
    start_at,
    end_at,
    purpose,
):
    membership = _get_membership(actor, requester_membership_id)
    resource = _get_resource(resource_id)
    _ensure_resource_access(membership, resource)
    _ensure_resource_bookable(resource)

    locked_resources = lock_resources_for_availability([resource_id])
    resource = locked_resources[str(resource_id)]
    _ensure_resource_access(membership, resource)
    _ensure_resource_bookable(resource)
    parsed_start, parsed_end = _parse_interval(
        start_at,
        end_at,
        resource.building.campus,
    )
    booking = Booking(
        resource=resource,
        requester_membership=membership,
        start_at=parsed_start,
        end_at=parsed_end,
        purpose=_normalize_purpose(purpose),
        status=Booking.Status.PENDING,
    )
    _clean_model(booking)
    assert_resource_available(
        resource_id,
        parsed_start,
        parsed_end,
        locked_resources=locked_resources,
    )
    booking.save(force_insert=True)
    state = _booking_state(booking)
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.BOOKING_CREATED,
        new_state=state,
        changes=state,
    )
    return booking


def check_resource_availability(
    *,
    actor,
    requester_membership_id,
    resource_id,
    start_at,
    end_at,
):
    membership = _get_membership(actor, requester_membership_id)
    resource = _get_resource(resource_id)
    _ensure_resource_access(membership, resource)
    _ensure_resource_bookable(resource)

    parsed_start, parsed_end = _parse_interval(
        start_at,
        end_at,
        resource.building.campus,
    )
    candidate = Booking(
        resource=resource,
        requester_membership=membership,
        start_at=parsed_start,
        end_at=parsed_end,
        purpose='Availability check',
        status=Booking.Status.PENDING,
    )
    _clean_model(candidate, validate_constraints=False)
    try:
        assert_resource_available(
            resource_id,
            parsed_start,
            parsed_end,
            require_lock=False,
        )
    except BookingConflict:
        return False
    return True


@transaction.atomic
def edit_pending_booking(
    *,
    actor,
    booking_id,
    start_at=None,
    end_at=None,
    purpose=None,
    resource_id=None,
):
    booking = _get_booking(booking_id, for_update=True)
    membership = _get_membership(
        actor,
        booking.requester_membership_id,
        booking.requester_membership.institution_id,
    )
    if booking.requester_membership.user_id != actor.pk:
        raise BookingPermissionDenied('Only the requester may edit this booking.')
    if booking.status != Booking.Status.PENDING:
        raise BookingStateError('Only pending bookings may be edited.')

    target_resource_id = resource_id or booking.resource_id
    locked_resources = lock_resources_for_availability(
        [booking.resource_id, target_resource_id]
    )
    target_resource = locked_resources[str(target_resource_id)]
    _ensure_resource_access(membership, target_resource)
    _ensure_resource_bookable(target_resource)
    new_start = (
        _parse_campus_datetime(start_at, target_resource.building.campus, 'start_at')
        if start_at is not None
        else booking.start_at
    )
    new_end = (
        _parse_campus_datetime(end_at, target_resource.building.campus, 'end_at')
        if end_at is not None
        else booking.end_at
    )
    previous_state = _booking_state(booking)
    booking.resource = target_resource
    booking.start_at = new_start
    booking.end_at = new_end
    if purpose is not None:
        booking.purpose = _normalize_purpose(purpose)
    _clean_model(booking)
    new_state = _booking_state(booking)
    changes = _changed_fields(previous_state, new_state)
    if not changes:
        return booking
    assert_resource_available(
        target_resource_id,
        new_start,
        new_end,
        exclude_booking_id=booking.pk,
        locked_resources=locked_resources,
    )
    _save_booking(
        booking,
        ['resource', 'start_at', 'end_at', 'purpose', 'updated_at'],
    )
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.BOOKING_EDITED,
        previous_state=previous_state,
        new_state=new_state,
        changes=changes,
    )
    return booking


@transaction.atomic
def approve_booking(*, actor, reviewer_membership_id, booking_id):
    booking = _get_booking(booking_id, for_update=True)
    if booking.status != Booking.Status.PENDING:
        raise BookingStateError('Only pending bookings may be approved.')
    if booking.requester_membership.user_id == actor.pk:
        raise BookingPermissionDenied('Requesters cannot approve their own bookings.')

    locked_resources = lock_resources_for_availability([booking.resource_id])
    resource = locked_resources[str(booking.resource_id)]
    _reviewer_for_resources(actor, reviewer_membership_id, [resource])
    requester = _get_membership(
        booking.requester_membership.user,
        booking.requester_membership_id,
        resource.building.campus.institution_id,
    )
    _ensure_resource_access(requester, resource)
    _ensure_resource_bookable(resource)
    assert_resource_available(
        resource.pk,
        booking.start_at,
        booking.end_at,
        exclude_booking_id=booking.pk,
        locked_resources=locked_resources,
    )

    previous_state = _booking_state(booking)
    booking.status = Booking.Status.APPROVED
    booking.reviewed_by = actor
    booking.reviewed_at = timezone.now()
    booking.review_note = ''
    _clean_model(
        booking,
        exclude=['status'],
        validate_constraints=False,
    )
    _save_booking(
        booking,
        ['status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at'],
    )
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.BOOKING_APPROVED,
        previous_state=previous_state,
        new_state=_booking_state(booking),
    )
    return booking


@transaction.atomic
def reject_booking(
    *,
    actor,
    reviewer_membership_id,
    booking_id,
    reason,
):
    reason = _require_reason(reason, 'reason')
    booking = _get_booking(booking_id, for_update=True)
    if booking.status != Booking.Status.PENDING:
        raise BookingStateError('Only pending bookings may be rejected.')
    if booking.requester_membership.user_id == actor.pk:
        raise BookingPermissionDenied('Requesters cannot reject their own bookings.')

    resource = _get_resource(booking.resource_id)
    _reviewer_for_resources(actor, reviewer_membership_id, [resource])
    previous_state = _booking_state(booking)
    booking.status = Booking.Status.REJECTED
    booking.reviewed_by = actor
    booking.reviewed_at = timezone.now()
    booking.review_note = reason
    booking.save(
        update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at']
    )
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.BOOKING_REJECTED,
        previous_state=previous_state,
        new_state=_booking_state(booking),
        reason=reason,
    )
    return booking


@transaction.atomic
def cancel_booking(*, actor, booking_id, reason, reviewer_membership_id=None):
    reason = _require_reason(reason, 'reason')
    booking = _get_booking(booking_id, for_update=True)
    if booking.status not in (Booking.Status.PENDING, Booking.Status.APPROVED):
        raise BookingStateError('Only pending or approved bookings may be cancelled.')
    if timezone.now() >= booking.start_at:
        raise BookingStateError('A booking cannot be cancelled at or after its start.')

    resources = lock_resources_for_availability([booking.resource_id])
    resource = resources[str(booking.resource_id)]
    if booking.requester_membership.user_id == actor.pk:
        _get_membership(
            actor,
            booking.requester_membership_id,
            booking.requester_membership.institution_id,
        )
    else:
        _reviewer_for_resources(actor, reviewer_membership_id, [resource])

    previous_state = _booking_state(booking)
    booking.status = Booking.Status.CANCELLED
    booking.reviewed_by = actor
    booking.reviewed_at = timezone.now()
    booking.review_note = reason
    booking.save(
        update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at']
    )
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.BOOKING_CANCELLED,
        previous_state=previous_state,
        new_state=_booking_state(booking),
        reason=reason,
    )
    return booking


@transaction.atomic
def complete_booking(*, actor, reviewer_membership_id, booking_id):
    booking = _get_booking(booking_id, for_update=True)
    if booking.status != Booking.Status.APPROVED:
        raise BookingStateError('Only approved bookings may be completed.')
    if timezone.now() < booking.end_at:
        raise BookingStateError('A booking cannot be completed before its end time.')

    locked_resources = lock_resources_for_availability([booking.resource_id])
    resource = locked_resources[str(booking.resource_id)]
    _reviewer_for_resources(actor, reviewer_membership_id, [resource])

    previous_state = _booking_state(booking)
    booking.status = Booking.Status.COMPLETED
    _save_booking(booking, ['status', 'updated_at'])
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.BOOKING_COMPLETED,
        previous_state=previous_state,
        new_state=_booking_state(booking),
    )
    return booking


@transaction.atomic
def request_amendment(
    *,
    actor,
    booking_id,
    start_at=None,
    end_at=None,
    purpose=None,
    resource_id=None,
):
    booking = _get_booking(booking_id, for_update=True)
    if booking.status != Booking.Status.APPROVED:
        raise BookingStateError('Only approved bookings may be amended.')
    membership = _get_membership(
        actor,
        booking.requester_membership_id,
        booking.requester_membership.institution_id,
    )
    if booking.requester_membership.user_id != actor.pk:
        raise BookingPermissionDenied(
            'Only the requester may request a booking amendment.'
        )

    target_resource = _get_resource(resource_id or booking.resource_id)
    _ensure_resource_access(membership, target_resource)
    _ensure_resource_bookable(target_resource)
    proposed_start = (
        _parse_campus_datetime(
            start_at,
            target_resource.building.campus,
            'start_at',
        )
        if start_at is not None
        else booking.start_at
    )
    proposed_end = (
        _parse_campus_datetime(
            end_at,
            target_resource.building.campus,
            'end_at',
        )
        if end_at is not None
        else booking.end_at
    )
    proposed_purpose = (
        _normalize_purpose(purpose) if purpose is not None else booking.purpose
    )
    if (
        target_resource.pk == booking.resource_id
        and proposed_start == booking.start_at
        and proposed_end == booking.end_at
        and proposed_purpose == booking.purpose
    ):
        raise BookingValidationError(
            {'non_field_errors': 'Specify at least one change to request an amendment.'}
        )
    proposed_booking = Booking(
        resource=target_resource,
        requester_membership=membership,
        start_at=proposed_start,
        end_at=proposed_end,
        purpose=proposed_purpose,
        status=Booking.Status.PENDING,
    )
    _clean_model(proposed_booking)

    amendment = BookingAmendment(
        booking=booking,
        requested_by_membership=membership,
        source_state=_booking_state(booking),
        proposed_resource=target_resource,
        proposed_start_at=proposed_start,
        proposed_end_at=proposed_end,
        proposed_purpose=proposed_purpose,
    )
    _clean_model(amendment)
    amendment.save(force_insert=True)
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.AMENDMENT_REQUESTED,
        previous_state=_booking_state(booking),
        new_state=_amendment_state(amendment),
        changes=_changed_fields(_booking_state(booking), _amendment_state(amendment)),
        amendment=amendment,
    )
    return amendment


@transaction.atomic
def approve_amendment(
    *,
    actor,
    reviewer_membership_id,
    booking_id,
    amendment_id,
):
    booking = _get_booking(booking_id, for_update=True)
    try:
        amendment = BookingAmendment.objects.select_for_update().get(
            pk=amendment_id,
            booking=booking,
        )
    except BookingAmendment.DoesNotExist as error:
        raise BookingNotFound('Booking amendment not found.') from error
    if booking.status != Booking.Status.APPROVED:
        raise BookingStateError('Only amendments to approved bookings may be approved.')
    if amendment.status != BookingAmendment.Status.PENDING:
        raise BookingStateError('Only pending amendments may be approved.')
    if amendment.source_state != _booking_state(booking):
        raise BookingStateError(
            'The booking changed after this amendment was requested.'
        )
    if amendment.requested_by_membership.user_id == actor.pk:
        raise BookingPermissionDenied(
            'Amendment requesters cannot approve their own amendments.'
        )

    resource_ids = [booking.resource_id, amendment.proposed_resource_id]
    locked_resources = lock_resources_for_availability(resource_ids)
    current_resource = locked_resources[str(booking.resource_id)]
    proposed_resource = locked_resources[str(amendment.proposed_resource_id)]
    _reviewer_for_resources(
        actor,
        reviewer_membership_id,
        [current_resource, proposed_resource],
    )
    requester = _get_membership(
        amendment.requested_by_membership.user,
        amendment.requested_by_membership_id,
        proposed_resource.building.campus.institution_id,
    )
    _ensure_resource_access(requester, proposed_resource)
    _ensure_resource_bookable(proposed_resource)
    assert_resource_available(
        proposed_resource.pk,
        amendment.proposed_start_at,
        amendment.proposed_end_at,
        exclude_booking_id=booking.pk,
        locked_resources=locked_resources,
    )

    previous_state = _booking_state(booking)
    booking.resource = proposed_resource
    booking.start_at = amendment.proposed_start_at
    booking.end_at = amendment.proposed_end_at
    booking.purpose = amendment.proposed_purpose
    _clean_model(
        booking,
        exclude=['status'],
        validate_constraints=False,
    )
    _save_booking(
        booking,
        ['resource', 'start_at', 'end_at', 'purpose', 'updated_at'],
    )

    amendment.status = BookingAmendment.Status.APPROVED
    amendment.reviewed_by = actor
    amendment.reviewed_at = timezone.now()
    amendment.review_note = ''
    _clean_model(amendment)
    amendment.save(
        update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at']
    )
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.AMENDMENT_APPROVED,
        previous_state=previous_state,
        new_state=_booking_state(booking),
        changes=_changed_fields(previous_state, _booking_state(booking)),
        amendment=amendment,
    )
    return amendment


@transaction.atomic
def reject_amendment(
    *,
    actor,
    reviewer_membership_id,
    booking_id,
    amendment_id,
    reason,
):
    reason = _require_reason(reason, 'reason')
    booking = _get_booking(booking_id, for_update=True)
    try:
        amendment = BookingAmendment.objects.select_for_update().get(
            pk=amendment_id,
            booking=booking,
        )
    except BookingAmendment.DoesNotExist as error:
        raise BookingNotFound('Booking amendment not found.') from error
    if amendment.status != BookingAmendment.Status.PENDING:
        raise BookingStateError('Only pending amendments may be rejected.')
    if amendment.requested_by_membership.user_id == actor.pk:
        raise BookingPermissionDenied(
            'Amendment requesters cannot reject their own amendments.'
        )
    resources = [
        _get_resource(booking.resource_id),
        _get_resource(amendment.proposed_resource_id),
    ]
    _reviewer_for_resources(actor, reviewer_membership_id, resources)
    previous_state = _amendment_state(amendment)
    amendment.status = BookingAmendment.Status.REJECTED
    amendment.reviewed_by = actor
    amendment.reviewed_at = timezone.now()
    amendment.review_note = reason
    _clean_model(amendment)
    amendment.save(
        update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note', 'updated_at']
    )
    _record_event(
        booking=booking,
        actor=actor,
        event_type=BookingEvent.Type.AMENDMENT_REJECTED,
        previous_state=previous_state,
        new_state=_amendment_state(amendment),
        reason=reason,
        amendment=amendment,
    )
    return amendment
