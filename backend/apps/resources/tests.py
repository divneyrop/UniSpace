from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APIClient

from apps.bookings.models import Booking, MaintenanceRecord
from apps.institutions.models import (
    Building,
    Campus,
    Institution,
    InstitutionMembership,
    MembershipCampus,
)

from .models import Resource, ResourceFeature, ResourceFeatureLink, ResourceType


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ResourceApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        user_model = get_user_model()
        self.manager = user_model.objects.create_user(
            'manager@example.edu',
            'test-password',
        )
        self.admin = user_model.objects.create_user(
            'admin@example.edu',
            'test-password',
        )
        self.student = user_model.objects.create_user(
            'student@example.edu',
            'test-password',
        )
        self.first_institution = Institution.objects.create(
            name='First University',
            status=Institution.Status.ACTIVE,
        )
        self.second_institution = Institution.objects.create(
            name='Second University',
            status=Institution.Status.ACTIVE,
        )
        self.manager_membership = InstitutionMembership.objects.create(
            user=self.manager,
            institution=self.first_institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        InstitutionMembership.objects.create(
            user=self.admin,
            institution=self.first_institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.student_membership = InstitutionMembership.objects.create(
            user=self.student,
            institution=self.first_institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.assigned_campus = Campus.objects.create(
            institution=self.first_institution,
            name='North Campus',
        )
        self.unassigned_campus = Campus.objects.create(
            institution=self.first_institution,
            name='South Campus',
        )
        self.other_campus = Campus.objects.create(
            institution=self.second_institution,
            name='Other Campus',
        )
        MembershipCampus.objects.create(
            membership=self.manager_membership,
            campus=self.assigned_campus,
        )
        self.assigned_building = Building.objects.create(
            campus=self.assigned_campus,
            name='Library',
        )
        self.unassigned_building = Building.objects.create(
            campus=self.unassigned_campus,
            name='Science Block',
        )
        self.other_building = Building.objects.create(
            campus=self.other_campus,
            name='Other Building',
        )
        self.global_type = ResourceType.objects.create(name='Classroom')
        self.local_type = ResourceType.objects.create(
            institution=self.first_institution,
            name='Computer Lab',
        )
        self.other_type = ResourceType.objects.create(
            institution=self.second_institution,
            name='Other Resource Type',
        )
        self.feature = ResourceFeature.objects.create(
            institution=self.first_institution,
            name='Projector',
        )
        self.other_feature = ResourceFeature.objects.create(
            institution=self.second_institution,
            name='Other Feature',
        )
        self.assigned_resource = Resource.objects.create(
            building=self.assigned_building,
            resource_type=self.local_type,
            name='Room 101',
            capacity=30,
        )
        ResourceFeatureLink.objects.create(
            resource=self.assigned_resource,
            feature=self.feature,
        )
        self.unassigned_resource = Resource.objects.create(
            building=self.unassigned_building,
            resource_type=self.global_type,
            name='Room 202',
            capacity=20,
        )
        self.other_resource = Resource.objects.create(
            building=self.other_building,
            resource_type=self.other_type,
            name='Other Room',
        )

    def institution_header(self, institution=None):
        return {
            'HTTP_X_INSTITUTION_ID': str(
                (institution or self.first_institution).id
            )
        }

    def test_campus_manager_resource_list_is_limited_to_assigned_campus(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(
            reverse('resource-list'),
            {
                'available_from': (timezone.now() + timedelta(days=2)).isoformat(),
                'available_to': (timezone.now() + timedelta(days=2, hours=1)).isoformat(),
            },
            **self.institution_header(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [resource['id'] for resource in response.data['results']],
            [str(self.assigned_resource.id)],
        )

    def test_student_sees_all_resources_in_own_institution_only(self):
        self.client.force_authenticate(self.student)

        response = self.client.get(
            reverse('resource-list'),
            **self.institution_header(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {resource['id'] for resource in response.data['results']},
            {str(self.assigned_resource.id), str(self.unassigned_resource.id)},
        )

    def test_cross_tenant_and_unassigned_resource_details_are_not_found(self):
        self.client.force_authenticate(self.manager)

        unassigned = self.client.get(
            reverse('resource-detail', args=[self.unassigned_resource.id]),
            **self.institution_header(),
        )
        cross_tenant = self.client.get(
            reverse('resource-detail', args=[self.other_resource.id]),
            **self.institution_header(),
        )

        self.assertEqual(unassigned.status_code, 404)
        self.assertEqual(cross_tenant.status_code, 404)

    def test_resource_create_derives_tenant_and_rejects_managed_fields(self):
        self.client.force_authenticate(self.manager)
        url = reverse('resource-list')
        headers = self.institution_header()
        forged = self.client.post(
            url,
            {
                'name': 'Forged Room',
                'building_id': str(self.assigned_building.id),
                'resource_type_id': str(self.global_type.id),
                'institution_id': str(self.second_institution.id),
                'owner': str(self.student.id),
                'status': Resource.Status.INACTIVE,
                'role': InstitutionMembership.Role.INSTITUTION_ADMIN,
            },
            format='json',
            **headers,
        )
        created = self.client.post(
            url,
            {
                'name': 'New Lab',
                'building_id': str(self.assigned_building.id),
                'resource_type_id': str(self.local_type.id),
                'capacity': 24,
                'feature_ids': [str(self.feature.id)],
            },
            format='json',
            **headers,
        )

        self.assertEqual(forged.status_code, 400)
        self.assertFalse(Resource.objects.filter(name='Forged Room').exists())
        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            created.data['institution_id'],
            str(self.first_institution.id),
        )
        self.assertEqual(created.data['status'], Resource.Status.ACTIVE)
        self.assertEqual(created.data['features'], [{'id': str(self.feature.id), 'name': 'Projector'}])

    def test_campus_manager_cannot_create_resource_at_unassigned_campus(self):
        self.client.force_authenticate(self.manager)

        response = self.client.post(
            reverse('resource-list'),
            {
                'name': 'Unauthorized Room',
                'building_id': str(self.unassigned_building.id),
                'resource_type_id': str(self.global_type.id),
            },
            format='json',
            **self.institution_header(),
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Resource.objects.filter(name='Unauthorized Room').exists())

    def test_student_cannot_create_resource_by_claiming_an_admin_role(self):
        self.client.force_authenticate(self.student)

        response = self.client.post(
            reverse('resource-list'),
            {
                'name': 'Unauthorized Room',
                'building_id': str(self.assigned_building.id),
                'resource_type_id': str(self.global_type.id),
                'role': InstitutionMembership.Role.INSTITUTION_ADMIN,
            },
            format='json',
            **self.institution_header(),
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Resource.objects.filter(name='Unauthorized Room').exists())

    def test_platform_superuser_without_membership_has_no_tenant_api_access(self):
        platform_admin = get_user_model().objects.create_superuser(
            'platform-admin@example.edu',
            'test-password',
        )
        self.client.force_authenticate(platform_admin)

        response = self.client.get(
            reverse('resource-list'),
            **self.institution_header(),
        )

        self.assertEqual(response.status_code, 404)

    def test_resource_cannot_be_moved_or_have_status_changed_by_patch(self):
        self.client.force_authenticate(self.manager)
        headers = self.institution_header()
        moved = self.client.patch(
            reverse('resource-detail', args=[self.assigned_resource.id]),
            {'building_id': str(self.unassigned_building.id)},
            format='json',
            **headers,
        )
        status_change = self.client.patch(
            reverse('resource-detail', args=[self.assigned_resource.id]),
            {'status': Resource.Status.INACTIVE},
            format='json',
            **headers,
        )

        self.assertEqual(moved.status_code, 400)
        self.assertEqual(status_change.status_code, 400)
        self.assigned_resource.refresh_from_db()
        self.assertEqual(self.assigned_resource.building, self.assigned_building)
        self.assertEqual(self.assigned_resource.status, Resource.Status.ACTIVE)

    def test_catalog_endpoints_only_return_global_and_active_tenant_data(self):
        self.client.force_authenticate(self.student)

        resource_types = self.client.get(
            reverse('resource-type-list'),
            **self.institution_header(),
        )
        features = self.client.get(
            reverse('resource-feature-list'),
            **self.institution_header(),
        )

        self.assertEqual(resource_types.status_code, 200)
        self.assertEqual(
            {item['id'] for item in resource_types.data['results']},
            {str(self.global_type.id), str(self.local_type.id)},
        )
        self.assertEqual(features.status_code, 200)
        self.assertEqual(
            {item['id'] for item in features.data['results']},
            {str(self.feature.id)},
        )

    def test_foreign_tenant_type_and_feature_cannot_be_attached(self):
        self.client.force_authenticate(self.manager)
        url = reverse('resource-list')
        headers = self.institution_header()
        foreign_type = self.client.post(
            url,
            {
                'name': 'Foreign Type Room',
                'building_id': str(self.assigned_building.id),
                'resource_type_id': str(self.other_type.id),
            },
            format='json',
            **headers,
        )
        foreign_feature = self.client.post(
            url,
            {
                'name': 'Foreign Feature Room',
                'building_id': str(self.assigned_building.id),
                'resource_type_id': str(self.global_type.id),
                'feature_ids': [str(self.other_feature.id)],
            },
            format='json',
            **headers,
        )

        self.assertEqual(foreign_type.status_code, 404)
        self.assertEqual(foreign_feature.status_code, 404)

    def test_resource_filters_search_and_capacity(self):
        self.client.force_authenticate(self.student)

        response = self.client.get(
            reverse('resource-list'),
            {'search': 'Room', 'capacity_min': 25},
            **self.institution_header(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [resource['id'] for resource in response.data['results']],
            [str(self.assigned_resource.id)],
        )

    def test_deactivation_action_uses_server_status_and_is_tenant_scoped(self):
        self.client.force_authenticate(self.manager)
        headers = self.institution_header()
        forged = self.client.post(
            reverse('resource-deactivate', args=[self.assigned_resource.id]),
            {'status': Resource.Status.ACTIVE},
            format='json',
            **headers,
        )
        deactivated = self.client.post(
            reverse('resource-deactivate', args=[self.assigned_resource.id]),
            format='json',
            **headers,
        )
        other_tenant = self.client.post(
            reverse('resource-activate', args=[self.other_resource.id]),
            format='json',
            **headers,
        )

        self.assertEqual(forged.status_code, 400)
        self.assertEqual(deactivated.status_code, 200)
        self.assertEqual(deactivated.data['status'], Resource.Status.INACTIVE)
        self.assertEqual(other_tenant.status_code, 404)

    def test_model_rejects_resource_feature_from_another_tenant(self):
        resource = Resource(
            building=self.assigned_building,
            resource_type=self.global_type,
            name='Feature Check',
        )
        resource.save()
        link = ResourceFeatureLink(resource=resource, feature=self.other_feature)

        with self.assertRaises(DjangoValidationError):
            link.full_clean()

    def test_duplicate_resource_type_and_feature_names_return_400_case_insensitively(self):
        self.client.force_authenticate(self.admin)
        headers = self.institution_header()
        first_type = self.client.post(
            reverse('resource-type-list'),
            {'name': 'Innovation Lab'},
            format='json',
            **headers,
        )
        dup_type = self.client.post(
            reverse('resource-type-list'),
            {'name': 'innovation lab'},
            format='json',
            **headers,
        )
        first_feature = self.client.post(
            reverse('resource-feature-list'),
            {'name': 'Smart Board'},
            format='json',
            **headers,
        )
        dup_feature = self.client.post(
            reverse('resource-feature-list'),
            {'name': 'smart board'},
            format='json',
            **headers,
        )

        self.assertEqual(first_type.status_code, 201)
        self.assertEqual(dup_type.status_code, 400)
        self.assertIn('name', dup_type.data)
        self.assertEqual(first_feature.status_code, 201)
        self.assertEqual(dup_feature.status_code, 400)
        self.assertIn('name', dup_feature.data)


    def test_availability_filter_excludes_approved_conflicts_and_keeps_adjacent_windows(self):
        self.client.force_authenticate(self.student)
        available_resource = Resource.objects.create(
            building=self.assigned_building,
            resource_type=self.global_type,
            name='Room 303',
        )
        start_at = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
        end_at = start_at + timedelta(hours=1)
        Booking.objects.create(
            resource=self.unassigned_resource,
            requester_membership=self.student_membership,
            start_at=start_at,
            end_at=end_at,
            purpose='Existing approved booking',
            status=Booking.Status.APPROVED,
        )
        params = {
            'available_from': start_at.isoformat(),
            'available_to': end_at.isoformat(),
        }

        overlapping = self.client.get(
            reverse('resource-list'), params, **self.institution_header(),
        )
        adjacent = self.client.get(
            reverse('resource-list'),
            {
                'available_from': end_at.isoformat(),
                'available_to': (end_at + timedelta(hours=1)).isoformat(),
            },
            **self.institution_header(),
        )

        self.assertEqual(overlapping.status_code, 200)
        self.assertEqual(
            {item['id'] for item in overlapping.data['results']},
            {str(self.assigned_resource.id), str(available_resource.id)},
        )
        self.assertEqual(adjacent.status_code, 200)
        self.assertIn(
            str(self.unassigned_resource.id),
            {item['id'] for item in adjacent.data['results']},
        )

    def test_availability_filter_ignores_pending_bookings_and_rejects_invalid_windows(self):
        self.client.force_authenticate(self.student)
        start_at = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
        end_at = start_at + timedelta(hours=1)
        Booking.objects.create(
            resource=self.assigned_resource,
            requester_membership=self.student_membership,
            start_at=start_at,
            end_at=end_at,
            purpose='Pending request',
            status=Booking.Status.PENDING,
        )
        valid_interval = {
            'available_from': start_at.isoformat(),
            'available_to': end_at.isoformat(),
        }

        pending = self.client.get(
            reverse('resource-list'), valid_interval, **self.institution_header(),
        )
        incomplete = self.client.get(
            reverse('resource-list'),
            {'available_from': start_at.isoformat()},
            **self.institution_header(),
        )
        naive = self.client.get(
            reverse('resource-list'),
            {
                'available_from': start_at.replace(tzinfo=None).isoformat(),
                'available_to': end_at.replace(tzinfo=None).isoformat(),
            },
            **self.institution_header(),
        )
        reversed_interval = self.client.get(
            reverse('resource-list'),
            {
                'available_from': end_at.isoformat(),
                'available_to': start_at.isoformat(),
            },
            **self.institution_header(),
        )
        zero_length = self.client.get(
            reverse('resource-list'),
            {
                'available_from': start_at.isoformat(),
                'available_to': start_at.isoformat(),
            },
            **self.institution_header(),
        )
        too_long = self.client.get(
            reverse('resource-list'),
            {
                'available_from': start_at.isoformat(),
                'available_to': (start_at + timedelta(days=8)).isoformat(),
            },
            **self.institution_header(),
        )

        self.assertEqual(pending.status_code, 200)
        self.assertIn(
            str(self.assigned_resource.id),
            {item['id'] for item in pending.data['results']},
        )
        self.assertEqual(incomplete.status_code, 400)
        self.assertEqual(incomplete.data['code'], 'availability_interval_required')
        self.assertEqual(naive.status_code, 400)
        self.assertEqual(naive.data['code'], 'invalid_availability_interval')
        self.assertEqual(reversed_interval.status_code, 400)
        self.assertEqual(reversed_interval.data['code'], 'invalid_availability_interval')
        self.assertEqual(zero_length.status_code, 400)
        self.assertEqual(zero_length.data['code'], 'invalid_availability_interval')
        self.assertEqual(too_long.status_code, 400)
        self.assertEqual(too_long.data['code'], 'invalid_availability_interval')

    def test_availability_filter_excludes_active_maintenance(self):
        self.client.force_authenticate(self.student)
        start_at = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
        end_at = start_at + timedelta(hours=1)
        MaintenanceRecord(
            resource=self.assigned_resource,
            issue='Scheduled maintenance',
            start_at=start_at,
            end_at=end_at,
            status=MaintenanceRecord.Status.SCHEDULED,
            created_by=self.admin,
        ).save(_service_write_token=MaintenanceRecord._SERVICE_WRITE_TOKEN)

        response = self.client.get(
            reverse('resource-list'),
            {
                'available_from': start_at.isoformat(),
                'available_to': end_at.isoformat(),
            },
            **self.institution_header(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(
            str(self.assigned_resource.id),
            {item['id'] for item in response.data['results']},
        )

    def test_availability_query_count_does_not_grow_with_resource_count(self):
        self.client.force_authenticate(self.student)
        start_at = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
        params = {
            'available_from': start_at.isoformat(),
            'available_to': (start_at + timedelta(hours=1)).isoformat(),
        }

        with CaptureQueriesContext(connection) as small_result_queries:
            small_result = self.client.get(
                reverse('resource-list'), params, **self.institution_header(),
            )

        for index in range(25):
            Resource.objects.create(
                building=self.assigned_building,
                resource_type=self.global_type,
                name=f'Query Count Room {index}',
            )

        with CaptureQueriesContext(connection) as large_result_queries:
            large_result = self.client.get(
                reverse('resource-list'), params, **self.institution_header(),
            )

        self.assertEqual(small_result.status_code, 200)
        self.assertEqual(large_result.status_code, 200)
        self.assertEqual(len(small_result_queries), len(large_result_queries))
