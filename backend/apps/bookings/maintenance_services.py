from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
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
    BookingValidationError,
    MaintenanceBookingConflict,
    MaintenanceCampusTimezoneError,
    MaintenanceConflict,
    MaintenanceNotFound,
    MaintenancePermissionDenied,
    MaintenanceStateError,
    MaintenanceValidationError,
)
from .models import (
    MaintenanceEvent,
    MaintenanceRecord,
)


def _get_resource(resource_id):
    try:
        return Resource.objects.select_related(
            'building__campus__institution'
        ).get(pk=resource_id)
    except Resource.DoesNotExist as error:
        raise MaintenanceNotFound('Resource not found.') from error


def _get_maintenance(maintenance_id, *, for_update=False):
    queryset = MaintenanceRecord.objects.select_related(
        'resource__building__campus__institution',
    )
    if for_update:
        queryset = queryset.select_for_update(of=('self',))
    try:
        return queryset.get(pk=maintenance_id)
    except MaintenanceRecord.DoesNotExist as error:
        raise MaintenanceNotFound('Maintenance record not found.') from error


def _actor_membership(actor, resource):
    institution = resource.building.campus.institution
    try:
        membership = InstitutionMembership.objects.select_related(
            'institution',
        ).get(
            user=actor,
            institution=institution,
            status=InstitutionMembership.Status.ACTIVE,
        )
    except InstitutionMembership.DoesNotExist as error:
        raise MaintenancePermissionDenied(
            'An active institution membership is required.'
        ) from error
    if institution.status != Institution.Status.ACTIVE:
        raise MaintenancePermissionDenied(
            'Maintenance requires an active institution.'
        )
    if membership.role not in (
        InstitutionMembership.Role.INSTITUTION_ADMIN,
        InstitutionMembership.Role.CAMPUS_MANAGER,
    ):
        raise MaintenancePermissionDenied(
            'Only Institution Admins and Campus Managers may manage maintenance.'
        )
    if not can_access_campus(membership, resource.building.campus):
        raise MaintenancePermissionDenied(
            'The membership is not assigned to the resource campus.'
        )
    return membership


def _ensure_resource_available_for_maintenance(resource):
    campus = resource.building.campus
    if campus.status != campus.Status.ACTIVE:
        raise MaintenanceValidationError(
            {'resource': 'Maintenance requires an active campus.'}
        )
    if resource.building.status != resource.building.Status.ACTIVE:
        raise MaintenanceValidationError(
            {'resource': 'Maintenance requires an active building.'}
        )
    if resource.status != Resource.Status.ACTIVE:
        raise MaintenanceValidationError(
            {'resource': 'Maintenance requires an active resource.'}
        )
    if not campus.timezone:
        raise MaintenanceCampusTimezoneError(
            {'timezone': 'This campus has no configured timezone.'}
        )
    try:
        get_campus_timezone(campus)
    except DjangoValidationError as error:
        detail = error.message_dict if hasattr(error, 'message_dict') else error.messages
        raise MaintenanceValidationError(detail) from error


def _parse_maintenance_interval(start_at, end_at, campus):
    if not campus.timezone:
        raise MaintenanceCampusTimezoneError(
            {'timezone': 'This campus has no configured timezone.'}
        )
    try:
        return (
            parse_campus_datetime(start_at, campus, 'start_at'),
            parse_campus_datetime(end_at, campus, 'end_at'),
        )
    except DjangoValidationError as error:
        detail = error.message_dict if hasattr(error, 'message_dict') else error.messages
        raise MaintenanceValidationError(detail) from error


def _validate_reason(reason, field_name='reason', *, required=False):
    if reason is None and not required:
        return ''
    if not isinstance(reason, str) or (required and not reason.strip()):
        raise MaintenanceValidationError(
            {field_name: 'A non-empty reason is required.'}
        )
    return reason.strip()


def _clean_model(instance):
    try:
        instance.full_clean()
    except DjangoValidationError as error:
        detail = error.message_dict if hasattr(error, 'message_dict') else error.messages
        raise MaintenanceValidationError(detail) from error


def _maintenance_state(record):
    return {
        'resource_id': str(record.resource_id),
        'start_at': record.start_at.isoformat(),
        'end_at': record.end_at.isoformat(),
        'issue': record.issue,
        'status': record.status,
        'resolution': record.resolution,
    }


def _record_event(*, record, actor, event_type, previous_state, reason=''):
    event = MaintenanceEvent(
        maintenance=record,
        actor=actor,
        event_type=event_type,
        previous_state=previous_state,
        new_state=_maintenance_state(record),
        reason=reason,
    )
    _clean_model(event)
    event.save(force_insert=True)
    return event


def _check_availability(resource, start_at, end_at, *, exclude_maintenance_id=None):
    try:
        return assert_resource_available(
            resource.pk,
            start_at,
            end_at,
            exclude_maintenance_id=exclude_maintenance_id,
            locked_resources={str(resource.pk): resource},
            booking_conflict_class=MaintenanceBookingConflict,
            maintenance_conflict_class=MaintenanceConflict,
        )
    except BookingValidationError as error:
        raise MaintenanceValidationError(error.detail) from error


