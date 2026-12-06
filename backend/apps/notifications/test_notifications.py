from datetime import timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings.exceptions import BookingConflict
from apps.bookings.models import Booking, BookingEvent, BookingAmendment
from apps.bookings.services import (
    approve_booking,
    cancel_booking,
    create_booking,
    reject_amendment,
    reject_booking,
    request_amendment,
)
from apps.institutions.models import (
    Building,
    Campus,
    Institution,
    InstitutionMembership,
    MembershipCampus,
)
from apps.resources.models import Resource, ResourceType

from .models import EmailDelivery, Notification
from .services import notify_booking_event


@override_settings(
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class BookingNotificationTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.institution = Institution.objects.create(
            name='Notification University',
            status=Institution.Status.ACTIVE,
        )
        self.other_institution = Institution.objects.create(
            name='Other University',
            status=Institution.Status.ACTIVE,
        )
        self.campus = Campus.objects.create(
            institution=self.institution,
            name='Main Campus',
            timezone='Africa/Nairobi',
        )
        self.other_campus = Campus.objects.create(
            institution=self.institution,
            name='Annex Campus',
            timezone='Africa/Nairobi',
        )
        self.building = Building.objects.create(
            campus=self.campus,
            name='Science Block',
        )
        self.other_building = Building.objects.create(
            campus=self.other_campus,
            name='Annex Block',
        )
        resource_type = ResourceType.objects.create(name='Lecture Hall')
        self.resource = Resource.objects.create(
            building=self.building,
            resource_type=resource_type,
            name='Hall A',
        )
        self.other_resource = Resource.objects.create(
            building=self.other_building,
            resource_type=resource_type,
            name='Annex Hall',
        )

        self.admin_user = user_model.objects.create_user(
            'admin@example.edu', 'test-password'
        )
        self.manager_user = user_model.objects.create_user(
            'manager@example.edu', 'test-password'
        )
        self.other_manager_user = user_model.objects.create_user(
            'annex.manager@example.edu', 'test-password'
        )
        self.student_user = user_model.objects.create_user(
            'student@example.edu', 'test-password'
        )
        self.outsider = user_model.objects.create_user(
            'outsider@example.edu', 'test-password'
        )

        self.admin_membership = InstitutionMembership.objects.create(
            user=self.admin_user,
            institution=self.institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.manager_membership = InstitutionMembership.objects.create(
            user=self.manager_user,
            institution=self.institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.other_manager_membership = InstitutionMembership.objects.create(
            user=self.other_manager_user,
            institution=self.institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.student_membership = InstitutionMembership.objects.create(
            user=self.student_user,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        InstitutionMembership.objects.create(
            user=self.outsider,
            institution=self.other_institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        MembershipCampus.objects.create(
            membership=self.manager_membership,
            campus=self.campus,
        )
        MembershipCampus.objects.create(
            membership=self.other_manager_membership,
            campus=self.other_campus,
        )
        self.starts_at = (timezone.now() + timedelta(days=10)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        self.ends_at = self.starts_at + timedelta(hours=1)
        self.campus_timezone = ZoneInfo('Africa/Nairobi')
        self.client = APIClient()

    def _iso(self, value):
        return timezone.localtime(value, self.campus_timezone).isoformat()

    def _create_booking(self, resource=None, membership=None, actor=None):
        membership = membership or self.student_membership
        with self.captureOnCommitCallbacks(execute=True):
            return create_booking(
                actor=actor or membership.user,
                requester_membership_id=membership.pk,
                resource_id=(resource or self.resource).pk,
                start_at=self._iso(self.starts_at),
                end_at=self._iso(self.ends_at),
                purpose='Guest lecture',
            )

    def _notifications_for(self, user):
        return Notification.objects.filter(user=user)

    def test_booking_creation_notifies_assigned_reviewers_only(self):
        booking = self._create_booking()

        reviewer_notifications = self._notifications_for(self.admin_user)
        manager_notifications = self._notifications_for(self.manager_user)
        self.assertEqual(reviewer_notifications.count(), 1)
        self.assertEqual(manager_notifications.count(), 1)
        self.assertEqual(
            reviewer_notifications.get().type,
            Notification.Type.BOOKING_SUBMITTED,
        )
        self.assertEqual(reviewer_notifications.get().target_id, booking.pk)
        self.assertEqual(self._notifications_for(self.student_user).count(), 0)
        self.assertEqual(self._notifications_for(self.other_manager_user).count(), 0)
        self.assertEqual(
            Notification.objects.filter(user=self.outsider).count(),
            0,
        )

    def test_campus_manager_only_receives_notifications_for_assigned_campus(self):
        self._create_booking(resource=self.other_resource)

        self.assertEqual(self._notifications_for(self.admin_user).count(), 1)
        self.assertEqual(self._notifications_for(self.manager_user).count(), 0)
        self.assertEqual(
            self._notifications_for(self.other_manager_user).count(),
            1,
        )

    def test_approval_notifies_requester_with_campus_local_interval(self):
        booking = self._create_booking()
        with self.captureOnCommitCallbacks(execute=True):
            approve_booking(
                actor=self.admin_user,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=booking.pk,
            )

        notification = self._notifications_for(self.student_user).get()
        self.assertEqual(notification.type, Notification.Type.BOOKING_APPROVED)
        self.assertIn('Hall A', notification.message)
        self.assertIn('Main Campus', notification.message)
        self.assertIn('12:00', notification.message)
        self.assertIn('Africa/Nairobi', notification.message)
        self.assertNotIn('Reason:', notification.message)

    def test_rejection_notifies_requester_with_reason(self):
        booking = self._create_booking()
        with self.captureOnCommitCallbacks(execute=True):
            reject_booking(
                actor=self.admin_user,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=booking.pk,
                reason='Room is reserved for exams.',
            )

        notification = self._notifications_for(self.student_user).get()
        self.assertEqual(notification.type, Notification.Type.BOOKING_REJECTED)
        self.assertIn('Room is reserved for exams.', notification.message)

    def test_cancellation_notifies_requester_once(self):
        booking = self._create_booking()
        with self.captureOnCommitCallbacks(execute=True):
            cancel_booking(
                actor=self.student_user,
                booking_id=booking.pk,
                reason='Schedule changed.',
            )

        notifications = self._notifications_for(self.student_user)
        self.assertEqual(notifications.count(), 1)
        self.assertEqual(
            notifications.get().type,
            Notification.Type.BOOKING_CANCELLED,
        )

    def test_amendment_decisions_notify_reviewers_then_requester(self):
        booking = self._create_booking()
        with self.captureOnCommitCallbacks(execute=True):
            approve_booking(
                actor=self.admin_user,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=booking.pk,
            )
        EmailDelivery.objects.all().delete()
        Notification.objects.all().delete()

        with self.captureOnCommitCallbacks(execute=True):
            amendment = request_amendment(
                actor=self.student_user,
                booking_id=booking.pk,
                end_at=self._iso(self.ends_at + timedelta(hours=1)),
            )
        self.assertTrue(
            self._notifications_for(self.manager_user)
            .filter(type=Notification.Type.AMENDMENT_REQUESTED)
            .exists()
        )
        self.assertEqual(
            self._notifications_for(self.student_user).count(),
            0,
        )

        with self.captureOnCommitCallbacks(execute=True):
            reject_amendment(
                actor=self.admin_user,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=booking.pk,
                amendment_id=amendment.pk,
                reason='The room is needed afterwards.',
            )
        notification = self._notifications_for(self.student_user).get()
        self.assertEqual(
            notification.type,
            Notification.Type.AMENDMENT_REJECTED,
        )
        self.assertIn('The room is needed afterwards.', notification.message)

    def test_replaying_an_event_does_not_duplicate_notifications(self):
        booking = self._create_booking()
        event = BookingEvent.objects.get(
            booking=booking,
            event_type=BookingEvent.Type.BOOKING_CREATED,
        )
        before = Notification.objects.count()

        notify_booking_event(event.pk)
        notify_booking_event(event.pk)

        self.assertEqual(Notification.objects.count(), before)
        self.assertEqual(
            Notification.objects.filter(source_event=event).count(),
            2,
        )

    def test_conflicting_approval_creates_no_notification(self):
        second = self._create_booking()
        first = self._create_booking()
        with self.captureOnCommitCallbacks(execute=True):
            approve_booking(
                actor=self.admin_user,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=first.pk,
            )
        with self.assertRaises(BookingConflict):
            with self.captureOnCommitCallbacks(execute=True):
                approve_booking(
                    actor=self.admin_user,
                    reviewer_membership_id=self.admin_membership.pk,
                    booking_id=second.pk,
                )

        second.refresh_from_db()
        self.assertEqual(second.status, Booking.Status.PENDING)
        self.assertFalse(
            Notification.objects.filter(
                target_id=second.pk,
                type=Notification.Type.BOOKING_APPROVED,
            ).exists()
        )

    def test_suspended_reviewer_and_actor_receive_no_notification(self):
        self.manager_membership.status = InstitutionMembership.Status.SUSPENDED
        self.manager_membership.save(update_fields=['status'])

        self._create_booking()

        self.assertEqual(self._notifications_for(self.manager_user).count(), 0)
        self.assertEqual(self._notifications_for(self.admin_user).count(), 1)

        self._create_booking(
            membership=self.admin_membership,
            actor=self.admin_user,
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.admin_user,
                type=Notification.Type.BOOKING_SUBMITTED,
            ).count(),
            1,
        )


@override_settings(
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class NotificationApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.institution = Institution.objects.create(
            name='Notification University',
            status=Institution.Status.ACTIVE,
        )
        self.user = get_user_model().objects.create_user(
            'owner@example.edu', 'test-password'
        )
        self.other_user = get_user_model().objects.create_user(
            'other@example.edu', 'test-password'
        )
        self.first = Notification.objects.create(
            user=self.user,
            institution=self.institution,
            type=Notification.Type.BOOKING_APPROVED,
            message='Booking approved: Hall A.',
        )
        self.second = Notification.objects.create(
            user=self.user,
            institution=self.institution,
            type=Notification.Type.BOOKING_REJECTED,
            message='Booking rejected: Hall A.',
            is_read=True,
        )
        Notification.objects.filter(pk=self.second.pk).update(
            created_at=timezone.now() - timedelta(minutes=5)
        )
        Notification.objects.create(
            user=self.other_user,
            institution=self.institution,
            type=Notification.Type.BOOKING_APPROVED,
            message='Booking approved: Hall B.',
        )

    def test_list_is_own_only_and_filters_by_read_state_and_type(self):
        self.client.force_authenticate(self.user)
        listing = self.client.get('/api/v1/notifications/')
        unread = self.client.get('/api/v1/notifications/', {'is_read': 'false'})
        rejected = self.client.get(
            '/api/v1/notifications/',
            {'type': Notification.Type.BOOKING_REJECTED},
        )
        searched = self.client.get('/api/v1/notifications/', {'search': 'Hall A'})

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data['count'], 2)
        self.assertEqual([row['id'] for row in listing.data['results']], [
            str(self.first.id),
            str(self.second.id),
        ])
        self.assertEqual(unread.data['count'], 1)
        self.assertEqual(rejected.data['count'], 1)
        self.assertEqual(searched.data['count'], 2)

        self.client.force_authenticate(None)
        self.assertEqual(
            self.client.get('/api/v1/notifications/').status_code,
            401,
        )

    def test_read_endpoint_is_idempotent_and_owner_only(self):
        self.client.force_authenticate(self.other_user)
        forbidden = self.client.post(
            f'/api/v1/notifications/{self.first.pk}/read/'
        )
        self.assertEqual(forbidden.status_code, 404)

        self.client.force_authenticate(self.user)
        first_read = self.client.post(
            f'/api/v1/notifications/{self.first.pk}/read/'
        )
        second_read = self.client.post(
            f'/api/v1/notifications/{self.first.pk}/read/'
        )

        self.assertEqual(first_read.status_code, 200)
        self.assertEqual(second_read.status_code, 200)
        self.assertTrue(first_read.data['is_read'])
        self.first.refresh_from_db()
        self.assertIsNotNone(self.first.read_at)

    def test_read_all_and_unread_count_are_scoped_to_the_caller(self):
        self.client.force_authenticate(self.user)
        unread_count = self.client.get('/api/v1/notifications/unread-count/')
        read_all = self.client.post('/api/v1/notifications/read-all/')
        repeat = self.client.post('/api/v1/notifications/read-all/')
        after = self.client.get('/api/v1/notifications/unread-count/')

        self.assertEqual(unread_count.data, {'unread_count': 1})
        self.assertEqual(read_all.data, {'updated': 1})
        self.assertEqual(repeat.data, {'updated': 0})
        self.assertEqual(after.data, {'unread_count': 0})
        self.assertTrue(
            Notification.objects.filter(user=self.user, is_read=False).exists()
            is False
        )
        self.assertFalse(
            Notification.objects.get(user=self.other_user).is_read
        )
