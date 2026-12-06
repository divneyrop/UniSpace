from datetime import timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import approve_booking, create_booking
from apps.institutions.invitations import create_invitation
from apps.institutions.models import (
    Building,
    Campus,
    Institution,
    InstitutionMembership,
)
from apps.resources.models import Resource, ResourceType

from .models import EmailDelivery, Notification


@override_settings(
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    DEFAULT_FROM_EMAIL='UniSpace <no-reply@example.test>',
    FRONTEND_BASE_URL='https://app.example.test',
)
class EmailDeliveryTests(TestCase):
    def setUp(self):
        mail.outbox = []
        user_model = get_user_model()
        self.institution = Institution.objects.create(
            name='Email University',
            status=Institution.Status.ACTIVE,
        )
        self.campus = Campus.objects.create(
            institution=self.institution,
            name='Main Campus',
            timezone='Africa/Nairobi',
        )
        building = Building.objects.create(campus=self.campus, name='Block A')
        resource_type = ResourceType.objects.create(name='Lecture Hall')
        self.resource = Resource.objects.create(
            building=building,
            resource_type=resource_type,
            name='Hall A',
        )
        self.admin_user = user_model.objects.create_user(
            'admin@example.edu', 'test-password'
        )
        self.student_user = user_model.objects.create_user(
            'student@example.edu', 'test-password'
        )
        self.admin_membership = InstitutionMembership.objects.create(
            user=self.admin_user,
            institution=self.institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.student_membership = InstitutionMembership.objects.create(
            user=self.student_user,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.campus_timezone = ZoneInfo('Africa/Nairobi')
        self.starts_at = (timezone.now() + timedelta(days=10)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        self.ends_at = self.starts_at + timedelta(hours=1)

    def _create_booking(self):
        with self.captureOnCommitCallbacks(execute=True):
            return create_booking(
                actor=self.student_user,
                requester_membership_id=self.student_membership.pk,
                resource_id=self.resource.pk,
                start_at=timezone.localtime(
                    self.starts_at, self.campus_timezone
                ).isoformat(),
                end_at=timezone.localtime(
                    self.ends_at, self.campus_timezone
                ).isoformat(),
                purpose='Guest lecture',
            )

    def _approve(self, booking):
        with self.captureOnCommitCallbacks(execute=True):
            return approve_booking(
                actor=self.admin_user,
                reviewer_membership_id=self.admin_membership.pk,
                booking_id=booking.pk,
            )

    def test_approval_delivers_one_email_to_the_requester(self):
        booking = self._create_booking()
        self._approve(booking)

        deliveries = EmailDelivery.objects.filter(
            recipient=self.student_user.email,
        )
        self.assertEqual(deliveries.count(), 1)
        delivery = deliveries.get()
        self.assertEqual(delivery.status, EmailDelivery.Status.SENT)
        self.assertEqual(delivery.attempts, 1)
        self.assertIsNotNone(delivery.sent_at)
        self.assertIn('Hall A', delivery.body)
        self.assertIn('Main Campus', delivery.body)
        self.assertIn('Africa/Nairobi', delivery.body)
        self.assertIn('https://app.example.test/', delivery.body)
        self.assertNotIn('password', delivery.body.lower())
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(
            {message.to[0] for message in mail.outbox},
            {self.admin_user.email, self.student_user.email},
        )

    def test_send_failure_marks_delivery_failed_and_keeps_booking_approved(self):
        booking = self._create_booking()
        with mock.patch(
            'apps.notifications.email.EmailMultiAlternatives.send',
            side_effect=Exception('SMTP is unavailable'),
        ):
            booking = self._approve(booking)

        delivery = EmailDelivery.objects.get(
            notification__user=self.student_user,
            notification__type=Notification.Type.BOOKING_APPROVED,
        )
        booking.refresh_from_db()
        self.assertEqual(delivery.status, EmailDelivery.Status.FAILED)
        self.assertEqual(delivery.attempts, 1)
        self.assertIn('SMTP is unavailable', delivery.last_error)
        self.assertEqual(booking.status, Booking.Status.APPROVED)
        self.assertTrue(
            Notification.objects.filter(
                user=self.student_user,
                type=Notification.Type.BOOKING_APPROVED,
            ).exists()
        )

    def test_command_sends_pending_retries_failed_and_skips_sent(self):
        booking = self._create_booking()
        self._approve(booking)
        EmailDelivery.objects.update(status=EmailDelivery.Status.SENT, attempts=1)
        requester_delivery = EmailDelivery.objects.get(
            recipient=self.student_user.email,
        )
        requester_delivery.status = EmailDelivery.Status.FAILED
        requester_delivery.last_error = 'Temporary failure'
        requester_delivery.save(update_fields=['status', 'last_error'])
        admin_delivery = EmailDelivery.objects.get(
            recipient=self.admin_user.email,
        )
        admin_delivery.status = EmailDelivery.Status.PENDING
        admin_delivery.save(update_fields=['status'])
        mail.outbox = []

        call_command('send_pending_emails', limit=5)
        first_run = len(mail.outbox)
        call_command('send_pending_emails', limit=5)

        self.assertEqual(first_run, 2)
        self.assertEqual(len(mail.outbox), 2)
        for delivery in (requester_delivery, admin_delivery):
            delivery.refresh_from_db()
            self.assertEqual(delivery.status, EmailDelivery.Status.SENT)
        self.assertEqual(
            EmailDelivery.objects.filter(
                status=EmailDelivery.Status.FAILED,
            ).count(),
            0,
        )

    def test_command_respects_the_limit(self):
        booking = self._create_booking()
        self._approve(booking)
        EmailDelivery.objects.update(
            status=EmailDelivery.Status.PENDING,
            sent_at=None,
        )
        mail.outbox = []

        call_command('send_pending_emails', limit=1)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            EmailDelivery.objects.filter(
                status=EmailDelivery.Status.PENDING,
            ).count(),
            1,
        )

    def test_rolled_back_booking_creates_no_notification_or_delivery(self):
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    create_booking(
                        actor=self.student_user,
                        requester_membership_id=self.student_membership.pk,
                        resource_id=self.resource.pk,
                        start_at=timezone.localtime(
                            self.starts_at, self.campus_timezone
                        ).isoformat(),
                        end_at=timezone.localtime(
                            self.ends_at, self.campus_timezone
                        ).isoformat(),
                        purpose='Guest lecture',
                    )
                    raise RuntimeError('rollback')

        self.assertFalse(Notification.objects.exists())
        self.assertFalse(EmailDelivery.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_invitation_email_is_sent_after_commit_with_invite_link(self):
        with self.captureOnCommitCallbacks(execute=True):
            create_invitation(
                membership=self.admin_membership,
                email='Invitee@Example.edu',
                role=InstitutionMembership.Role.STUDENT,
                campuses=[],
            )

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ['invitee@example.edu'])
        self.assertIn('Invitation to join Email University', message.subject)
        self.assertIn('https://app.example.test/#invite=', message.body)
        self.assertFalse(EmailDelivery.objects.exists())