def _save_record(record, update_fields=None):
    record.save(
        update_fields=update_fields,
        _service_write_token=MaintenanceRecord._SERVICE_WRITE_TOKEN,
    )


@transaction.atomic
def create_maintenance(
    *,
    actor,
    resource_id,
    start_at,
    end_at,
    issue,
):
    resource = _get_resource(resource_id)
    locked_resources = lock_resources_for_availability([resource.pk])
    resource = locked_resources[str(resource.pk)]
    _actor_membership(actor, resource)
    _ensure_resource_available_for_maintenance(resource)

    parsed_start, parsed_end = _parse_maintenance_interval(
        start_at,
        end_at,
        resource.building.campus,
    )
    if not isinstance(issue, str) or not issue.strip():
        raise MaintenanceValidationError(
            {'issue': 'A maintenance reason or description is required.'}
        )
    _check_availability(resource, parsed_start, parsed_end)

    record = MaintenanceRecord(
        resource=resource,
        start_at=parsed_start,
        end_at=parsed_end,
        issue=issue.strip(),
        status=MaintenanceRecord.Status.SCHEDULED,
        created_by=actor,
    )
    _clean_model(record)
    _save_record(record)
    _record_event(
        record=record,
        actor=actor,
        event_type=MaintenanceEvent.Type.MAINTENANCE_CREATED,
        previous_state=None,
        reason=record.issue,
    )
    return record


@transaction.atomic
def reschedule_maintenance(
    *,
    actor,
    maintenance_id,
    start_at,
    end_at,
    reason='',
):
    record = _get_maintenance(maintenance_id, for_update=True)
    if record.status != MaintenanceRecord.Status.SCHEDULED:
        raise MaintenanceStateError(
            'Only scheduled maintenance can be rescheduled.'
        )
    locked_resources = lock_resources_for_availability([record.resource_id])
    resource = locked_resources[str(record.resource_id)]
    _actor_membership(actor, resource)
    _ensure_resource_available_for_maintenance(resource)
    parsed_start, parsed_end = _parse_maintenance_interval(
        start_at,
        end_at,
        resource.building.campus,
    )
    reason = _validate_reason(reason)
    _check_availability(
        resource,
        parsed_start,
        parsed_end,
        exclude_maintenance_id=record.pk,
    )

    previous_state = _maintenance_state(record)
    record.start_at = parsed_start
    record.end_at = parsed_end
    _clean_model(record)
    _save_record(record, ['start_at', 'end_at', 'updated_at'])
    _record_event(
        record=record,
        actor=actor,
        event_type=MaintenanceEvent.Type.MAINTENANCE_RESCHEDULED,
        previous_state=previous_state,
        reason=reason,
    )
    return record


def _transition_maintenance(
    *,
    actor,
    maintenance_id,
    target_status,
    event_type,
    reason='',
    resolution=None,
    require_active_resource=True,
    check_availability=True,
):
    record = _get_maintenance(maintenance_id, for_update=True)
    allowed_transitions = MaintenanceRecord.ALLOWED_TRANSITIONS.get(
        record.status,
        set(),
    )
    if target_status not in allowed_transitions:
        raise MaintenanceStateError(
            f'Maintenance cannot transition from {record.status} to {target_status}.'
        )
    locked_resources = lock_resources_for_availability([record.resource_id])
    resource = locked_resources[str(record.resource_id)]
    _actor_membership(actor, resource)
    if require_active_resource:
        _ensure_resource_available_for_maintenance(resource)
    reason = _validate_reason(reason)
    if check_availability:
        _check_availability(
            resource,
            record.start_at,
            record.end_at,
            exclude_maintenance_id=record.pk,
        )

    previous_state = _maintenance_state(record)
    record.status = target_status
    if resolution is not None:
        record.resolution = resolution
    _clean_model(record)
    _save_record(record, ['status', 'resolution', 'updated_at'])
    _record_event(
        record=record,
        actor=actor,
        event_type=event_type,
        previous_state=previous_state,
        reason=reason,
    )
    return record


@transaction.atomic
def start_maintenance(*, actor, maintenance_id, reason=''):
    return _transition_maintenance(
        actor=actor,
        maintenance_id=maintenance_id,
        target_status=MaintenanceRecord.Status.IN_PROGRESS,
        event_type=MaintenanceEvent.Type.MAINTENANCE_STARTED,
        reason=reason,
    )


@transaction.atomic
def complete_maintenance(*, actor, maintenance_id, reason=''):
    return _transition_maintenance(
        actor=actor,
        maintenance_id=maintenance_id,
        target_status=MaintenanceRecord.Status.COMPLETED,
        event_type=MaintenanceEvent.Type.MAINTENANCE_COMPLETED,
        reason=reason,
        resolution=reason.strip() if isinstance(reason, str) else '',
        require_active_resource=False,
        check_availability=False,
    )


@transaction.atomic
def cancel_maintenance(*, actor, maintenance_id, reason=''):
    return _transition_maintenance(
        actor=actor,
        maintenance_id=maintenance_id,
        target_status=MaintenanceRecord.Status.CANCELLED,
        event_type=MaintenanceEvent.Type.MAINTENANCE_CANCELLED,
        reason=reason,
        require_active_resource=False,
        check_availability=False,
    )
