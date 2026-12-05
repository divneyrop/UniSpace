from datetime import datetime, timezone as datetime_timezone

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Booking, BookingEvent
from .services import create_booking
from .test_maintenance import MaintenanceFixturesMixin


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BookingAPITests(MaintenanceFixturesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()

    def authenticate(self, user=None, institution=None):
        self.client.force_authenticate(user or self.requester)
        return {
            'HTTP_X_INSTITUTION_ID': str(
                (institution or self.institution).pk
            )
        }

    def create_payload(self, *, days=2, **overrides):
        start_at, end_at = self.interval(days=days)
        return {
            'resource_id': str(self.resource.pk),
            'start_at': start_at,
            'end_at': end_at,
            'purpose': 'Study group',
            **overrides,
        }

    def create_through_api(self, *, user=None, payload=None):
        headers = self.authenticate(user)
        return self.client.post(
            reverse('booking-list'),
            payload or self.create_payload(),
            format='json',
            **headers,
        )

    def test_booking_create_edit_detail_and_protected_fields(self):
        created = self.create_through_api()

        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data['status'], Booking.Status.PENDING)
        self.assertEqual(
            created.data['requester_membership_id'],
            self.membership.pk,
        )
        booking_id = created.data['id']
        headers = self.authenticate()
        edited = self.client.patch(
            reverse('booking-detail', args=[booking_id]),
            {'purpose': 'Revised study group'},
            format='json',
            **headers,
        )
        detail = self.client.get(
            reverse('booking-detail', args=[booking_id]),
            **headers,
        )
        protected = self.client.patch(
            reverse('booking-detail', args=[booking_id]),
            {'status': Booking.Status.APPROVED},
            format='json',
            **headers,
        )
        protected_reviewer = self.client.patch(
            reverse('booking-detail', args=[booking_id]),
            {'reviewed_by_id': str(self.admin.pk)},
            format='json',
            **headers,
        )
        generic_put = self.client.put(
            reverse('booking-detail', args=[booking_id]),
            {},
            format='json',
            **headers,
        )

        self.assertEqual(edited.status_code, 200, edited.data)
        self.assertEqual(detail.data['purpose'], 'Revised study group')
        self.assertEqual(protected.status_code, 400)
        self.assertIn('status', protected.data)
        self.assertEqual(protected_reviewer.status_code, 400)
        self.assertIn('reviewed_by_id', protected_reviewer.data)
        self.assertEqual(generic_put.status_code, 405)
        self.assertEqual(
            BookingEvent.objects.filter(
                booking_id=booking_id,
                event_type=BookingEvent.Type.BOOKING_EDITED,
            ).count(),
            1,
        )

    def test_create_rejects_timezone_mismatch_and_cross_tenant_resource(self):
        payload = self.create_payload()
        payload['start_at'] = datetime.fromisoformat(
            payload['start_at']
        ).replace(tzinfo=datetime_timezone.utc).isoformat()
        mismatch = self.create_through_api(payload=payload)
        cross_tenant = self.create_through_api(
            payload=self.create_payload(resource_id=str(self.other_resource.pk))
        )

        self.assertEqual(mismatch.status_code, 400, mismatch.data)
        self.assertEqual(mismatch.data['code'], 'invalid_booking')
        self.assertEqual(cross_tenant.status_code, 404)
        self.assertFalse(Booking.objects.exists())

    def test_create_does_not_allow_requester_membership_override(self):
        response = self.create_through_api(
            payload=self.create_payload(
                requester_membership_id=str(self.admin_membership.pk)
            )
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('requester_membership_id', response.data)
        self.assertFalse(Booking.objects.exists())

    def test_tenant_and_campus_scoping_precede_detail_and_pagination(self):
        out_of_scope = create_booking(
            actor=self.admin,
            requester_membership_id=self.admin_membership.pk,
            resource_id=self.unassigned_resource.pk,
            start_at=self.interval(days=3)[0],
            end_at=self.interval(days=3)[1],
            purpose='Other campus booking',
        )
        manager_headers = self.authenticate(self.manager)
        manager_list = self.client.get(
            reverse('booking-list'),
            **manager_headers,
        )
        manager_detail = self.client.get(
            reverse('booking-detail', args=[out_of_scope.pk]),
            **manager_headers,
        )
        admin_headers = self.authenticate(self.admin)
        admin_list = self.client.get(reverse('booking-list'), **admin_headers)

        self.assertEqual(manager_list.data['count'], 0)
        self.assertEqual(manager_detail.status_code, 404)
        self.assertEqual(admin_list.data['count'], 1)

        self.other_campus.timezone = self.campus.timezone
        self.other_campus.save(update_fields=['timezone'])
        other_tenant_booking = create_booking(
            actor=self.other_requester,
            requester_membership_id=self.other_membership.pk,
            resource_id=self.other_resource.pk,
            start_at=self.interval(days=3)[0],
            end_at=self.interval(days=3)[1],
            purpose='Other tenant booking',
        )
        requester_headers = self.authenticate()
        tenant_list = self.client.get(
            reverse('booking-list'),
            **requester_headers,
        )
        tenant_detail = self.client.get(
            reverse('booking-detail', args=[other_tenant_booking.pk]),
            **requester_headers,
        )
        self.assertEqual(tenant_list.data['count'], 0)
        self.assertEqual(tenant_detail.status_code, 404)

        start_at, end_at = self.interval(days=4)
        for _ in range(21):
            create_booking(
                actor=self.requester,
                requester_membership_id=self.membership.pk,
                resource_id=self.resource.pk,
                start_at=start_at,
                end_at=end_at,
                purpose='Pagination fixture',
            )
        page_two = self.client.get(
            reverse('booking-list') + '?page=2',
            **self.authenticate(),
        )
        self.assertEqual(page_two.data['count'], 21)
        self.assertEqual(len(page_two.data['results']), 1)

    def test_active_membership_context_is_required_and_platform_admin_does_not_bypass(self):
        platform_user = type(self.admin).objects.create_superuser(
            'booking-platform@example.edu',
            'test-password',
        )
        self.client.force_authenticate(platform_user)
        response = self.client.get(
            reverse('booking-list'),
            HTTP_X_INSTITUTION_ID=str(self.institution.pk),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(Booking.objects.count(), 0)

    def test_only_assigned_campus_manager_can_create_and_review(self):
        manager_headers = self.authenticate(self.manager)
        start_at, end_at = self.interval(days=3)
        outside = self.client.post(
            reverse('booking-list'),
            self.create_payload(
                resource_id=str(self.unassigned_resource.pk),
                start_at=start_at,
                end_at=end_at,
            ),
            format='json',
            **manager_headers,
        )
        self.assertEqual(outside.status_code, 404)

        booking = self.create_through_api()
        approved = self.client.post(
            reverse('booking-approve', args=[booking.data['id']]),
            {},
            format='json',
            **self.authenticate(self.manager),
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.assertEqual(approved.data['status'], Booking.Status.APPROVED)

    def test_self_approval_and_conflicting_approval_return_stable_errors(self):
        created = self.create_through_api()
        requester_headers = self.authenticate()
        self_approval = self.client.post(
            reverse('booking-approve', args=[created.data['id']]),
            {},
            format='json',
            **requester_headers,
        )
        self.assertEqual(self_approval.status_code, 403)
        self.assertEqual(
            self_approval.data['code'],
            'booking_permission_denied',
        )

        first = self.create_through_api(payload=self.create_payload(days=3))
        second = self.create_through_api(payload=self.create_payload(days=3))
        admin_headers = self.authenticate(self.admin)
        first_approval = self.client.post(
            reverse('booking-approve', args=[first.data['id']]),
            {},
            format='json',
            **admin_headers,
        )
        second_approval = self.client.post(
            reverse('booking-approve', args=[second.data['id']]),
            {},
            format='json',
            **self.authenticate(self.admin),
        )
        self.assertEqual(first_approval.status_code, 200, first_approval.data)
        self.assertEqual(second_approval.status_code, 409)
        self.assertEqual(second_approval.data['code'], 'booking_conflict')

        conflict_booking = self.create_through_api(
            payload=self.create_payload(days=4)
        )
        start_at, end_at = self.interval(days=4)
        self.create_maintenance(start_at=start_at, end_at=end_at)
        approved = self.client.post(
            reverse('booking-approve', args=[conflict_booking.data['id']]),
            {},
            format='json',
            **self.authenticate(self.admin),
        )
        conflict_booking_obj = Booking.objects.get(pk=conflict_booking.data['id'])

        self.assertEqual(approved.status_code, 409)
        self.assertEqual(approved.data['code'], 'booking_conflict')
        self.assertEqual(conflict_booking_obj.status, Booking.Status.PENDING)
        self.assertFalse(
            BookingEvent.objects.filter(
                booking=conflict_booking_obj,
                event_type=BookingEvent.Type.BOOKING_APPROVED,
            ).exists()
        )

    def test_rejection_and_cancellation_require_reasons(self):
        rejected = self.create_through_api()
        admin_headers = self.authenticate(self.admin)
        missing_reason = self.client.post(
            reverse('booking-reject', args=[rejected.data['id']]),
            {},
            format='json',
            **admin_headers,
        )
        rejected_response = self.client.post(
            reverse('booking-reject', args=[rejected.data['id']]),
            {'reason': 'Insufficient information'},
            format='json',
            **admin_headers,
        )

        cancellation = self.create_through_api(payload=self.create_payload(days=3))
        missing_cancel_reason = self.client.post(
            reverse('booking-cancel', args=[cancellation.data['id']]),
            {},
            format='json',
            **self.authenticate(),
        )
        cancelled = self.client.post(
            reverse('booking-cancel', args=[cancellation.data['id']]),
            {'reason': 'Plans changed'},
            format='json',
            **self.authenticate(),
        )

        self.assertEqual(missing_reason.status_code, 400)
        self.assertEqual(rejected_response.status_code, 200)
        self.assertEqual(rejected_response.data['status'], Booking.Status.REJECTED)
        self.assertEqual(missing_cancel_reason.status_code, 400)
        self.assertEqual(cancelled.data['status'], Booking.Status.CANCELLED)

    def test_amendment_request_preserves_booking_until_approval(self):
        created = self.create_through_api()
        approved = self.client.post(
            reverse('booking-approve', args=[created.data['id']]),
            {},
            format='json',
            **self.authenticate(self.admin),
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        proposed_start, proposed_end = self.interval(days=5)
        amendment_response = self.client.post(
            reverse('booking-amendment-request', args=[created.data['id']]),
            {
                'start_at': proposed_start,
                'end_at': proposed_end,
            },
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(amendment_response.status_code, 201, amendment_response.data)
        amendment_id = amendment_response.data['id']
        original = Booking.objects.get(pk=created.data['id'])
        self.assertEqual(
            original.start_at,
            datetime.fromisoformat(
                approved.data['start_at'].replace('Z', '+00:00')
            ),
        )
        self.assertEqual(
            amendment_response.data['status'],
            'pending',
        )

        self_approval = self.client.post(
            reverse(
                'booking-amendment-approve',
                args=[created.data['id'], amendment_id],
            ),
            {},
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(self_approval.status_code, 403)
        approved_amendment = self.client.post(
            reverse(
                'booking-amendment-approve',
                args=[created.data['id'], amendment_id],
            ),
            {},
            format='json',
            **self.authenticate(self.admin),
        )

        original.refresh_from_db()
        self.assertEqual(approved_amendment.status_code, 200, approved_amendment.data)
        self.assertEqual(approved_amendment.data['status'], 'approved')
        self.assertEqual(
            original.start_at,
            datetime.fromisoformat(proposed_start).astimezone(
                datetime_timezone.utc
            ),
        )

    def test_amendment_rejection_records_reason(self):
        created = self.create_through_api()
        self.client.post(
            reverse('booking-approve', args=[created.data['id']]),
            {},
            format='json',
            **self.authenticate(self.admin),
        )
        proposed_start, proposed_end = self.interval(days=5)
        amendment = self.client.post(
            reverse('booking-amendment-request', args=[created.data['id']]),
            {'start_at': proposed_start, 'end_at': proposed_end},
            format='json',
            **self.authenticate(),
        )
        response = self.client.post(
            reverse(
                'booking-amendment-reject',
                args=[created.data['id'], amendment.data['id']],
            ),
            {'reason': 'Requested period is unavailable'},
            format='json',
            **self.authenticate(self.admin),
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], 'rejected')
        self.assertEqual(response.data['review_note'], 'Requested period is unavailable')

    def test_availability_checks_approved_bookings_and_maintenance(self):
        start_at, end_at = self.interval()
        created = self.create_through_api(
            payload=self.create_payload(start_at=start_at, end_at=end_at)
        )
        url = reverse('booking-availability')
        headers = self.authenticate()
        pending_available = self.client.get(
            url,
            {
                'resource_id': str(self.resource.pk),
                'start_at': start_at,
                'end_at': end_at,
            },
            **headers,
        )
        self.client.post(
            reverse('booking-approve', args=[created.data['id']]),
            {},
            format='json',
            **self.authenticate(self.admin),
        )
        occupied = self.client.get(
            url,
            {
                'resource_id': str(self.resource.pk),
                'start_at': start_at,
                'end_at': end_at,
            },
            **headers,
        )
        free_start, free_end = self.interval(days=4)
        free = self.client.get(
            url,
            {
                'resource_id': str(self.resource.pk),
                'start_at': free_start,
                'end_at': free_end,
            },
            **headers,
        )
        self.create_maintenance(start_at=free_start, end_at=free_end)
        maintenance_blocked = self.client.get(
            url,
            {
                'resource_id': str(self.resource.pk),
                'start_at': free_start,
                'end_at': free_end,
            },
            **headers,
        )

        self.assertTrue(pending_available.data['available'])
        self.assertEqual(occupied.status_code, 200, occupied.data)
        self.assertFalse(occupied.data['available'])
        self.assertTrue(free.data['available'])
        self.assertFalse(maintenance_blocked.data['available'])

    def test_availability_rejects_unconfigured_timezone_and_hides_other_tenant_resource(self):
        start_at, end_at = self.interval()
        self.campus.timezone = None
        self.campus.save(update_fields=['timezone'])
        headers = self.authenticate()
        timezone_error = self.client.get(
            reverse('booking-availability'),
            {
                'resource_id': str(self.resource.pk),
                'start_at': start_at,
                'end_at': end_at,
            },
            **headers,
        )
        hidden_resource = self.client.get(
            reverse('booking-availability'),
            {
                'resource_id': str(self.other_resource.pk),
                'start_at': start_at,
                'end_at': end_at,
            },
            **headers,
        )

        self.assertEqual(timezone_error.status_code, 400)
        self.assertEqual(timezone_error.data['code'], 'invalid_booking')
        self.assertEqual(hidden_resource.status_code, 404)

    def test_naive_timestamp_is_rejected_by_create(self):
        payload = self.create_payload()
        payload['start_at'] = payload['start_at'][:19]
        response = self.create_through_api(payload=payload)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'invalid_booking')
        self.assertFalse(Booking.objects.exists())

    def test_unauthenticated_and_non_active_institution_requests_are_rejected(self):
        unauthenticated = self.client.get(reverse('booking-list'))
        self.assertEqual(unauthenticated.status_code, 401)

        headers = self.authenticate()
        for status in ('pending', 'suspended'):
            self.institution.status = status
            self.institution.save(update_fields=['status'])
            response = self.client.get(reverse('booking-list'), **headers)
            self.assertEqual(response.status_code, 403)

    def test_amendment_conflict_returns_409_and_rolls_back(self):
        first = self.create_through_api(payload=self.create_payload(days=2))
        second = self.create_through_api(payload=self.create_payload(days=3))
        admin_headers = self.authenticate(self.admin)
        self.client.post(
            reverse('booking-approve', args=[first.data['id']]),
            {},
            format='json',
            **admin_headers,
        )
        self.client.post(
            reverse('booking-approve', args=[second.data['id']]),
            {},
            format='json',
            **admin_headers,
        )

        # Request an amendment on `first` into `second`'s approved interval
        amendment = self.client.post(
            reverse('booking-amendment-request', args=[first.data['id']]),
            {
                'start_at': self.interval(days=3)[0],
                'end_at': self.interval(days=3)[1],
            },
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(amendment.status_code, 201, amendment.data)

        conflict = self.client.post(
            reverse(
                'booking-amendment-approve',
                args=[first.data['id'], amendment.data['id']],
            ),
            {},
            format='json',
            **self.authenticate(self.admin),
        )
        first_obj = Booking.objects.get(pk=first.data['id'])
        amendment_obj = first_obj.amendments.get(pk=amendment.data['id'])

        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data['code'], 'booking_conflict')
        self.assertEqual(amendment_obj.status, 'pending')
        self.assertEqual(
            first_obj.start_at,
            datetime.fromisoformat(first.data['start_at'].replace('Z', '+00:00')),
        )