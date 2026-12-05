from datetime import timedelta
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from apps.institutions.models import (
    Building,
    Campus,
    Institution,
    InstitutionMembership,
)
from apps.resources.models import Resource, ResourceType

from .models import Booking


class BookingFixturesMixin:
    def setUp(self):
        user_model = get_user_model()
        self.requester = user_model.objects.create_user(
            'requester@example.edu',
            'test-password',
        )
        self.other_requester = user_model.objects.create_user(
            'other@example.edu',
            'test-password',
        )
        self.institution = Institution.objects.create(
            name='Example University',
            status=Institution.Status.ACTIVE,
        )
        self.other_institution = Institution.objects.create(
            name='Other University',
            status=Institution.Status.ACTIVE,
        )
        self.membership = InstitutionMembership.objects.create(
            user=self.requester,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.other_membership = InstitutionMembership.objects.create(
            user=self.other_requester,
            institution=self.other_institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.campus = Campus.objects.create(
            institution=self.institution,
            name='Main Campus',
        )
        self.other_campus = Campus.objects.create(
            institution=self.other_institution,
            name='Other Campus',
        )
        self.building = Building.objects.create(
            campus=self.campus,
            name='Library',
        )
        self.other_building = Building.objects.create(
            campus=self.other_campus,
            name='Other Library',
        )
        resource_type = ResourceType.objects.create(name='Study Room')
        self.resource = Resource.objects.create(
            building=self.building,
            resource_type=resource_type,
            name='Room 101',
        )
        self.other_resource = Resource.objects.create(
            building=self.other_building,
            resource_type=resource_type,
            name='Room 201',
        )

    def make_booking(self, **overrides):
        start_at = timezone.now() + timedelta(hours=1)
        values = {
            'resource': self.resource,
            'requester_membership': self.membership,
            'start_at': start_at,
            'end_at': start_at + timedelta(hours=1),
            'purpose': 'Study group',
            'status': Booking.Status.PENDING,
        }
        values.update(overrides)
        return Booking(**values)


class BookingModelTests(BookingFixturesMixin, TestCase):
    def test_booking_requires_aware_future_positive_interval(self):
        booking = self.make_booking(
            start_at=timezone.now() + timedelta(hours=1),
            end_at=timezone.now(),
        )

        with self.assertRaises(ValidationError) as raised:
            booking.clean()

        self.assertIn('end_at', raised.exception.message_dict)

        booking = self.make_booking(start_at=timezone.now().replace(tzinfo=None))
        with self.assertRaises(ValidationError) as raised:
            booking.clean()
        self.assertIn('start_at', raised.exception.message_dict)

        booking = self.make_booking(start_at=timezone.now() - timedelta(minutes=1))
        with self.assertRaises(ValidationError) as raised:
            booking.clean()
        self.assertIn('start_at', raised.exception.message_dict)

    def test_booking_enforces_platform_and_tenant_booking_limits(self):
        platform_start = timezone.now() + timedelta(hours=1)
        booking = self.make_booking(
            start_at=platform_start,
            end_at=platform_start + timedelta(hours=5),
        )
        with self.assertRaises(ValidationError) as raised:
            booking.clean()
        self.assertIn('end_at', raised.exception.message_dict)

        self.institution.max_booking_duration_minutes = 30
        self.institution.max_advance_booking_days = 7
        self.institution.save(
            update_fields=[
                'max_booking_duration_minutes',
                'max_advance_booking_days',
            ]
        )
        start_at = timezone.now() + timedelta(hours=1)
        booking = self.make_booking(
            start_at=start_at,
            end_at=start_at + timedelta(minutes=45),
        )
        with self.assertRaises(ValidationError) as raised:
            booking.clean()
        self.assertIn('end_at', raised.exception.message_dict)

        self.campus.max_booking_duration_minutes = 20
        self.campus.max_advance_booking_days = 3
        self.campus.save(
            update_fields=[
                'max_booking_duration_minutes',
                'max_advance_booking_days',
            ]
        )
        start_at = timezone.now() + timedelta(hours=1)
        booking = self.make_booking(
            start_at=start_at,
            end_at=start_at + timedelta(minutes=25),
        )
        with self.assertRaises(ValidationError) as raised:
            booking.clean()
        self.assertIn('end_at', raised.exception.message_dict)

        booking = self.make_booking(
            start_at=timezone.now() + timedelta(days=4),
            end_at=timezone.now() + timedelta(days=4, minutes=15),
        )
        with self.assertRaises(ValidationError) as raised:
            booking.clean()
        self.assertIn('start_at', raised.exception.message_dict)

    def test_booking_limit_overrides_cannot_exceed_platform_caps(self):
        self.institution.max_booking_duration_minutes = 241
        with self.assertRaises(ValidationError):
            self.institution.full_clean()

        self.campus.max_advance_booking_days = 61
        with self.assertRaises(ValidationError):
            self.campus.full_clean()

    def test_cross_institution_requester_and_resource_are_rejected(self):
        booking = self.make_booking(requester_membership=self.other_membership)

        with self.assertRaises(ValidationError) as raised:
            booking.clean()

        self.assertIn('requester_membership', raised.exception.message_dict)

    def test_non_active_membership_or_institution_is_rejected(self):
        self.membership.status = InstitutionMembership.Status.SUSPENDED
        self.membership.save(update_fields=['status'])

        with self.assertRaises(ValidationError) as raised:
            self.make_booking().clean()
        self.assertIn('requester_membership', raised.exception.message_dict)

        self.membership.status = InstitutionMembership.Status.ACTIVE
        self.membership.save(update_fields=['status'])
        self.institution.status = Institution.Status.SUSPENDED
        self.institution.save(update_fields=['status'])

        with self.assertRaises(ValidationError) as raised:
            self.make_booking().clean()
        self.assertIn('requester_membership', raised.exception.message_dict)


@skipUnless(
    connection.vendor == 'postgresql',
    'PostgreSQL exclusion-constraint behavior requires PostgreSQL.',
)
class BookingPostgreSQLConstraintTests(BookingFixturesMixin, TestCase):
    def test_overlapping_approved_bookings_for_same_resource_are_rejected(self):
        start_at = timezone.now() + timedelta(hours=1)
        self.make_booking(
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=Booking.Status.APPROVED,
        ).save()
        conflicting = self.make_booking(
            start_at=start_at + timedelta(minutes=30),
            end_at=start_at + timedelta(hours=2),
            status=Booking.Status.APPROVED,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                conflicting.save()

    def test_adjacent_approved_bookings_are_accepted(self):
        start_at = timezone.now() + timedelta(hours=1)
        self.make_booking(
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=Booking.Status.APPROVED,
        ).save()
        self.make_booking(
            start_at=start_at + timedelta(hours=1),
            end_at=start_at + timedelta(hours=2),
            status=Booking.Status.APPROVED,
        ).save()
        self.assertEqual(Booking.objects.filter(status=Booking.Status.APPROVED).count(), 2)

    def test_pending_bookings_do_not_block_approved_or_each_other(self):
        start_at = timezone.now() + timedelta(hours=1)
        for status in (
            Booking.Status.PENDING,
            Booking.Status.PENDING,
            Booking.Status.APPROVED,
        ):
            self.make_booking(
                start_at=start_at,
                end_at=start_at + timedelta(hours=1),
                status=status,
            ).save()
        self.assertEqual(Booking.objects.count(), 3)

    def test_different_resources_can_have_overlapping_approved_bookings(self):
        start_at = timezone.now() + timedelta(hours=1)
        self.make_booking(
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=Booking.Status.APPROVED,
        ).save()
        self.make_booking(
            resource=self.other_resource,
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=Booking.Status.APPROVED,
        ).save()
        self.assertEqual(Booking.objects.filter(status=Booking.Status.APPROVED).count(), 2)

    def test_cancelled_booking_does_not_block_approved_booking(self):
        start_at = timezone.now() + timedelta(hours=1)
        self.make_booking(
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=Booking.Status.CANCELLED,
        ).save()
        self.make_booking(
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=Booking.Status.APPROVED,
        ).save()
        self.assertEqual(Booking.objects.count(), 2)
