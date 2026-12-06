from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone as datetime_timezone
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.institutions.models import (
    InstitutionMembership,
    MembershipCampus,
)
from apps.resources.models import Resource

from .exceptions import (
    BookingConflict,
    MaintenanceBookingConflict,
    MaintenanceConflict,
    MaintenancePermissionDenied,
    MaintenanceStateError,
    MaintenanceValidationError,
)
from .maintenance_services import (
    cancel_maintenance,
    complete_maintenance,
    create_maintenance,
    reschedule_maintenance,
    start_maintenance,
)
from .models import (
    Booking,
    MaintenanceEvent,
    MaintenanceRecord,
)
from .services import approve_booking, create_booking
from .tests import BookingFixturesMixin


class MaintenanceFixturesMixin(BookingFixturesMixin):
    def setUp(self):
        super().setUp()
        self.campus.timezone = 'America/New_York'
        self.campus.save(update_fields=['timezone'])

        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            'maintenance-admin@example.edu',
            'test-password',
        )
        self.manager = user_model.objects.create_user(
            'maintenance-manager@example.edu',
            'test-password',
        )
        self.admin_membership = InstitutionMembership.objects.create(
            user=self.admin,
            institution=self.institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.manager_membership = InstitutionMembership.objects.create(
            user=self.manager,
            institution=self.institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        MembershipCampus.objects.create(
            membership=self.manager_membership,
            campus=self.campus,
        )
        self.unassigned_campus = type(self.campus).objects.create(
            institution=self.institution,
            name='North Campus',
            timezone='America/New_York',
        )
        self.unassigned_building = type(self.building).objects.create(
            campus=self.unassigned_campus,
            name='Science Block',
        )
        self.unassigned_resource = Resource.objects.create(
            building=self.unassigned_building,
            resource_type=self.resource.resource_type,
            name='Lab 1',
        )

    def interval(self, *, days=2):
        campus_timezone = ZoneInfo(self.campus.timezone)
        local_start = (timezone.now() + timedelta(days=days)).astimezone(
            campus_timezone
        )
        local_end = local_start + timedelta(hours=1)
        return local_start.isoformat(), local_end.isoformat()

    def local_iso(self, value, campus=None):
        campus = campus or self.campus
        return value.astimezone(ZoneInfo(campus.timezone)).isoformat()

    def create_maintenance(self, *, resource=None, start_at=None, end_at=None):
        if start_at is None or end_at is None:
            default_start, default_end = self.interval()
            start_at = start_at or default_start
            end_at = end_at or default_end
        return create_maintenance(
            actor=self.admin,
            resource_id=(resource or self.resource).pk,
            start_at=start_at,
            end_at=end_at,
            issue='Electrical inspection',
        )

    def create_pending_booking(self, start_at, end_at):
        return create_booking(
            actor=self.requester,
            requester_membership_id=self.membership.pk,
            resource_id=self.resource.pk,
            start_at=start_at,
            end_at=end_at,
            purpose='Study group',
        )

    def approve(self, booking):
        return approve_booking(
            actor=self.admin,
            reviewer_membership_id=self.admin_membership.pk,
            booking_id=booking.pk,
        )


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MaintenanceServiceTests(MaintenanceFixturesMixin, TestCase):
    def test_create_validates_timezone_and_normalizes_to_utc(self):
        start_at, end_at = self.interval()

        record = self.create_maintenance(start_at=start_at, end_at=end_at)

        self.assertEqual(record.status, MaintenanceRecord.Status.SCHEDULED)
        self.assertEqual(record.start_at.utcoffset(), timedelta(0))
        event = MaintenanceEvent.objects.get(maintenance=record)
        self.assertEqual(
            event.event_type,
            MaintenanceEvent.Type.MAINTENANCE_CREATED,
        )
        self.assertIsNone(event.previous_state)
        self.assertEqual(event.new_state['status'], MaintenanceRecord.Status.SCHEDULED)

    def test_create_rejects_naive_mismatched_nonexistent_and_missing_timezone(self):
        invalid_intervals = [
            ('2027-01-15T09:00:00', '2027-01-15T10:00:00'),
            ('2027-01-15T09:00:00-04:00', '2027-01-15T10:00:00-04:00'),
            ('2027-03-14T02:30:00-05:00', '2027-03-14T03:30:00-04:00'),
        ]
        for start_at, end_at in invalid_intervals:
            with self.subTest(start_at=start_at):
                with self.assertRaises(MaintenanceValidationError):
                    self.create_maintenance(start_at=start_at, end_at=end_at)

        start_at, end_at = self.interval()
        self.campus.timezone = None
        self.campus.save(update_fields=['timezone'])
        with self.assertRaises(MaintenanceValidationError):
            self.create_maintenance(start_at=start_at, end_at=end_at)
        self.assertFalse(MaintenanceRecord.objects.exists())

    def test_create_rejects_invalid_interval_and_empty_description(self):
        start_at, end_at = self.interval()
        parsed_start = datetime.fromisoformat(start_at)
        with self.assertRaises(MaintenanceValidationError):
            self.create_maintenance(
                start_at=start_at,
                end_at=parsed_start.isoformat(),
            )
        with self.assertRaises(MaintenanceValidationError):
            create_maintenance(
                actor=self.admin,
                resource_id=self.resource.pk,
                start_at=start_at,
                end_at=end_at,
                issue=' ',
            )
        self.assertFalse(MaintenanceRecord.objects.exists())

    def test_institution_admin_and_assigned_campus_manager_can_schedule(self):
        start_at, end_at = self.interval()
        admin_record = self.create_maintenance(
            resource=self.unassigned_resource,
            start_at=start_at,
            end_at=end_at,
        )
        manager_record = create_maintenance(
            actor=self.manager,
            resource_id=self.resource.pk,
            start_at=start_at,
            end_at=end_at,
            issue='Room inspection',
        )

        self.assertEqual(admin_record.resource_id, self.unassigned_resource.pk)
        self.assertEqual(manager_record.created_by_id, self.manager.pk)
        with self.assertRaises(MaintenancePermissionDenied):
            create_maintenance(
                actor=self.manager,
                resource_id=self.unassigned_resource.pk,
                start_at=start_at,
                end_at=end_at,
                issue='Unauthorized campus',
            )
        with self.assertRaises(MaintenancePermissionDenied):
            create_maintenance(
                actor=self.requester,
                resource_id=self.resource.pk,
                start_at=start_at,
                end_at=end_at,
                issue='Student attempt',
            )

    def test_scheduled_can_complete_and_in_progress_can_cancel(self):
        complete_record = self.create_maintenance()
        completed = complete_maintenance(
            actor=self.admin,
            maintenance_id=complete_record.pk,
        )
        self.assertEqual(completed.status, MaintenanceRecord.Status.COMPLETED)

        cancel_start, cancel_end = self.interval(days=4)
        cancel_record = self.create_maintenance(
            start_at=cancel_start,
            end_at=cancel_end,
        )
        start_maintenance(
            actor=self.admin,
            maintenance_id=cancel_record.pk,
        )
        cancelled = cancel_maintenance(
            actor=self.admin,
            maintenance_id=cancel_record.pk,
        )
        self.assertEqual(cancelled.status, MaintenanceRecord.Status.CANCELLED)

    def test_platform_superuser_without_membership_has_no_tenant_bypass(self):
        platform_user = get_user_model().objects.create_superuser(
            'platform-maintenance@example.edu',
            'test-password',
        )
        start_at, end_at = self.interval()

        with self.assertRaises(MaintenancePermissionDenied):
            create_maintenance(
                actor=platform_user,
                resource_id=self.resource.pk,
                start_at=start_at,
                end_at=end_at,
                issue='Platform bypass attempt',
            )

    def test_unconfigured_timezone_blocks_rescheduling_and_transitions(self):
        record = self.create_maintenance()
        start_at, end_at = self.interval(days=3)
        self.campus.timezone = None
        self.campus.save(update_fields=['timezone'])

        with self.assertRaises(MaintenanceValidationError):
            reschedule_maintenance(
                actor=self.admin,
                maintenance_id=record.pk,
                start_at=start_at,
                end_at=end_at,
            )
        with self.assertRaises(MaintenanceValidationError):
            start_maintenance(actor=self.admin, maintenance_id=record.pk)

        record.refresh_from_db()
        self.assertEqual(record.status, MaintenanceRecord.Status.SCHEDULED)
        self.assertEqual(
            MaintenanceEvent.objects.filter(maintenance=record).count(),
            1,
        )

    def test_reschedule_rechecks_availability_and_records_both_intervals(self):
        record = self.create_maintenance()
        start_at, end_at = self.interval(days=3)
        old_interval = (record.start_at, record.end_at)

        moved = reschedule_maintenance(
            actor=self.admin,
            maintenance_id=record.pk,
            start_at=start_at,
            end_at=end_at,
            reason='Inspection moved',
        )

        self.assertEqual(moved.status, MaintenanceRecord.Status.SCHEDULED)
        self.assertNotEqual((moved.start_at, moved.end_at), old_interval)
        event = MaintenanceEvent.objects.get(
            maintenance=record,
            event_type=MaintenanceEvent.Type.MAINTENANCE_RESCHEDULED,
        )
        self.assertEqual(event.previous_state['start_at'], old_interval[0].isoformat())
        self.assertEqual(event.new_state['start_at'], moved.start_at.isoformat())
        self.assertEqual(event.reason, 'Inspection moved')

    def test_maintenance_cannot_overlap_approved_booking_or_be_rescheduled_into_it(self):
        start_at, end_at = self.interval()
        pending = self.create_pending_booking(start_at, end_at)
        approved = self.approve(pending)

        with self.assertRaises(MaintenanceBookingConflict) as raised:
            self.create_maintenance(start_at=start_at, end_at=end_at)
        self.assertEqual(raised.exception.code, 'maintenance_booking_conflict')
        self.assertEqual(approved.status, Booking.Status.APPROVED)
        self.assertFalse(MaintenanceRecord.objects.exists())

        later_start, later_end = self.interval(days=4)
        record = self.create_maintenance(
            start_at=later_start,
            end_at=later_end,
        )
        old_interval = (record.start_at, record.end_at)
        with self.assertRaises(MaintenanceBookingConflict):
            reschedule_maintenance(
                actor=self.admin,
                maintenance_id=record.pk,
                start_at=start_at,
                end_at=end_at,
            )
        record.refresh_from_db()
        self.assertEqual(
            (record.start_at, record.end_at),
            old_interval,
        )
        self.assertEqual(
            MaintenanceEvent.objects.filter(maintenance=record).count(),
            1,
        )

    def test_adjacent_booking_and_maintenance_intervals_are_allowed(self):
        start_at, end_at = self.interval()
        pending = self.create_pending_booking(start_at, end_at)
        approved = self.approve(pending)
        adjacent_start = self.local_iso(approved.end_at)
        adjacent_end = self.local_iso(approved.end_at + timedelta(hours=1))

        record = self.create_maintenance(
            start_at=adjacent_start,
            end_at=adjacent_end,
        )

        self.assertEqual(record.start_at, approved.end_at)

    def test_maintenance_conflicts_with_other_blocking_maintenance(self):
        start_at, end_at = self.interval()
        first = self.create_maintenance(start_at=start_at, end_at=end_at)

        with self.assertRaises(MaintenanceConflict) as raised:
            self.create_maintenance(start_at=start_at, end_at=end_at)
        self.assertEqual(raised.exception.code, 'maintenance_conflict')
        self.assertEqual(MaintenanceRecord.objects.count(), 1)

        later_start, later_end = self.interval(days=4)
        second = self.create_maintenance(
            start_at=later_start,
            end_at=later_end,
        )
        with self.assertRaises(MaintenanceConflict):
            reschedule_maintenance(
                actor=self.admin,
                maintenance_id=second.pk,
                start_at=start_at,
                end_at=end_at,
            )
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(
            first.start_at,
            datetime.fromisoformat(start_at).astimezone(datetime_timezone.utc),
        )
        self.assertEqual(
            second.start_at,
            datetime.fromisoformat(later_start).astimezone(datetime_timezone.utc),
        )

    def test_status_transitions_are_limited_and_nonblocking_after_completion_or_cancel(self):
        start_at, end_at = self.interval()
        completed = self.create_maintenance(start_at=start_at, end_at=end_at)
        started = start_maintenance(
            actor=self.admin,
            maintenance_id=completed.pk,
            reason='Work began',
        )
        self.assertEqual(started.status, MaintenanceRecord.Status.IN_PROGRESS)
        finished = complete_maintenance(
            actor=self.admin,
            maintenance_id=completed.pk,
            reason='Inspection finished',
        )
        self.assertEqual(finished.status, MaintenanceRecord.Status.COMPLETED)
        with self.assertRaises(MaintenanceStateError):
            start_maintenance(actor=self.admin, maintenance_id=completed.pk)

        pending = self.create_pending_booking(start_at, end_at)
        self.assertEqual(self.approve(pending).status, Booking.Status.APPROVED)

        cancel_start, cancel_end = self.interval(days=3)
        cancelled = self.create_maintenance(
            start_at=cancel_start,
            end_at=cancel_end,
        )
        cancelled = cancel_maintenance(
            actor=self.admin,
            maintenance_id=cancelled.pk,
            reason='Work no longer required',
        )
        self.assertEqual(cancelled.status, MaintenanceRecord.Status.CANCELLED)
        with self.assertRaises(MaintenanceStateError):
            reschedule_maintenance(
                actor=self.admin,
                maintenance_id=cancelled.pk,
                start_at=start_at,
                end_at=end_at,
            )

    def test_direct_maintenance_writes_cannot_bypass_service_lifecycle(self):
        record = self.create_maintenance()
        record.status = MaintenanceRecord.Status.COMPLETED
        with self.assertRaises(ValidationError):
            record.save()
        with self.assertRaises(ValidationError):
            MaintenanceRecord.objects.filter(pk=record.pk).update(
                status=MaintenanceRecord.Status.COMPLETED
            )
        with self.assertRaises(ValidationError):
            MaintenanceRecord.objects.filter(pk=record.pk).delete()
        event = MaintenanceEvent.objects.get(maintenance=record)
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()
        with self.assertRaises(ValidationError):
            MaintenanceEvent.objects.filter(pk=event.pk).update(reason='edited')
        with self.assertRaises(ValidationError):
            MaintenanceEvent.objects.filter(maintenance=record).delete()
        self.assertEqual(
            MaintenanceRecord.objects.get(pk=record.pk).status,
            MaintenanceRecord.Status.SCHEDULED,
        )

    def test_maintenance_can_complete_and_cancel_after_resource_deactivation(self):
        first_start, first_end = self.interval(days=2)
        second_start, second_end = self.interval(days=3)
        first = self.create_maintenance(start_at=first_start, end_at=first_end)
        second = self.create_maintenance(start_at=second_start, end_at=second_end)
        self.resource.status = Resource.Status.INACTIVE
        self.resource.save(update_fields=['status'])

        completed = complete_maintenance(
            actor=self.admin,
            maintenance_id=first.pk,
            reason='Finished after deactivation',
        )
        cancelled = cancel_maintenance(
            actor=self.admin,
            maintenance_id=second.pk,
            reason='Cancelled after deactivation',
        )

        self.assertEqual(completed.status, MaintenanceRecord.Status.COMPLETED)
        self.assertEqual(cancelled.status, MaintenanceRecord.Status.CANCELLED)

    def test_failed_event_write_rolls_back_create_and_transition(self):
        start_at, end_at = self.interval()
        with patch(
            'apps.bookings.maintenance_services._record_event',
            side_effect=RuntimeError('maintenance event store unavailable'),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                'maintenance event store unavailable',
            ):
                self.create_maintenance(start_at=start_at, end_at=end_at)
        self.assertFalse(MaintenanceRecord.objects.exists())

        record = self.create_maintenance(start_at=start_at, end_at=end_at)
        with patch(
            'apps.bookings.maintenance_services._record_event',
            side_effect=RuntimeError('maintenance event store unavailable'),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                'maintenance event store unavailable',
            ):
                start_maintenance(actor=self.admin, maintenance_id=record.pk)
        record.refresh_from_db()
        self.assertEqual(record.status, MaintenanceRecord.Status.SCHEDULED)
        self.assertEqual(
            MaintenanceEvent.objects.filter(maintenance=record).count(),
            1,
        )


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MaintenanceTransactionContractTests(MaintenanceFixturesMixin, TransactionTestCase):
    def test_maintenance_creation_requires_transactional_resource_lock(self):
        from .availability import lock_resources_for_availability

        with self.assertRaises(RuntimeError):
            lock_resources_for_availability([self.resource.pk])


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
@skipUnless(
    connection.vendor == 'postgresql',
    'Booking-versus-maintenance concurrency must be verified on PostgreSQL.',
)
class BookingMaintenanceConcurrencyTests(
    MaintenanceFixturesMixin,
    TransactionTestCase,
):
    def test_booking_approval_racing_maintenance_creation_has_one_winner(self):
        start_at, end_at = self.interval()
        pending = self.create_pending_booking(start_at, end_at)
        barrier = Barrier(2)

        def approve_in_thread():
            try:
                user = get_user_model().objects.get(pk=self.admin.pk)
                membership = InstitutionMembership.objects.get(
                    pk=self.admin_membership.pk
                )
                barrier.wait(timeout=10)
                try:
                    approve_booking(
                        actor=user,
                        reviewer_membership_id=membership.pk,
                        booking_id=pending.pk,
                    )
                    return 'booking_approved'
                except BookingConflict:
                    return 'maintenance_won'
            finally:
                connections.close_all()

        def schedule_in_thread():
            try:
                user = get_user_model().objects.get(pk=self.admin.pk)
                barrier.wait(timeout=10)
                try:
                    create_maintenance(
                        actor=user,
                        resource_id=self.resource.pk,
                        start_at=start_at,
                        end_at=end_at,
                        issue='Concurrent inspection',
                    )
                    return 'maintenance_created'
                except MaintenanceBookingConflict:
                    return 'booking_won'
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            approval_future = executor.submit(approve_in_thread)
            maintenance_future = executor.submit(schedule_in_thread)
            results = [
                approval_future.result(timeout=30),
                maintenance_future.result(timeout=30),
            ]

        self.assertIn(
            results,
            (
                ['booking_approved', 'booking_won'],
                ['maintenance_won', 'maintenance_created'],
            ),
        )
        pending.refresh_from_db()
        self.assertIn(
            pending.status,
            (Booking.Status.PENDING, Booking.Status.APPROVED),
        )
        blocking_maintenance = MaintenanceRecord.objects.filter(
            resource=self.resource,
            status__in=MaintenanceRecord.BLOCKING_STATUSES,
            start_at__lt=pending.end_at,
            end_at__gt=pending.start_at,
        ).count()
        approved_bookings = Booking.objects.filter(
            resource=self.resource,
            status=Booking.Status.APPROVED,
            start_at__lt=pending.end_at,
            end_at__gt=pending.start_at,
        ).count()
        self.assertLessEqual(blocking_maintenance + approved_bookings, 1)
