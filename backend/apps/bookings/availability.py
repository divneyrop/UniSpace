from django.core.exceptions import ValidationError
from django.db import connection
from django.utils import timezone

from apps.resources.models import Resource

from .exceptions import BookingConflict, BookingNotFound, BookingValidationError
from .models import Booking, MaintenanceRecord


def lock_resources_for_availability(resource_ids):
    if not connection.in_atomic_block:
        raise RuntimeError('Resource availability locks require transaction.atomic().')

    locked_resources = {}
    for resource_id in sorted({str(value) for value in resource_ids}):
        try:
            resource = (
                Resource.objects.select_for_update(of=('self',))
                .select_related('building__campus__institution')
                .get(pk=resource_id)
            )
        except Resource.DoesNotExist as error:
            raise BookingNotFound('Resource not found.') from error
        locked_resources[str(resource.pk)] = resource
    return locked_resources


def assert_resource_available(
    resource_id,
    start_at,
    end_at,
    *,
    exclude_booking_id=None,
    exclude_maintenance_id=None,
    locked_resources=None,
    require_lock=True,
    booking_conflict_class=BookingConflict,
    maintenance_conflict_class=BookingConflict,
):
    if (
        not timezone.is_aware(start_at)
        or not timezone.is_aware(end_at)
        or start_at >= end_at
    ):
        raise BookingValidationError(
            {'interval': 'An aware, positive interval is required.'}
        )

    if require_lock:
        if locked_resources is None:
            locked_resources = lock_resources_for_availability([resource_id])
        if str(resource_id) not in locked_resources:
            raise ValueError('The resource must be locked before checking availability.')
        resource = locked_resources[str(resource_id)]
    else:
        resource = (
            locked_resources.get(str(resource_id))
            if locked_resources is not None
            else None
        )
    booking_conflicts = Booking.objects.filter(
        resource_id=resource_id,
        status=Booking.Status.APPROVED,
        start_at__lt=end_at,
        end_at__gt=start_at,
    )
    if exclude_booking_id is not None:
        booking_conflicts = booking_conflicts.exclude(pk=exclude_booking_id)
    if booking_conflicts.exists():
        raise booking_conflict_class(
            'The resource is no longer available for the requested interval.'
        )

    maintenance_conflicts = MaintenanceRecord.objects.filter(
        resource_id=resource_id,
        status__in=MaintenanceRecord.BLOCKING_STATUSES,
        start_at__lt=end_at,
        end_at__gt=start_at,
    )
    if exclude_maintenance_id is not None:
        maintenance_conflicts = maintenance_conflicts.exclude(
            pk=exclude_maintenance_id
        )
    if maintenance_conflicts.exists():
        raise maintenance_conflict_class(
            'The resource is unavailable during the requested interval.'
        )
    return resource
