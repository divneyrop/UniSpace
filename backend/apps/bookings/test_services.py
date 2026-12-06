from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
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

from .availability import assert_resource_available
from .exceptions import (
    BookingConflict,
    BookingPermissionDenied,
    BookingStateError,
    BookingValidationError,
)
from .models import (
    Booking,
    BookingAmendment,
    BookingEvent,
    MaintenanceRecord,
)
from .maintenance_services import (
    complete_maintenance,
    create_maintenance,
)
from .services import (
    approve_amendment,
    approve_booking,
    cancel_booking,
    create_booking,
    edit_pending_booking,
    reject_amendment,
    reject_booking,
    request_amendment,
)
from .tests import BookingFixturesMixin


class BookingServiceFixtureMixin(BookingFixturesMixin):
    def setUp(self):
        super().setUp()
        self.campus.timezone = 'America/New_York'
        self.campus.save(update_fields=['timezone'])

        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            'booking-admin@example.edu',
            'test-password',
        )
        self.manager = user_model.objects.create_user(
            'booking-manager@example.edu',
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
        self.second_resource = Resource.objects.create(
            building=self.building,
            resource_type=self.resource.resource_type,
            name='Room 102',
        )

    def interval(self, *, days=2):
        campus_timezone = ZoneInfo(self.campus.timezone)
        local_start = (timezone.now() + timedelta(days=days)).astimezone(
            campus_timezone
        )
        local_end = local_start + timedelta(hours=1)
        return local_start.isoformat(), local_end.isoformat()

    def create_pending(self, **overrides):
        start_at = overrides.pop('start_at', None)
        end_at = overrides.pop('end_at', None)
        if start_at is None or end_at is None:
            default_start, default_end = self.interval()
            if start_at is None:
                start_at = default_start
            if end_at is None:
                end_at = default_end
        values = {
            'actor': self.requester,
            'requester_membership_id': self.membership.pk,
            'resource_id': self.resource.pk,
            'start_at': start_at,
            'end_at': end_at,
            'purpose': 'Study group',
        }
        values.update(overrides)
        values['start_at'] = start_at
        values['end_at'] = end_at
        return create_booking(**values)

    def maintenance(self, start_at, end_at, *, status=None):
        campus_timezone = ZoneInfo(self.campus.timezone)
        record = create_maintenance(
            actor=self.admin,
            resource_id=self.resource.pk,
            start_at=start_at.astimezone(campus_timezone).isoformat(),
            end_at=end_at.astimezone(campus_timezone).isoformat(),
            issue='Scheduled inspection',
        )
        if status == MaintenanceRecord.Status.COMPLETED:
            return complete_maintenance(
                actor=self.admin,
                maintenance_id=record.pk,
                reason='Inspection complete',
            )
        if status not in (None, MaintenanceRecord.Status.SCHEDULED):
            raise ValueError(f'Unsupported maintenance fixture status: {status}')
        return record

    def approve(self, booking):
        return approve_booking(
            actor=self.admin,
            reviewer_membership_id=self.admin_membership.pk,
            booking_id=booking.pk,
        )


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BookingServiceTests(BookingServiceFixtureMixin, TestCase):
    def test_creation_normalizes_to_utc_and_records_creation_event(self):
        booking = self.create_pending()

        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.start_at.utcoffset(), timedelta(0))
        event = BookingEvent.objects.get(booking=booking)
        self.assertEqual(event.event_type, BookingEvent.Type.BOOKING_CREATED)
        self.assertEqual(event.actor, self.requester)
        self.assertIsNone(event.previous_state)
        self.assertEqual(event.new_state['status'], Booking.Status.PENDING)

    def test_unconfigured_campus_cannot_create_or_approve_bookings(self):
        start_at, end_at = self.interval()
        self.campus.timezone = None
        self.campus.save(update_fields=['timezone'])

        with self.assertRaises(BookingValidationError) as raised:
            self.create_pending(start_at=start_at, end_at=end_at)
        self.assertEqual(raised.exception.code, 'invalid_booking')
        self.assertEqual(Booking.objects.count(), 0)

        self.campus.timezone = 'America/New_York'
        self.campus.save(update_fields=['timezone'])
        booking = self.create_pending(start_at=start_at, end_at=end_at)
        self.campus.timezone = None
        self.campus.save(update_fields=['timezone'])

        with self.assertRaises(BookingValidationError):
            self.approve(booking)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(
            BookingEvent.objects.filter(
                booking=booking,
                event_type=BookingEvent.Type.BOOKING_APPROVED,
            ).count(),
            0,
        )

    def test_naive_mismatched_and_nonexistent_local_times_are_rejected(self):
        invalid_intervals = [
            ('2027-01-15T09:00:00', '2027-01-15T10:00:00'),
            ('2027-01-15T09:00:00-04:00', '2027-01-15T10:00:00-04:00'),
            ('2027-03-14T02:30:00-05:00', '2027-03-14T03:30:00-04:00'),
        ]
        for start_at, end_at in invalid_intervals:
            with self.subTest(start_at=start_at):
                with self.assertRaises(BookingValidationError):
                    self.create_pending(start_at=start_at, end_at=end_at)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(BookingEvent.objects.count(), 0)

    def test_creation_rejects_past_invalid_duration_and_empty_purpose(self):
        past_start = timezone.now() - timedelta(hours=2)
        past_end = past_start + timedelta(hours=1)
        with self.assertRaises(BookingValidationError):
            self.create_pending(
                start_at=past_start.astimezone(ZoneInfo(self.campus.timezone)).isoformat(),
                end_at=past_end.astimezone(ZoneInfo(self.campus.timezone)).isoformat(),
            )

        start_at, _ = self.interval()
        local_start = datetime.fromisoformat(start_at)
        long_end = (local_start + timedelta(hours=5)).isoformat()
        with self.assertRaises(BookingValidationError):
            self.create_pending(start_at=start_at, end_at=long_end)
        with self.assertRaises(BookingValidationError):
            self.create_pending(purpose='  ')
        self.assertEqual(Booking.objects.count(), 0)

    def test_pending_bookings_do_not_block_each_other_but_approval_does(self):
        start_at, end_at = self.interval()
        first = self.create_pending(start_at=start_at, end_at=end_at)
        second = self.create_pending(start_at=start_at, end_at=end_at)

        self.approve(first)
        with self.assertRaises(BookingConflict) as raised:
            self.approve(second)

        self.assertEqual(raised.exception.code, 'booking_conflict')
        second.refresh_from_db()
        self.assertEqual(second.status, Booking.Status.PENDING)
        self.assertEqual(
            BookingEvent.objects.filter(
                booking=second,
                event_type=BookingEvent.Type.BOOKING_APPROVED,
            ).count(),
            0,
        )

    def test_create_and_approval_reject_blocking_maintenance(self):
        start_at, end_at = self.interval()
        pending = self.create_pending(start_at=start_at, end_at=end_at)
        self.maintenance(pending.start_at, pending.end_at)

        with self.assertRaises(BookingConflict):
            self.approve(pending)
        with self.assertRaises(BookingConflict):
            self.create_pending(start_at=start_at, end_at=end_at)

        pending.refresh_from_db()
        self.assertEqual(pending.status, Booking.Status.PENDING)
        self.assertEqual(
            BookingEvent.objects.filter(booking=pending).count(),
            1,
        )

    def test_completed_maintenance_does_not_block_booking(self):
        start_at, end_at = self.interval()
        pending = self.create_pending(start_at=start_at, end_at=end_at)
        self.maintenance(
            pending.start_at,
            pending.end_at,
            status=MaintenanceRecord.Status.COMPLETED,
        )

        approved = self.approve(pending)

        self.assertEqual(approved.status, Booking.Status.APPROVED)

    def test_requester_cannot_approve_and_unassigned_manager_cannot_review(self):
        pending = self.create_pending()
        with self.assertRaises(BookingPermissionDenied):
            approve_booking(
                actor=self.requester,
                reviewer_membership_id=self.membership.pk,
                booking_id=pending.pk,
            )

        unassigned = get_user_model().objects.create_user(
            'unassigned-manager@example.edu',
            'test-password',
        )
        unassigned_membership = InstitutionMembership.objects.create(
            user=unassigned,
            institution=self.institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        with self.assertRaises(BookingPermissionDenied):
            approve_booking(
                actor=unassigned,
                reviewer_membership_id=unassigned_membership.pk,
                booking_id=pending.pk,
            )

    def test_assigned_campus_manager_can_approve(self):
        pending = self.create_pending()

        approved = approve_booking(
            actor=self.manager,
            reviewer_membership_id=self.manager_membership.pk,
            booking_id=pending.pk,
        )

        self.assertEqual(approved.status, Booking.Status.APPROVED)
        self.assertEqual(approved.reviewed_by, self.manager)

    def test_rejection_requires_reason_and_records_immutable_history(self):
        pending = self.create_pending()
        with self.assertRaises(BookingValidationError):
            reject_booking(
                actor=self.admin,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=pending.pk,
                reason=' ',
            )

        rejected = reject_booking(
            actor=self.admin,
            reviewer_membership_id=self.admin_membership.pk,
            booking_id=pending.pk,
            reason='Resource unavailable',
        )

        self.assertEqual(rejected.status, Booking.Status.REJECTED)
        self.assertEqual(rejected.review_note, 'Resource unavailable')
        event = BookingEvent.objects.get(
            booking=pending,
            event_type=BookingEvent.Type.BOOKING_REJECTED,
        )
        self.assertEqual(event.reason, 'Resource unavailable')
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()
        with self.assertRaises(ValidationError):
            BookingEvent.objects.filter(pk=event.pk).update(reason='changed')

    def test_pending_edit_is_requester_only_revalidated_and_audited(self):
        pending = self.create_pending()
        new_start, new_end = self.interval(days=3)

        with self.assertRaises(BookingPermissionDenied):
            edit_pending_booking(
                actor=self.other_requester,
                booking_id=pending.pk,
                purpose='Not my booking',
            )
        edited = edit_pending_booking(
            actor=self.requester,
            booking_id=pending.pk,
            start_at=new_start,
            end_at=new_end,
            purpose='Updated study group',
        )

        self.assertEqual(edited.status, Booking.Status.PENDING)
        self.assertEqual(edited.purpose, 'Updated study group')
        event = BookingEvent.objects.get(
            booking=pending,
            event_type=BookingEvent.Type.BOOKING_EDITED,
        )
        self.assertIn('purpose', event.changes)
        self.assertEqual(event.changes['purpose']['old'], 'Study group')

    def test_pending_edit_cannot_change_status_or_edit_approved_booking(self):
        pending = self.create_pending()
        with self.assertRaises(TypeError):
            edit_pending_booking(
                actor=self.requester,
                booking_id=pending.pk,
                status=Booking.Status.APPROVED,
            )
        approved = self.approve(pending)
        with self.assertRaises(BookingStateError):
            edit_pending_booking(
                actor=self.requester,
                booking_id=approved.pk,
                purpose='Late change',
            )

    def test_requester_cancellation_requires_reason_and_removes_booking_block(self):
        pending = self.create_pending()
        approved = self.approve(pending)
        with self.assertRaises(BookingValidationError):
            cancel_booking(
                actor=self.requester,
                booking_id=approved.pk,
                reason=' ',
            )

        cancelled = cancel_booking(
            actor=self.requester,
            booking_id=approved.pk,
            reason='Plans changed',
        )
        self.assertEqual(cancelled.status, Booking.Status.CANCELLED)
        self.assertEqual(
            BookingEvent.objects.get(
                booking=approved,
                event_type=BookingEvent.Type.BOOKING_CANCELLED,
            ).reason,
            'Plans changed',
        )
        next_booking = self.create_pending(
            start_at=approved.start_at.astimezone(
                ZoneInfo(self.campus.timezone)
            ).isoformat(),
            end_at=approved.end_at.astimezone(
                ZoneInfo(self.campus.timezone)
            ).isoformat(),
        )
        self.assertEqual(next_booking.status, Booking.Status.PENDING)

    def test_cancellation_at_or_after_start_is_rejected(self):
        booking = self.make_booking(
            start_at=timezone.now() - timedelta(hours=1),
            end_at=timezone.now() + timedelta(hours=1),
        )
        booking.save()

        with self.assertRaises(BookingStateError):
            cancel_booking(
                actor=self.requester,
                booking_id=booking.pk,
                reason='Too late',
            )

    def test_amendment_keeps_original_interval_until_approved(self):
        original = self.approve(self.create_pending())
        proposed_start, proposed_end = self.interval(days=5)
        amendment = request_amendment(
            actor=self.requester,
            booking_id=original.pk,
            resource_id=self.second_resource.pk,
            start_at=proposed_start,
            end_at=proposed_end,
            purpose='Moved study group',
        )
        original.refresh_from_db()

        self.assertEqual(amendment.status, BookingAmendment.Status.PENDING)
        self.assertEqual(original.resource_id, self.resource.pk)
        self.assertEqual(original.purpose, 'Study group')
        with self.assertRaises(BookingPermissionDenied):
            approve_amendment(
                actor=self.requester,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=original.pk,
                amendment_id=amendment.pk,
            )

        approved_amendment = approve_amendment(
            actor=self.admin,
            reviewer_membership_id=self.admin_membership.pk,
            booking_id=original.pk,
            amendment_id=amendment.pk,
        )
        original.refresh_from_db()
        self.assertEqual(
            approved_amendment.status,
            BookingAmendment.Status.APPROVED,
        )
        self.assertEqual(original.status, Booking.Status.APPROVED)
        self.assertEqual(original.resource_id, self.second_resource.pk)
        self.assertEqual(original.purpose, 'Moved study group')
        self.assertTrue(
            BookingEvent.objects.filter(
                booking=original,
                event_type=BookingEvent.Type.AMENDMENT_APPROVED,
            ).exists()
        )

    def test_amendment_rejection_requires_reason_and_preserves_original(self):
        original = self.approve(self.create_pending())
        proposed_start, proposed_end = self.interval(days=5)
        amendment = request_amendment(
            actor=self.requester,
            booking_id=original.pk,
            start_at=proposed_start,
            end_at=proposed_end,
        )
        original_state = (
            original.resource_id,
            original.start_at,
            original.end_at,
        )
        with self.assertRaises(BookingValidationError):
            reject_amendment(
                actor=self.admin,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=original.pk,
                amendment_id=amendment.pk,
                reason=' ',
            )
        rejected = reject_amendment(
            actor=self.admin,
            reviewer_membership_id=self.admin_membership.pk,
            booking_id=original.pk,
            amendment_id=amendment.pk,
            reason='Cannot accommodate the change',
        )
        original.refresh_from_db()

        self.assertEqual(rejected.status, BookingAmendment.Status.REJECTED)
        self.assertEqual(
            (original.resource_id, original.start_at, original.end_at),
            original_state,
        )
        self.assertTrue(
            BookingEvent.objects.filter(
                booking=original,
                event_type=BookingEvent.Type.AMENDMENT_REJECTED,
                reason='Cannot accommodate the change',
            ).exists()
        )

    def test_stale_amendment_cannot_overwrite_a_newer_approved_change(self):
        original = self.approve(self.create_pending())
        first_interval = self.interval(days=4)
        second_interval = self.interval(days=6)
        first = request_amendment(
            actor=self.requester,
            booking_id=original.pk,
            start_at=first_interval[0],
            end_at=first_interval[1],
        )
        stale = request_amendment(
            actor=self.requester,
            booking_id=original.pk,
            start_at=second_interval[0],
            end_at=second_interval[1],
        )
        approve_amendment(
            actor=self.admin,
            reviewer_membership_id=self.admin_membership.pk,
            booking_id=original.pk,
            amendment_id=first.pk,
        )

        with self.assertRaises(BookingStateError):
            approve_amendment(
                actor=self.admin,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=original.pk,
                amendment_id=stale.pk,
            )
        stale.refresh_from_db()
        self.assertEqual(stale.status, BookingAmendment.Status.PENDING)

    def test_failed_event_write_rolls_back_booking_creation(self):
        with patch(
            'apps.bookings.services._record_event',
            side_effect=RuntimeError('event store unavailable'),
        ):
            with self.assertRaisesRegex(RuntimeError, 'event store unavailable'):
                self.create_pending()

        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(BookingEvent.objects.count(), 0)

@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AvailabilityTransactionContractTests(
    BookingServiceFixtureMixin,
    TransactionTestCase,
):
    def test_availability_service_requires_atomic_resource_lock(self):
        start_at, end_at = self.interval()
        start = datetime.fromisoformat(start_at)
        end = datetime.fromisoformat(end_at)

        with self.assertRaises(RuntimeError):
            assert_resource_available(self.resource.pk, start, end)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
@skipUnless(
    connection.vendor == 'postgresql',
    'Concurrent Resource-row locking must be verified on PostgreSQL.',
)
class BookingApprovalConcurrencyTests(
    BookingServiceFixtureMixin,
    TransactionTestCase,
):
    def test_only_one_concurrent_overlapping_approval_succeeds(self):
        start_at, end_at = self.interval()
        first = self.create_pending(start_at=start_at, end_at=end_at)
        second = self.create_pending(start_at=start_at, end_at=end_at)
        barrier = Barrier(2)

        def approve_in_thread(booking_id):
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
                        booking_id=booking_id,
                    )
                    return 'approved'
                except BookingConflict:
                    return 'conflict'
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    approve_in_thread,
                    (first.pk, second.pk),
                )
            )

        self.assertCountEqual(results, ['approved', 'conflict'])
        statuses = dict(Booking.objects.values_list('id', 'status'))
        self.assertEqual(
            sorted(statuses.values()),
            sorted([Booking.Status.APPROVED, Booking.Status.PENDING]),
        )
        self.assertEqual(
            BookingEvent.objects.filter(
                event_type=BookingEvent.Type.BOOKING_APPROVED
            ).count(),
            1,
        )
