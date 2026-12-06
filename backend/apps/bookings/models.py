import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Func, Q, Value
from django.utils import timezone

from apps.institutions.booking_policies import (
    PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
    PLATFORM_MAX_BOOKING_DURATION_MINUTES,
)
from apps.institutions.models import Institution, InstitutionMembership
from apps.resources.models import Resource


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        CANCELLED = 'cancelled', 'Cancelled'
        COMPLETED = 'completed', 'Completed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource = models.ForeignKey(
        Resource,
        on_delete=models.PROTECT,
        related_name='bookings',
    )
    requester_membership = models.ForeignKey(
        InstitutionMembership,
        on_delete=models.PROTECT,
        related_name='bookings',
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    purpose = models.TextField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='reviewed_bookings',
        blank=True,
        null=True,
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gt=F('start_at')),
                name='booking_positive_interval',
            ),
            models.CheckConstraint(
                condition=Q(
                    end_at__lte=F('start_at')
                    + timedelta(minutes=PLATFORM_MAX_BOOKING_DURATION_MINUTES)
                ),
                name='booking_platform_duration_cap',
            ),
            ExclusionConstraint(
                expressions=[
                    ('resource_id', RangeOperators.EQUAL),
                    (
                        Func(
                            F('start_at'),
                            F('end_at'),
                            Value('[)'),
                            function='TSTZRANGE',
                            output_field=DateTimeRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=Q(status='approved'),
                name='booking_resource_approved_no_overlap',
            ),
        ]
        indexes = [
            models.Index(
                fields=['requester_membership', 'start_at'],
                name='booking_requester_start_idx',
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        aware_times = {}

        for field_name in ('start_at', 'end_at'):
            value = getattr(self, field_name)
            aware_times[field_name] = value is not None and timezone.is_aware(value)
            if value is not None and not aware_times[field_name]:
                errors[field_name] = 'A timezone-aware timestamp is required.'

        start_is_aware = aware_times.get('start_at', False)
        end_is_aware = aware_times.get('end_at', False)
        if self.start_at is not None and self.end_at is not None:
            if start_is_aware and end_is_aware:
                if self.start_at >= self.end_at:
                    errors['end_at'] = 'End time must be after start time.'
                else:
                    duration = self.end_at - self.start_at
                    if duration > timedelta(
                        minutes=PLATFORM_MAX_BOOKING_DURATION_MINUTES
                    ):
                        errors['end_at'] = (
                            'A booking cannot exceed the platform maximum '
                            'duration of 4 hours.'
                        )

        now = timezone.now()
        resource = self._get_resource()
        membership = self._get_requester_membership()

        if self.start_at is not None and start_is_aware:
            if self.start_at <= now:
                errors['start_at'] = 'Booking start time must be in the future.'
            else:
                configured_advance_limits = []
                if resource is not None:
                    campus = resource.building.campus
                    institution = campus.institution
                    configured_advance_limits.extend(
                        limit
                        for limit in (
                            institution.max_advance_booking_days,
                            campus.max_advance_booking_days,
                        )
                        if limit is not None
                    )
                max_advance_days = min(
                    [PLATFORM_MAX_ADVANCE_BOOKING_DAYS, *configured_advance_limits]
                )
                if self.start_at > now + timedelta(days=max_advance_days):
                    errors['start_at'] = (
                        f'Bookings may be made no more than {max_advance_days} '
                        'days in advance.'
                    )

        if resource is not None and membership is not None:
            institution = resource.building.campus.institution
            if institution.pk != membership.institution_id:
                errors['requester_membership'] = (
                    'Requester membership and resource must belong to the same institution.'
                )
            elif membership.status != InstitutionMembership.Status.ACTIVE:
                errors['requester_membership'] = (
                    'The requester must have an active institution membership.'
                )
            elif institution.status != Institution.Status.ACTIVE:
                errors['requester_membership'] = (
                    'Bookings require an active institution.'
                )

            if resource.status != Resource.Status.ACTIVE:
                errors['resource'] = 'Inactive resources cannot be booked.'

            if (
                self.start_at is not None
                and self.end_at is not None
                and start_is_aware
                and end_is_aware
                and self.start_at < self.end_at
            ):
                configured_duration_limits = []
                campus = resource.building.campus
                configured_duration_limits.extend(
                    limit
                    for limit in (
                        campus.institution.max_booking_duration_minutes,
                        campus.max_booking_duration_minutes,
                    )
                    if limit is not None
                )
                max_duration_minutes = min(
                    [
                        PLATFORM_MAX_BOOKING_DURATION_MINUTES,
                        *configured_duration_limits,
                    ]
                )
                if self.end_at - self.start_at > timedelta(
                    minutes=max_duration_minutes
                ):
                    errors['end_at'] = (
                        f'Booking duration exceeds the {max_duration_minutes}-'
                        'minute limit for this institution and campus.'
                    )

        if errors:
            raise ValidationError(errors)

    def _get_resource(self):
        if not self.resource_id:
            return None
        resource = self._state.fields_cache.get('resource')
        if resource is not None:
            return resource
        return (
            Resource.objects.select_related('building__campus__institution')
            .filter(pk=self.resource_id)
            .first()
        )

    def _get_requester_membership(self):
        if not self.requester_membership_id:
            return None
        membership = self._state.fields_cache.get('requester_membership')
        if membership is not None:
            return membership
        return (
            InstitutionMembership.objects.filter(pk=self.requester_membership_id)
            .select_related('institution')
            .first()
        )

    def __str__(self):
        return f'{self.resource} ({self.start_at} - {self.end_at})'


class BookingAmendment(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.ForeignKey(
        Booking,
        on_delete=models.PROTECT,
        related_name='amendments',
    )
    requested_by_membership = models.ForeignKey(
        InstitutionMembership,
        on_delete=models.PROTECT,
        related_name='booking_amendments',
    )
    source_state = models.JSONField()
    proposed_resource = models.ForeignKey(
        Resource,
        on_delete=models.PROTECT,
        related_name='proposed_booking_amendments',
    )
    proposed_start_at = models.DateTimeField()
    proposed_end_at = models.DateTimeField()
    proposed_purpose = models.TextField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='reviewed_booking_amendments',
        blank=True,
        null=True,
    )
    reviewed_at = models.DateTimeField(blank=True, null=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['booking', 'status'],
                name='booking_amend_status_idx',
            ),
        ]

    def clean(self):
        errors = {}
        if self.booking_id and self.requested_by_membership_id:
            if (
                self.booking.requester_membership_id
                != self.requested_by_membership_id
            ):
                errors['requested_by_membership'] = (
                    'Only the booking requester may request an amendment.'
                )
        if self.booking_id and self.proposed_resource_id:
            booking_institution_id = (
                self.booking.resource.building.campus.institution_id
            )
            proposed_institution_id = (
                self.proposed_resource.building.campus.institution_id
            )
            if booking_institution_id != proposed_institution_id:
                errors['proposed_resource'] = (
                    'Amended resources must belong to the booking institution.'
                )
            if (
                self.requested_by_membership_id
                and self.requested_by_membership.institution_id
                != proposed_institution_id
            ):
                errors['proposed_resource'] = (
                    'Requester membership and proposed resource must belong to the same institution.'
                )
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f'{self.booking_id} amendment ({self.get_status_display()})'


class BookingEventQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError('Booking history events are immutable.')

    def delete(self):
        raise ValidationError('Booking history events are immutable.')

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError('Booking history events are immutable.')


class BookingEvent(models.Model):
    class Type(models.TextChoices):
        BOOKING_CREATED = 'booking_created', 'Booking created'
        BOOKING_EDITED = 'booking_edited', 'Booking edited'
        BOOKING_APPROVED = 'booking_approved', 'Booking approved'
        BOOKING_REJECTED = 'booking_rejected', 'Booking rejected'
        BOOKING_CANCELLED = 'booking_cancelled', 'Booking cancelled'
        BOOKING_COMPLETED = 'booking_completed', 'Booking completed'
        AMENDMENT_REQUESTED = 'amendment_requested', 'Amendment requested'
        AMENDMENT_APPROVED = 'amendment_approved', 'Amendment approved'
        AMENDMENT_REJECTED = 'amendment_rejected', 'Amendment rejected'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.ForeignKey(
        Booking,
        on_delete=models.PROTECT,
        related_name='events',
    )
    amendment = models.ForeignKey(
        BookingAmendment,
        on_delete=models.PROTECT,
        related_name='events',
        blank=True,
        null=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='booking_events',
    )
    event_type = models.CharField(max_length=32, choices=Type.choices)
    occurred_at = models.DateTimeField(auto_now_add=True)
    previous_state = models.JSONField(blank=True, null=True)
    new_state = models.JSONField(blank=True, null=True)
    changes = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)

    objects = BookingEventQuerySet.as_manager()

    class Meta:
        ordering = ['occurred_at', 'id']
        indexes = [
            models.Index(
                fields=['booking', 'occurred_at'],
                name='booking_event_time_idx',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Booking history events are immutable.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Booking history events are immutable.')

    def __str__(self):
        return f'{self.booking_id} - {self.get_event_type_display()}'


class MaintenanceRecordQuerySet(models.QuerySet):
    protected_fields = {
        'resource',
        'resource_id',
        'start_at',
        'end_at',
        'issue',
        'status',
        'resolution',
    }

    def update(self, **kwargs):
        if self.protected_fields.intersection(kwargs):
            raise ValidationError(
                'Change maintenance through maintenance services.'
            )
        return super().update(**kwargs)

    def bulk_update(self, objs, fields, batch_size=None):
        if self.protected_fields.intersection(fields):
            raise ValidationError(
                'Change maintenance through maintenance services.'
            )
        return super().bulk_update(objs, fields, batch_size=batch_size)

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError('Create maintenance records through maintenance services.')

    def delete(self):
        raise ValidationError('Maintenance history records cannot be deleted.')


class MaintenanceRecord(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', 'Scheduled'
        IN_PROGRESS = 'in_progress', 'In progress'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    BLOCKING_STATUSES = (Status.SCHEDULED, Status.IN_PROGRESS)
    objects = MaintenanceRecordQuerySet.as_manager()
    ALLOWED_TRANSITIONS = {
        Status.SCHEDULED: {
            Status.IN_PROGRESS,
            Status.COMPLETED,
            Status.CANCELLED,
        },
        Status.IN_PROGRESS: {
            Status.COMPLETED,
            Status.CANCELLED,
        },
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
    }
    _SERVICE_WRITE_TOKEN = object()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource = models.ForeignKey(
        Resource,
        on_delete=models.PROTECT,
        related_name='maintenance_records',
    )
    issue = models.TextField()
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SCHEDULED,
    )
    resolution = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_maintenance_records',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_at']
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gt=F('start_at')),
                name='maintenance_positive_interval',
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        'scheduled',
                        'in_progress',
                        'completed',
                        'cancelled',
                    ]
                ),
                name='maintenance_valid_status',
            ),
        ]
        indexes = [
            models.Index(
                fields=['resource', 'status', 'start_at'],
                name='maint_resource_status_idx',
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.status not in self.Status.values:
            errors['status'] = 'Select a valid maintenance status.'
        for field_name in ('start_at', 'end_at'):
            value = getattr(self, field_name)
            if value is not None and not timezone.is_aware(value):
                errors[field_name] = 'A timezone-aware timestamp is required.'
        if (
            self.start_at is not None
            and self.end_at is not None
            and timezone.is_aware(self.start_at)
            and timezone.is_aware(self.end_at)
            and self.start_at >= self.end_at
        ):
            errors['end_at'] = 'End time must be after start time.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, _service_write_token=None, **kwargs):
        is_new = self._state.adding
        if is_new:
            if _service_write_token is not self._SERVICE_WRITE_TOKEN:
                raise ValidationError(
                    'Create maintenance records through maintenance services.'
                )
        else:
            previous = (
                type(self).objects.filter(pk=self.pk)
                .values('resource_id', 'start_at', 'end_at', 'issue', 'status', 'resolution')
                .first()
            )
            if previous is None:
                raise ValidationError('Maintenance record no longer exists.')
            protected_fields = (
                'resource_id',
                'start_at',
                'end_at',
                'issue',
                'status',
                'resolution',
            )
            changed_fields = [
                field
                for field in protected_fields
                if getattr(self, field) != previous[field]
            ]
            if changed_fields:
                if _service_write_token is not self._SERVICE_WRITE_TOKEN:
                    raise ValidationError(
                        'Change maintenance through maintenance services.'
                    )
                if self.status != previous['status'] and self.status not in (
                    self.ALLOWED_TRANSITIONS.get(previous['status'], set())
                ):
                    raise ValidationError(
                        {'status': 'This maintenance status transition is not permitted.'}
                    )
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Maintenance history records cannot be deleted.')

    def __str__(self):
        return f'{self.resource} maintenance ({self.start_at} - {self.end_at})'


class MaintenanceEventQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError('Maintenance events are immutable.')

    def delete(self):
        raise ValidationError('Maintenance events are immutable.')

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError('Maintenance events are immutable.')


class MaintenanceEvent(models.Model):
    class Type(models.TextChoices):
        MAINTENANCE_CREATED = 'maintenance_created', 'Maintenance created'
        MAINTENANCE_RESCHEDULED = 'maintenance_rescheduled', 'Maintenance rescheduled'
        MAINTENANCE_STARTED = 'maintenance_started', 'Maintenance started'
        MAINTENANCE_COMPLETED = 'maintenance_completed', 'Maintenance completed'
        MAINTENANCE_CANCELLED = 'maintenance_cancelled', 'Maintenance cancelled'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    maintenance = models.ForeignKey(
        MaintenanceRecord,
        on_delete=models.PROTECT,
        related_name='events',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='maintenance_events',
    )
    event_type = models.CharField(max_length=32, choices=Type.choices)
    occurred_at = models.DateTimeField(auto_now_add=True)
    previous_state = models.JSONField(blank=True, null=True)
    new_state = models.JSONField(blank=True, null=True)
    reason = models.TextField(blank=True)

    objects = MaintenanceEventQuerySet.as_manager()

    class Meta:
        ordering = ['occurred_at', 'id']
        indexes = [
            models.Index(
                fields=['maintenance', 'occurred_at'],
                name='maintenance_event_time_idx',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Maintenance events are immutable.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Maintenance events are immutable.')
