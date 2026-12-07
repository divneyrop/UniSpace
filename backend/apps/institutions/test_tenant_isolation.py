from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.institutions.models import (
    Building,
    Campus,
    Institution,
    InstitutionMembership,
    MembershipCampus,
)
from apps.resources.models import Resource, ResourceType


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TenantIsolationFixtures(TestCase):
    """Shared two-tenant fixture for focused tenant and campus API checks."""

    def setUp(self):
        user_model = get_user_model()
        self.manager = user_model.objects.create_user(
            'manager@north.example', 'test-password'
        )
        self.student = user_model.objects.create_user(
            'student@north.example', 'test-password'
        )
        self.north = Institution.objects.create(
            name='North University', status=Institution.Status.ACTIVE
        )
        self.south = Institution.objects.create(
            name='South University', status=Institution.Status.ACTIVE
        )
        self.manager_membership = InstitutionMembership.objects.create(
            user=self.manager,
            institution=self.north,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        InstitutionMembership.objects.create(
            user=self.student,
            institution=self.north,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.assigned_campus = Campus.objects.create(
            institution=self.north, name='Assigned Campus'
        )
        self.unassigned_campus = Campus.objects.create(
            institution=self.north, name='Unassigned Campus'
        )
        self.foreign_campus = Campus.objects.create(
            institution=self.south, name='Foreign Campus'
        )
        MembershipCampus.objects.create(
            membership=self.manager_membership, campus=self.assigned_campus
        )
        resource_type = ResourceType.objects.create(name='Classroom')
        self.assigned_resource = self._resource(
            self.assigned_campus, resource_type, 'Assigned Room'
        )
        self.unassigned_resource = self._resource(
            self.unassigned_campus, resource_type, 'Unassigned Room'
        )
        self.foreign_resource = self._resource(
            self.foreign_campus, resource_type, 'Foreign Room'
        )
        self.client = APIClient()

    @staticmethod
    def _resource(campus, resource_type, name):
        building = Building.objects.create(campus=campus, name=f'{name} Building')
        return Resource.objects.create(
            building=building, resource_type=resource_type, name=name
        )

    def tenant_header(self, institution=None):
        return {
            'HTTP_X_INSTITUTION_ID': str((institution or self.north).pk),
        }


class TenantIsolationTests(TenantIsolationFixtures):
    def test_resource_list_never_returns_a_foreign_tenant_resource(self):
        self.client.force_authenticate(self.student)

        response = self.client.get(
            reverse('resource-list'), **self.tenant_header()
        )

        self.assertEqual(response.status_code, 200)
        resource_ids = {row['id'] for row in response.data['results']}
        self.assertIn(str(self.unassigned_resource.pk), resource_ids)
        self.assertNotIn(str(self.foreign_resource.pk), resource_ids)

    def test_foreign_tenant_object_is_not_retrievable_even_with_its_id(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(
            reverse('resource-detail', args=[self.foreign_resource.pk]),
            **self.tenant_header(),
        )

        self.assertEqual(response.status_code, 404)

    def test_foreign_institution_header_does_not_expand_membership_scope(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(
            reverse('resource-list'), **self.tenant_header(self.south)
        )

        self.assertEqual(response.status_code, 404)


