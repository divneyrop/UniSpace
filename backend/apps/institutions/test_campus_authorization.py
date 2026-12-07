from django.urls import reverse

from apps.resources.models import Resource

from .test_tenant_isolation import TenantIsolationFixtures


class CampusAuthorizationTests(TenantIsolationFixtures):
    def test_campus_manager_list_is_limited_to_assigned_campuses(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(
            reverse('resource-list'), **self.tenant_header()
        )

        self.assertEqual(response.status_code, 200)
        resource_ids = {row['id'] for row in response.data['results']}
        self.assertEqual(resource_ids, {str(self.assigned_resource.pk)})

    def test_campus_manager_cannot_retrieve_unassigned_campus_object(self):
        self.client.force_authenticate(self.manager)

        response = self.client.get(
            reverse('resource-detail', args=[self.unassigned_resource.pk]),
            **self.tenant_header(),
        )

        self.assertEqual(response.status_code, 404)

    def test_student_cannot_mutate_resource_through_supported_write_methods(self):
        self.client.force_authenticate(self.student)
        detail_url = reverse('resource-detail', args=[self.assigned_resource.pk])
        headers = self.tenant_header()

        responses = (
            self.client.post(
                reverse('resource-list'),
                {
                    'name': 'Unauthorized Room',
                    'building_id': str(self.assigned_resource.building_id),
                    'resource_type_id': str(self.assigned_resource.resource_type_id),
                },
                format='json',
                **headers,
            ),
            self.client.put(
                detail_url,
                {'name': 'Changed Room'},
                format='json',
                **headers,
            ),
            self.client.patch(
                detail_url, {'name': 'Changed Room'}, format='json', **headers
            ),
            self.client.delete(detail_url, **headers),
        )

        self.assertTrue(
            all(response.status_code in (403, 405) for response in responses),
            [response.status_code for response in responses],
        )
        self.assigned_resource.refresh_from_db()
        self.assertEqual(self.assigned_resource.name, 'Assigned Room')
        self.assertFalse(Resource.objects.filter(name='Unauthorized Room').exists())
