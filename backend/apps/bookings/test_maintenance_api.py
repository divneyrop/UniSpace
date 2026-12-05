from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.institutions.models import InstitutionMembership

from .models import MaintenanceRecord
from .test_maintenance import MaintenanceFixturesMixin


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MaintenanceAPITests(MaintenanceFixturesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()

    def authenticate(self, user):
        self.client.force_authenticate(user)
        return {'HTTP_X_INSTITUTION_ID': str(self.institution.pk)}

    def create_payload(self, **overrides):
        start_at, end_at = self.interval()
        return {
            'resource_id': str(self.resource.pk),
            'start_at': start_at,
            'end_at': end_at,
            'issue': 'Electrical inspection',
            **overrides,
        }

    def test_create_and_list_are_tenant_scoped(self):
        headers = self.authenticate(self.admin)
        response = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(),
            format='json',
            **headers,
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['status'], MaintenanceRecord.Status.SCHEDULED)
        self.assertEqual(response.data['created_by_id'], str(self.admin.pk))
        listing = self.client.get(reverse('maintenance-list'), **headers)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data['count'], 1)

    def test_status_and_other_managed_fields_are_rejected_on_create(self):
        headers = self.authenticate(self.admin)
        response = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(status=MaintenanceRecord.Status.COMPLETED),
            format='json',
            **headers,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('status', response.data)
        self.assertFalse(MaintenanceRecord.objects.exists())

    def test_manager_scope_and_non_manager_mutation_permissions(self):
        manager_headers = self.authenticate(self.manager)
        payload = self.create_payload()
        created = self.client.post(
            reverse('maintenance-list'),
            payload,
            format='json',
            **manager_headers,
        )
        self.assertEqual(created.status_code, 201, created.data)

        outside = self.create_maintenance(resource=self.unassigned_resource)
        outside_detail = self.client.get(
            reverse('maintenance-detail', args=[outside.pk]),
            **manager_headers,
        )
        outside_create = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(resource_id=str(self.unassigned_resource.pk)),
            format='json',
            **manager_headers,
        )
        self.assertEqual(outside_detail.status_code, 404)
        self.assertEqual(outside_create.status_code, 404)

        student_headers = self.authenticate(self.requester)
        student_create = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(start_at=self.interval(days=5)[0]),
            format='json',
            **student_headers,
        )
        self.assertEqual(student_create.status_code, 403)

    def test_actions_are_explicit_and_generic_patch_is_not_exposed(self):
        headers = self.authenticate(self.admin)
        created = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(),
            format='json',
            **headers,
        )
        record_id = created.data['id']
        start_at, end_at = self.interval(days=3)
        rescheduled = self.client.post(
            reverse('maintenance-reschedule', args=[record_id]),
            {
                'start_at': start_at,
                'end_at': end_at,
                'reason': 'Schedule changed',
            },
            format='json',
            **headers,
        )
        started = self.client.post(
            reverse('maintenance-start', args=[record_id]),
            {},
            format='json',
            **headers,
        )
        completed = self.client.post(
            reverse('maintenance-complete', args=[record_id]),
            {'reason': 'Inspection complete'},
            format='json',
            **headers,
        )
        generic_patch = self.client.patch(
            reverse('maintenance-detail', args=[record_id]),
            {'status': MaintenanceRecord.Status.CANCELLED},
            format='json',
            **headers,
        )
        cancel_start, cancel_end = self.interval(days=5)
        cancel_record = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(start_at=cancel_start, end_at=cancel_end),
            format='json',
            **headers,
        )
        cancelled = self.client.post(
            reverse('maintenance-cancel', args=[cancel_record.data['id']]),
            {'reason': 'No longer required'},
            format='json',
            **headers,
        )

        self.assertEqual(rescheduled.status_code, 200, rescheduled.data)
        self.assertEqual(started.data['status'], MaintenanceRecord.Status.IN_PROGRESS)
        self.assertEqual(completed.data['status'], MaintenanceRecord.Status.COMPLETED)
        self.assertEqual(generic_patch.status_code, 405)
        self.assertEqual(cancelled.data['status'], MaintenanceRecord.Status.CANCELLED)

    def test_conflict_returns_stable_409_domain_code(self):
        start_at, end_at = self.interval()
        booking = self.create_pending_booking(start_at, end_at)
        self.approve(booking)
        headers = self.authenticate(self.admin)
        response = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(),
            format='json',
            **headers,
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'maintenance_booking_conflict')
        self.assertFalse(MaintenanceRecord.objects.exists())

    def test_platform_superuser_without_membership_cannot_use_tenant_api(self):
        platform_user = self.create_user_without_membership()
        headers = {'HTTP_X_INSTITUTION_ID': str(self.institution.pk)}
        self.client.force_authenticate(platform_user)

        response = self.client.post(
            reverse('maintenance-list'),
            self.create_payload(),
            format='json',
            **headers,
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(MaintenanceRecord.objects.exists())

    def create_user_without_membership(self):
        user = type(self.admin).objects.create_superuser(
            'api-platform-maintenance@example.edu',
            'test-password',
        )
        self.assertFalse(
            InstitutionMembership.objects.filter(user=user).exists()
        )
        return user
