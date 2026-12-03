from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.test import APIClient, APIRequestFactory

from .models import Building, Campus, Institution, InstitutionMembership, MembershipCampus
from .permissions import (
    HasInstitutionRole,
    get_active_membership,
    scope_queryset_to_active_campuses,
    scope_queryset_to_active_institution,
)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class InstitutionMembershipTests(TestCase):
    def test_user_can_join_multiple_institutions_but_not_twice_in_one(self):
        user = get_user_model().objects.create_user('person@example.edu', 'test-password')
        first_institution = Institution.objects.create(name='First University')
        second_institution = Institution.objects.create(name='Second University')

        InstitutionMembership.objects.create(
            user=user,
            institution=first_institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        InstitutionMembership.objects.create(
            user=user,
            institution=second_institution,
            role=InstitutionMembership.Role.LECTURER,
            status=InstitutionMembership.Status.ACTIVE,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                InstitutionMembership.objects.create(
                    user=user,
                    institution=first_institution,
                    role=InstitutionMembership.Role.LECTURER,
                )

        self.assertEqual(user.institution_memberships.count(), 2)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class InstitutionPermissionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('person@example.edu', 'test-password')
        self.first = Institution.objects.create(
            name='First University',
            status=Institution.Status.ACTIVE,
        )
        self.second = Institution.objects.create(
            name='Second University',
            status=Institution.Status.ACTIVE,
        )
        self.first_membership = InstitutionMembership.objects.create(
            user=self.user,
            institution=self.first,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.second_membership = InstitutionMembership.objects.create(
            user=self.user,
            institution=self.second,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.factory = APIRequestFactory()

    def test_multiple_memberships_require_explicit_institution_context(self):
        request = self.factory.get('/api/v1/resources/')
        request.user = self.user

        with self.assertRaises(ValidationError):
            get_active_membership(request)

    def test_context_must_match_an_active_membership(self):
        request = self.factory.get(
            '/api/v1/resources/',
            HTTP_X_INSTITUTION_ID=str(self.first.id),
        )
        request.user = self.user

        membership = get_active_membership(request)

        self.assertEqual(membership, self.first_membership)

    def test_nonmember_institution_context_is_not_found(self):
        outsider = Institution.objects.create(name='Outside University')
        request = self.factory.get(
            '/api/v1/resources/',
            HTTP_X_INSTITUTION_ID=str(outsider.id),
        )
        request.user = self.user

        with self.assertRaises(NotFound):
            get_active_membership(request)

    def test_pending_and_suspended_institutions_cannot_resolve_active_membership(self):
        request = self.factory.get(
            '/api/v1/resources/',
            HTTP_X_INSTITUTION_ID=str(self.first.id),
        )
        request.user = self.user

        for status in (Institution.Status.PENDING, Institution.Status.SUSPENDED):
            with self.subTest(status=status):
                self.first.status = status
                self.first.save(update_fields=['status'])

                with self.assertRaises(NotFound):
                    get_active_membership(request)

    def test_queryset_scope_excludes_other_institutions(self):
        request = self.factory.get(
            '/api/v1/memberships/',
            HTTP_X_INSTITUTION_ID=str(self.first.id),
        )
        request.user = self.user

        scoped = scope_queryset_to_active_institution(
            InstitutionMembership.objects.all(),
            request,
        )

        self.assertEqual(list(scoped), [self.first_membership])

    def test_campus_manager_queryset_scope_excludes_unassigned_campuses(self):
        assigned = Campus.objects.create(institution=self.first, name='Assigned')
        unassigned = Campus.objects.create(institution=self.first, name='Unassigned')
        MembershipCampus.objects.create(
            membership=self.first_membership,
            campus=assigned,
        )
        request = self.factory.get(
            '/api/v1/campuses/',
            HTTP_X_INSTITUTION_ID=str(self.first.id),
        )
        request.user = self.user

        scoped = scope_queryset_to_active_campuses(
            Campus.objects.all(),
            request,
            campus_lookup='pk',
        )

        self.assertEqual(list(scoped), [assigned])
        self.assertNotIn(unassigned, scoped)

    def test_role_permission_uses_database_membership_not_request_data(self):
        class CampusManagerOnly(HasInstitutionRole):
            allowed_roles = (InstitutionMembership.Role.CAMPUS_MANAGER,)

        request = self.factory.get(
            '/api/v1/resources/',
            HTTP_X_INSTITUTION_ID=str(self.first.id),
        )
        request.user = self.user
        request.data = {'role': InstitutionMembership.Role.INSTITUTION_ADMIN}

        self.assertTrue(CampusManagerOnly().has_permission(request, None))

        request = self.factory.get(
            '/api/v1/resources/',
            HTTP_X_INSTITUTION_ID=str(self.second.id),
        )
        request.user = self.user
        request.data = {'role': InstitutionMembership.Role.CAMPUS_MANAGER}

        self.assertFalse(CampusManagerOnly().has_permission(request, None))


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MembershipCampusModelTests(TestCase):
    def test_assignment_must_match_membership_institution(self):
        user = get_user_model().objects.create_user('manager@example.edu', 'test-password')
        first = Institution.objects.create(
            name='First University',
            status=Institution.Status.ACTIVE,
        )
        second = Institution.objects.create(
            name='Second University',
            status=Institution.Status.ACTIVE,
        )
        membership = InstitutionMembership.objects.create(
            user=user,
            institution=first,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        campus = Campus.objects.create(institution=second, name='Second Campus')

        assignment = MembershipCampus(membership=membership, campus=campus)

        with self.assertRaises(DjangoValidationError):
            assignment.full_clean()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class InstitutionHierarchyApiTests(TestCase):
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
        InstitutionMembership.objects.create(
            user=self.student,
            institution=self.first_institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.assigned_campus = Campus.objects.create(
            institution=self.first_institution,
            name='Assigned Campus',
        )
        self.unassigned_campus = Campus.objects.create(
            institution=self.first_institution,
            name='Unassigned Campus',
        )
        self.other_institution_campus = Campus.objects.create(
            institution=self.second_institution,
            name='Other Institution Campus',
        )
        MembershipCampus.objects.create(
            membership=self.manager_membership,
            campus=self.assigned_campus,
        )

    def test_campus_manager_only_sees_assigned_campuses_and_details(self):
        self.client.force_authenticate(self.manager)
        response = self.client.get(
            reverse('campus-list'),
            HTTP_X_INSTITUTION_ID=str(self.first_institution.id),
        )
        unassigned_detail = self.client.get(
            reverse('campus-detail', args=[self.unassigned_campus.id]),
            HTTP_X_INSTITUTION_ID=str(self.first_institution.id),
        )
        cross_tenant_detail = self.client.get(
            reverse('campus-detail', args=[self.other_institution_campus.id]),
            HTTP_X_INSTITUTION_ID=str(self.first_institution.id),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [campus['id'] for campus in response.data['results']],
            [str(self.assigned_campus.id)],
        )
        self.assertEqual(unassigned_detail.status_code, 404)
        self.assertEqual(cross_tenant_detail.status_code, 404)

    def test_pending_and_suspended_institutions_deny_tenant_api_access(self):
        self.client.force_authenticate(self.admin)
        url = reverse('campus-list')

        for status in (Institution.Status.PENDING, Institution.Status.SUSPENDED):
            with self.subTest(status=status):
                self.first_institution.status = status
                self.first_institution.save(update_fields=['status'])
                response = self.client.get(
                    url,
                    HTTP_X_INSTITUTION_ID=str(self.first_institution.id),
                )
                self.assertEqual(response.status_code, 404)

    def test_institution_admin_create_derives_tenant_and_rejects_managed_fields(self):
        self.client.force_authenticate(self.admin)
        url = reverse('campus-list')
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        forged = self.client.post(
            url,
            {
                'name': 'Forged Campus',
                'institution_id': str(self.second_institution.id),
                'role': InstitutionMembership.Role.INSTITUTION_ADMIN,
            },
            format='json',
            **headers,
        )
        created = self.client.post(
            url,
            {'name': 'New Campus', 'code': 'NEW'},
            format='json',
            **headers,
        )

        self.assertEqual(forged.status_code, 400)
        self.assertFalse(Campus.objects.filter(name='Forged Campus').exists())
        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            created.data['institution_id'],
            str(self.first_institution.id),
        )

    def test_campus_manager_cannot_create_campus_or_change_server_fields(self):
        self.client.force_authenticate(self.manager)
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        create = self.client.post(
            reverse('campus-list'),
            {'name': 'Unauthorized Campus'},
            format='json',
            **headers,
        )
        update = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'status': Campus.Status.INACTIVE},
            format='json',
            **headers,
        )

        self.assertEqual(create.status_code, 403)
        self.assertEqual(update.status_code, 400)
        self.manager_membership.refresh_from_db()
        self.assertEqual(
            self.manager_membership.role,
            InstitutionMembership.Role.CAMPUS_MANAGER,
        )
        self.assigned_campus.refresh_from_db()
        self.assertEqual(self.assigned_campus.status, Campus.Status.ACTIVE)

    def test_optional_campus_codes_allow_blanks_and_reject_duplicates(self):
        self.client.force_authenticate(self.admin)
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        first_blank = self.client.post(
            reverse('campus-list'),
            {'name': 'West Campus', 'code': ''},
            format='json',
            **headers,
        )
        second_blank = self.client.post(
            reverse('campus-list'),
            {'name': 'East Campus', 'code': ''},
            format='json',
            **headers,
        )
        first_code = self.client.post(
            reverse('campus-list'),
            {'name': 'North Campus', 'code': 'NORTH'},
            format='json',
            **headers,
        )
        duplicate_code = self.client.post(
            reverse('campus-list'),
            {'name': 'Duplicate Campus', 'code': 'NORTH'},
            format='json',
            **headers,
        )

        self.assertEqual(first_blank.status_code, 201, first_blank.data)
        self.assertEqual(second_blank.status_code, 201, second_blank.data)
        self.assertEqual(first_code.status_code, 201, first_code.data)
        self.assertEqual(duplicate_code.status_code, 400, duplicate_code.data)

    def test_building_list_and_create_are_limited_to_assigned_campus(self):
        assigned_building = Building.objects.create(
            campus=self.assigned_campus,
            name='Assigned Building',
        )
        outside_building = Building.objects.create(
            campus=self.unassigned_campus,
            name='Outside Building',
        )
        self.client.force_authenticate(self.manager)
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        listing = self.client.get(reverse('building-list'), **headers)
        outside_detail = self.client.get(
            reverse('building-detail', args=[outside_building.id]),
            **headers,
        )
        outside_create = self.client.post(
            reverse('building-list'),
            {'name': 'Unauthorized Building', 'campus_id': str(self.unassigned_campus.id)},
            format='json',
            **headers,
        )
        assigned_create = self.client.post(
            reverse('building-list'),
            {'name': 'New Building', 'campus_id': str(self.assigned_campus.id)},
            format='json',
            **headers,
        )

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(
            [building['id'] for building in listing.data['results']],
            [str(assigned_building.id)],
        )
        self.assertEqual(outside_detail.status_code, 404)
        self.assertEqual(outside_create.status_code, 404)
        self.assertEqual(assigned_create.status_code, 201, assigned_create.data)
        self.assertEqual(
            str(assigned_create.data['campus_id']),
            str(self.assigned_campus.id),
        )
        coded_building = self.client.post(
            reverse('building-list'),
            {
                'name': 'Coded Building',
                'code': 'B1',
                'campus_id': str(self.assigned_campus.id),
            },
            format='json',
            **headers,
        )
        duplicate_code = self.client.post(
            reverse('building-list'),
            {
                'name': 'Duplicate Coded Building',
                'code': 'B1',
                'campus_id': str(self.assigned_campus.id),
            },
            format='json',
            **headers,
        )
        self.assertEqual(coded_building.status_code, 201, coded_building.data)
        self.assertEqual(duplicate_code.status_code, 400, duplicate_code.data)

    def test_only_institution_admin_can_create_campus_assignments(self):
        second_manager = get_user_model().objects.create_user(
            'second-manager@example.edu',
            'test-password',
        )
        manager_membership = InstitutionMembership.objects.create(
            user=second_manager,
            institution=self.first_institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            reverse('campus-assignment-list'),
            {
                'membership_id': str(manager_membership.id),
                'campus_id': str(self.unassigned_campus.id),
            },
            format='json',
            **headers,
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(str(created.data['membership_id']), str(manager_membership.id))

        self.client.force_authenticate(self.manager)
        forbidden = self.client.post(
            reverse('campus-assignment-list'),
            {
                'membership_id': str(self.manager_membership.id),
                'campus_id': str(self.unassigned_campus.id),
            },
            format='json',
            **headers,
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_assignment_creation_rejects_other_tenant_ids(self):
        other_manager = get_user_model().objects.create_user(
            'other-manager@example.edu',
            'test-password',
        )
        other_membership = InstitutionMembership.objects.create(
            user=other_manager,
            institution=self.second_institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            reverse('campus-assignment-list'),
            {
                'membership_id': str(other_membership.id),
                'campus_id': str(self.other_institution_campus.id),
            },
            format='json',
            HTTP_X_INSTITUTION_ID=str(self.first_institution.id),
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            MembershipCampus.objects.filter(
                membership=other_membership,
                campus=self.other_institution_campus,
            ).exists()
        )

    def test_membership_list_is_admin_only_and_institution_scoped(self):
        outsider = get_user_model().objects.create_user(
            'outsider@example.edu',
            'test-password',
        )
        InstitutionMembership.objects.create(
            user=outsider,
            institution=self.second_institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        self.client.force_authenticate(self.admin)
        response = self.client.get(reverse('membership-list'), **headers)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 3)
        self.assertTrue(
            all(
                membership['institution_id'] == str(self.first_institution.id)
                for membership in response.data['results']
            )
        )

        self.client.force_authenticate(self.student)
        forbidden = self.client.get(reverse('membership-list'), **headers)
        self.assertEqual(forbidden.status_code, 403)
