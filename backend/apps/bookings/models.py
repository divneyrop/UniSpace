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
