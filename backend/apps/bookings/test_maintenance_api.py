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

        detail = self.client.get(
            reverse('maintenance-detail', args=[record_id]),
            **headers,
        )
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(
            [event['event_type'] for event in detail.data['events']],
            [
                'maintenance_created',
                'maintenance_rescheduled',
                'maintenance_started',
                'maintenance_completed',
            ],
        )
        self.assertEqual(detail.data['created_by_email'], self.admin.email)
        self.assertEqual(detail.data['resource_name'], self.resource.name)
        self.assertEqual(detail.data['campus_timezone'], self.campus.timezone)

    def test_list_supports_filters_and_preserves_campus_isolation(self):
        first_start, first_end = self.interval(days=2)
        second_start, second_end = self.interval(days=6)
        first = self.create_maintenance(
            resource=self.resource,
            start_at=first_start,
            end_at=first_end,
        )
        second = self.create_maintenance(
            resource=self.unassigned_resource,
            start_at=second_start,
            end_at=second_end,
        )
        admin_headers = self.authenticate(self.admin)

        by_campus = self.client.get(
            reverse('maintenance-list'),
            {'campus_id': str(self.campus.pk)},
            **admin_headers,
        )
        by_status = self.client.get(
            reverse('maintenance-list'),
            {'status': MaintenanceRecord.Status.SCHEDULED},
            **admin_headers,
        )
        by_range = self.client.get(
            reverse('maintenance-list'),
            {'start_from': second_start, 'end_to': second_end},
            **admin_headers,
        )
        manager_filtered = self.client.get(
            reverse('maintenance-list'),
            {'campus_id': str(self.unassigned_campus.pk)},
            **self.authenticate(self.manager),
        )

        self.assertEqual([item['id'] for item in by_campus.data['results']], [str(first.pk)])
        self.assertEqual(by_status.data['count'], 2)
        self.assertEqual([item['id'] for item in by_range.data['results']], [str(second.pk)])
        self.assertEqual(manager_filtered.data['count'], 0)

    def test_unconfigured_campus_timezone_returns_stable_error_code(self):
        payload = self.create_payload()
        self.campus.timezone = None
        self.campus.save(update_fields=['timezone'])
        response = self.client.post(
            reverse('maintenance-list'),
            payload,
            format='json',
            **self.authenticate(self.admin),
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'campus_timezone_not_configured')
        self.assertFalse(MaintenanceRecord.objects.exists())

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
