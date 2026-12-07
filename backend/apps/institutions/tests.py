import io
import re
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone as datetime_timezone
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import (
    ValidationError as DjangoValidationError,
)
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.test import APIClient, APIRequestFactory

from .invitations import invitation_token_hash
from .models import (
    Building,
    Campus,
    Institution,
    InstitutionInvitation,
    InstitutionInvitationEmailDelivery,
    InstitutionInvitationEvent,
    InstitutionMembership,
    MembershipCampus,
)
from .permissions import (
    HasInstitutionRole,
    get_active_membership,
    scope_queryset_to_active_campuses,
    scope_queryset_to_active_institution,
)
from .timezones import get_campus_timezone, to_campus_local


class CampusTimezoneTests(TestCase):
    def setUp(self):
        institution = Institution.objects.create(name='Timezone University')
        self.campus = Campus.objects.create(
            institution=institution,
            name='Timezone Campus',
            timezone='America/New_York',
        )

    def test_utc_instants_convert_to_campus_local_time_across_spring_dst(self):
        before_transition = to_campus_local(
            datetime(2026, 3, 8, 6, 30, tzinfo=datetime_timezone.utc),
            self.campus,
        )
        after_transition = to_campus_local(
            datetime(2026, 3, 8, 7, 30, tzinfo=datetime_timezone.utc),
            self.campus,
        )

        self.assertEqual(
            (before_transition.hour, before_transition.utcoffset()),
            (1, timedelta(hours=-5)),
        )
        self.assertEqual(
            (after_transition.hour, after_transition.utcoffset()),
            (3, timedelta(hours=-4)),
        )

    def test_fall_dst_repeated_local_hour_preserves_distinct_instants(self):
        first_occurrence = to_campus_local(
            datetime(2026, 11, 1, 5, 30, tzinfo=datetime_timezone.utc),
            self.campus,
        )
        second_occurrence = to_campus_local(
            datetime(2026, 11, 1, 6, 30, tzinfo=datetime_timezone.utc),
            self.campus,
        )

        self.assertEqual(first_occurrence.hour, 1)
        self.assertEqual(second_occurrence.hour, 1)
        self.assertEqual((first_occurrence.fold, second_occurrence.fold), (0, 1))
        self.assertNotEqual(first_occurrence.utcoffset(), second_occurrence.utcoffset())

    def test_missing_timezone_and_naive_datetimes_are_rejected(self):
        self.campus.timezone = None
        with self.assertRaises(DjangoValidationError):
            get_campus_timezone(self.campus)

        self.campus.timezone = 'America/New_York'
        with self.assertRaises(DjangoValidationError):
            to_campus_local(datetime(2026, 1, 1, 12), self.campus)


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
        outsider = Institution.objects.create(
            name='Outside University',
            status=Institution.Status.ACTIVE,
        )
        pending_outsider = Institution.objects.create(
            name='Pending Outside University',
            status=Institution.Status.PENDING,
        )
        suspended_outsider = Institution.objects.create(
            name='Suspended Outside University',
            status=Institution.Status.SUSPENDED,
        )
        for target in (outsider, pending_outsider, suspended_outsider):
            request = self.factory.get(
                '/api/v1/resources/',
                HTTP_X_INSTITUTION_ID=str(target.id),
            )
            request.user = self.user

            with self.assertRaises(NotFound):
                get_active_membership(request)

    def test_empty_institution_header_is_normalized(self):
        single_user = get_user_model().objects.create_user(
            'single@example.edu',
            'test-password',
        )
        InstitutionMembership.objects.create(
            user=single_user,
            institution=self.first,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        request = self.factory.get(
            '/api/v1/resources/',
            HTTP_X_INSTITUTION_ID='   ',
        )
        request.user = single_user

        resolved = get_active_membership(request)
        self.assertEqual(resolved.institution_id, self.first.id)

    def test_inactive_institutions_are_forbidden_independent_of_membership_status(self):
        request = self.factory.get(
            '/api/v1/resources/',
            HTTP_X_INSTITUTION_ID=str(self.first.id),
        )
        request.user = self.user

        for status in (Institution.Status.PENDING, Institution.Status.SUSPENDED):
            with self.subTest(status=status):
                self.first.status = status
                self.first.save(update_fields=['status'])

                for membership_status in (
                    InstitutionMembership.Status.ACTIVE,
                    InstitutionMembership.Status.SUSPENDED,
                ):
                    with self.subTest(membership_status=membership_status):
                        self.first_membership.status = membership_status
                        self.first_membership.save(update_fields=['status'])

                        with self.assertRaises(PermissionDenied):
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
        self.admin_membership = InstitutionMembership.objects.create(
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
                self.assertEqual(response.status_code, 403)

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
            {
                'name': 'New Campus',
                'code': 'NEW',
                'timezone': 'Africa/Nairobi',
            },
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
        self.assertEqual(created.data['timezone'], 'Africa/Nairobi')

    def test_campus_timezone_may_be_unset_but_must_be_valid_when_provided(self):
        self.client.force_authenticate(self.admin)
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        missing_timezone = self.client.post(
            reverse('campus-list'),
            {'name': 'Missing Timezone'},
            format='json',
            **headers,
        )
        invalid_timezone = self.client.post(
            reverse('campus-list'),
            {
                'name': 'Invalid Timezone',
                'timezone': 'Mars/Olympus',
            },
            format='json',
            **headers,
        )

        self.assertEqual(missing_timezone.status_code, 201, missing_timezone.data)
        self.assertIsNone(missing_timezone.data['timezone'])
        self.assertEqual(invalid_timezone.status_code, 400)
        self.assertIn('timezone', invalid_timezone.data)
        self.assertFalse(
            Campus.objects.filter(
                name='Invalid Timezone'
            ).exists()
        )

    def test_only_institution_admin_can_set_timezone_on_existing_campus(self):
        self.client.force_authenticate(self.manager)
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        manager_update = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'timezone': 'America/New_York'},
            format='json',
            **headers,
        )

        self.assertEqual(manager_update.status_code, 403)
        self.assigned_campus.refresh_from_db()
        self.assertIsNone(self.assigned_campus.timezone)

        self.client.force_authenticate(self.admin)
        admin_update = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'timezone': 'America/New_York'},
            format='json',
            **headers,
        )

        self.assertEqual(admin_update.status_code, 200, admin_update.data)
        self.assertEqual(admin_update.data['timezone'], 'America/New_York')
        self.assigned_campus.refresh_from_db()
        self.assertEqual(self.assigned_campus.timezone, 'America/New_York')
        clear_timezone = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'timezone': None},
            format='json',
            **headers,
        )

        self.assertEqual(clear_timezone.status_code, 400)
        self.assigned_campus.refresh_from_db()
        self.assertEqual(self.assigned_campus.timezone, 'America/New_York')

    def test_campus_timezone_locks_once_operational_records_exist(self):
        from datetime import timedelta
        from django.utils import timezone as dj_timezone
        from apps.bookings.models import Booking, MaintenanceRecord
        from apps.resources.models import Resource, ResourceType

        self.client.force_authenticate(self.admin)
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}

        self.assigned_campus.timezone = 'America/New_York'
        self.assigned_campus.save(update_fields=['timezone'])
        changed_before_records = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'timezone': 'Africa/Nairobi'},
            format='json',
            **headers,
        )
        self.assertEqual(changed_before_records.status_code, 200)

        building = Building.objects.create(
            campus=self.assigned_campus,
            name='Science Block',
        )
        resource_type = ResourceType.objects.create(name='Lecture Hall')
        resource = Resource.objects.create(
            building=building,
            resource_type=resource_type,
            name='Hall A',
        )
        start_at = dj_timezone.now() + timedelta(days=2)
        Booking.objects.create(
            resource=resource,
            requester_membership=self.admin_membership,
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            purpose='Lecture',
        )

        locked_by_booking = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'timezone': 'Europe/London'},
            format='json',
            **headers,
        )
        idempotent_same = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'timezone': 'Africa/Nairobi'},
            format='json',
            **headers,
        )
        self.assertEqual(locked_by_booking.status_code, 400)
        self.assertIn('timezone', locked_by_booking.data)
        self.assertEqual(idempotent_same.status_code, 200)
        self.assigned_campus.refresh_from_db()
        self.assertEqual(self.assigned_campus.timezone, 'Africa/Nairobi')

        self.unassigned_campus.timezone = 'Africa/Nairobi'
        self.unassigned_campus.save(update_fields=['timezone'])
        other_building = Building.objects.create(
            campus=self.unassigned_campus,
            name='Annex',
        )
        other_resource = Resource.objects.create(
            building=other_building,
            resource_type=resource_type,
            name='Annex Room',
        )
        maintenance = MaintenanceRecord(
            resource=other_resource,
            issue='AC service',
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            created_by=self.admin,
        )
        maintenance.save(
            _service_write_token=MaintenanceRecord._SERVICE_WRITE_TOKEN,
        )
        locked_by_maintenance = self.client.patch(
            reverse('campus-detail', args=[self.unassigned_campus.id]),
            {'timezone': 'UTC'},
            format='json',
            **headers,
        )
        self.assertEqual(locked_by_maintenance.status_code, 400)
        self.assertIn('timezone', locked_by_maintenance.data)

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
            {'name': 'Renamed by Manager'},
            format='json',
            **headers,
        )
        deactivate = self.client.post(
            reverse('campus-deactivate', args=[self.assigned_campus.id]),
            format='json',
            **headers,
        )

        self.assertEqual(create.status_code, 403)
        self.assertEqual(update.status_code, 403)
        self.assertEqual(deactivate.status_code, 403)
        self.manager_membership.refresh_from_db()
        self.assertEqual(
            self.manager_membership.role,
            InstitutionMembership.Role.CAMPUS_MANAGER,
        )
        self.assigned_campus.refresh_from_db()
        self.assertEqual(self.assigned_campus.status, Campus.Status.ACTIVE)

        self.client.force_authenticate(self.admin)
        admin_status_patch = self.client.patch(
            reverse('campus-detail', args=[self.assigned_campus.id]),
            {'status': Campus.Status.INACTIVE},
            format='json',
            **headers,
        )
        malformed_body = self.client.post(
            reverse('campus-list'),
            data=123,
            format='json',
            **headers,
        )
        self.assertEqual(admin_status_patch.status_code, 400)
        self.assertEqual(malformed_body.status_code, 400)

    def test_optional_campus_codes_allow_blanks_and_reject_duplicates(self):
        self.client.force_authenticate(self.admin)
        headers = {'HTTP_X_INSTITUTION_ID': str(self.first_institution.id)}
        first_blank = self.client.post(
            reverse('campus-list'),
            {
                'name': 'West Campus',
                'code': '',
                'timezone': 'Africa/Nairobi',
            },
            format='json',
            **headers,
        )
        second_blank = self.client.post(
            reverse('campus-list'),
            {
                'name': 'East Campus',
                'code': '',
                'timezone': 'Africa/Nairobi',
            },
            format='json',
            **headers,
        )
        first_code = self.client.post(
            reverse('campus-list'),
            {
                'name': 'North Campus',
                'code': 'NORTH',
                'timezone': 'Africa/Nairobi',
            },
            format='json',
            **headers,
        )
        duplicate_code = self.client.post(
            reverse('campus-list'),
            {
                'name': 'Duplicate Campus',
                'code': 'NORTH',
                'timezone': 'Africa/Nairobi',
            },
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


@override_settings(
    AUTH_PASSWORD_VALIDATORS=[],
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_BASE_URL='https://app.example.test',
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'],
)
class InstitutionInvitationApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        mail.outbox = []
        self.admin = get_user_model().objects.create_user(
            'admin@example.edu',
            'existing-password',
        )
        self.manager = get_user_model().objects.create_user(
            'manager@example.edu',
            'existing-password',
        )
        self.institution = Institution.objects.create(
            name='First University',
            status=Institution.Status.ACTIVE,
        )
        self.other_institution = Institution.objects.create(
            name='Other University',
            status=Institution.Status.ACTIVE,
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
        self.assigned_campus = Campus.objects.create(
            institution=self.institution,
            name='Assigned Campus',
        )
        self.unassigned_campus = Campus.objects.create(
            institution=self.institution,
            name='Unassigned Campus',
        )
        self.outside_campus = Campus.objects.create(
            institution=self.other_institution,
            name='Outside Campus',
        )
        MembershipCampus.objects.create(
            membership=self.manager_membership,
            campus=self.assigned_campus,
        )
        self.headers = {'HTTP_X_INSTITUTION_ID': str(self.institution.pk)}

    def _create_invitation(self, email, role, *, user=None, campus_ids=None):
        self.client.force_authenticate(user or self.admin)
        payload = {'email': email, 'role': role}
        if campus_ids is not None:
            payload['campus_ids'] = [str(campus_id) for campus_id in campus_ids]
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse('invitation-list'),
                payload,
                format='json',
                **self.headers,
            )
        self.assertEqual(response.status_code, 201, response.data)
        return InstitutionInvitation.objects.get(pk=response.data['id'])

    def _token_from_last_email(self):
        match = re.search(r'#invite=([^\s]+)', mail.outbox[-1].body)
        self.assertIsNotNone(match, mail.outbox[-1].body)
        return match.group(1)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.console.EmailBackend')
    def test_invitation_is_printed_by_console_email_backend_after_commit(self):
        self.client.force_authenticate(self.admin)
        output = io.StringIO()

        with redirect_stdout(output):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    reverse('invitation-list'),
                    {
                        'email': 'console.invitee@example.edu',
                        'role': InstitutionMembership.Role.STUDENT,
                    },
                    format='json',
                    **self.headers,
                )

        self.assertEqual(response.status_code, 201, response.data)
        email_output = output.getvalue()
        self.assertIn(
            'Subject: Invitation to join First University on UniSpace',
            email_output,
        )
        self.assertIn('To: console.invitee@example.edu', email_output)
        self.assertIn('https://app.example.test/#invite=', email_output)
        delivery = InstitutionInvitationEmailDelivery.objects.get(
            invitation__email='console.invitee@example.edu',
        )
        self.assertEqual(delivery.status, InstitutionInvitationEmailDelivery.Status.SENT)
        self.assertEqual(delivery.attempts, 1)
        self.assertIsNotNone(delivery.sent_at)

    def test_delivery_failure_is_visible_without_failing_invitation_creation(self):
        self.client.force_authenticate(self.admin)
        token_like_error = 'provider echoed token-like-value'
        with mock.patch(
            'apps.institutions.invitations.send_mail',
            side_effect=RuntimeError(token_like_error),
        ), self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse('invitation-list'),
                {
                    'email': 'failed.invitee@example.edu',
                    'role': InstitutionMembership.Role.STUDENT,
                },
                format='json',
                **self.headers,
            )

        self.assertEqual(response.status_code, 201, response.data)
        invitation = InstitutionInvitation.objects.get(
            email='failed.invitee@example.edu',
        )
        delivery = InstitutionInvitationEmailDelivery.objects.get(
            invitation=invitation,
        )
        self.assertEqual(invitation.status, InstitutionInvitation.Status.PENDING)
        self.assertEqual(delivery.status, InstitutionInvitationEmailDelivery.Status.FAILED)
        self.assertEqual(delivery.attempts, 1)
        self.assertEqual(delivery.last_error, 'RuntimeError')
        self.assertNotIn(token_like_error, delivery.last_error)
        self.assertFalse(hasattr(delivery, 'body'))
        self.assertFalse(hasattr(delivery, 'token'))

        listed = self.client.get(reverse('invitation-list'), **self.headers)
        failed_row = next(
            row for row in listed.data['results'] if row['id'] == str(invitation.pk)
        )
        self.assertEqual(failed_row['email_delivery_status'], 'failed')

    def test_resend_rotates_token_and_creates_a_new_delivery_attempt(self):
        self.client.force_authenticate(self.admin)
        with mock.patch(
            'apps.institutions.invitations.send_mail',
            side_effect=RuntimeError('temporary mail failure'),
        ), self.captureOnCommitCallbacks(execute=True):
            created = self.client.post(
                reverse('invitation-list'),
                {
                    'email': 'resend.invitee@example.edu',
                    'role': InstitutionMembership.Role.STUDENT,
                },
                format='json',
                **self.headers,
            )

        self.assertEqual(created.status_code, 201, created.data)
        invitation = InstitutionInvitation.objects.get(pk=created.data['id'])
        previous_hash = invitation.token_hash

        with self.captureOnCommitCallbacks(execute=True):
            resent = self.client.post(
                reverse('invitation-resend', args=[invitation.pk]),
                format='json',
                **self.headers,
            )

        invitation.refresh_from_db()
        deliveries = list(
            InstitutionInvitationEmailDelivery.objects.filter(
                invitation=invitation,
            ).order_by('created_at', 'id')
        )
        self.assertEqual(resent.status_code, 200, resent.data)
        self.assertEqual(len(deliveries), 2)
        self.assertNotEqual(invitation.token_hash, previous_hash)
        self.assertEqual(deliveries[0].status, InstitutionInvitationEmailDelivery.Status.FAILED)
        self.assertEqual(deliveries[1].status, InstitutionInvitationEmailDelivery.Status.SENT)
        listed = self.client.get(reverse('invitation-list'), **self.headers)
        resent_row = next(
            row for row in listed.data['results'] if row['id'] == str(invitation.pk)
        )
        self.assertEqual(resent_row['email_delivery_status'], 'sent')
        resent_token = self._token_from_last_email()
        self.assertNotEqual(invitation.token_hash, resent_token)

    def test_new_user_acceptance_creates_active_membership_atomically(self):
        invitation = self._create_invitation(
            'new.student@example.edu',
            InstitutionMembership.Role.STUDENT,
            user=self.manager,
            campus_ids=[self.assigned_campus.pk],
        )
        token = self._token_from_last_email()

        self.assertNotEqual(invitation.token_hash, token)
        self.assertEqual(
            list(invitation.events.values_list('event_type', flat=True)),
            [InstitutionInvitationEvent.Type.CREATED],
        )
        preview = self.client.post(
            reverse('invitation-preview'),
            {'token': token},
            format='json',
        )
        self.client.force_authenticate(None)
        accepted = self.client.post(
            reverse('invitation-accept'),
            {
                'token': token,
                'password': 'new-password',
                'first_name': 'New',
                'last_name': 'Student',
            },
            format='json',
        )

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data['email'], 'new.student@example.edu')
        self.assertEqual(accepted.status_code, 201, accepted.data)
        user = get_user_model().objects.get(email='new.student@example.edu')
        membership = InstitutionMembership.objects.get(
            user=user,
            institution=self.institution,
        )
        invitation.refresh_from_db()
        self.assertTrue(user.check_password('new-password'))
        self.assertIsNotNone(user.email_verified_at)
        self.assertEqual(membership.status, InstitutionMembership.Status.ACTIVE)
        self.assertEqual(membership.role, InstitutionMembership.Role.STUDENT)
        self.assertFalse(membership.campus_assignments.exists())
        self.assertEqual(invitation.status, InstitutionInvitation.Status.ACCEPTED)
        self.assertEqual(
            list(invitation.events.values_list('event_type', flat=True)),
            [
                InstitutionInvitationEvent.Type.CREATED,
                InstitutionInvitationEvent.Type.ACCEPTED,
            ],
        )
        self.assertEqual(
            self.client.post(
                reverse('invitation-accept'),
                {'token': token, 'password': 'another-password'},
                format='json',
            ).status_code,
            404,
        )

    def test_existing_user_must_authenticate_as_invited_account(self):
        invited_user = get_user_model().objects.create_user(
            'existing.student@example.edu',
            'preserved-password',
        )
        invited_membership = InstitutionMembership.objects.create(
            user=invited_user,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.INVITED,
        )
        invitation = self._create_invitation(
            invited_user.email,
            InstitutionMembership.Role.STUDENT,
        )
        token = self._token_from_last_email()

        self.client.force_authenticate(self.manager)
        wrong_account = self.client.post(
            reverse('invitation-accept'),
            {'token': token},
            format='json',
        )
        self.client.force_authenticate(invited_user)
        accepted = self.client.post(
            reverse('invitation-accept'),
            {'token': token},
            format='json',
        )

        self.assertEqual(wrong_account.status_code, 403)
        self.assertEqual(accepted.status_code, 201, accepted.data)
        invited_user.refresh_from_db()
        invited_membership.refresh_from_db()
        self.assertTrue(invited_user.check_password('preserved-password'))
        self.assertEqual(invited_membership.status, InstitutionMembership.Status.ACTIVE)

    def test_institution_admin_can_provision_a_campus_manager(self):
        invitation = self._create_invitation(
            'new.manager@example.edu',
            InstitutionMembership.Role.CAMPUS_MANAGER,
            campus_ids=[self.assigned_campus.pk, self.unassigned_campus.pk],
        )
        token = self._token_from_last_email()
        self.client.force_authenticate(None)
        accepted = self.client.post(
            reverse('invitation-accept'),
            {
                'token': token,
                'password': 'manager-password',
                'first_name': 'New',
                'last_name': 'Manager',
            },
            format='json',
        )

        self.assertEqual(accepted.status_code, 201, accepted.data)
        membership = InstitutionMembership.objects.get(
            user__email='new.manager@example.edu',
            institution=self.institution,
        )
        self.assertEqual(
            set(membership.campus_assignments.values_list('campus_id', flat=True)),
            {self.assigned_campus.pk, self.unassigned_campus.pk},
        )
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, InstitutionInvitation.Status.ACCEPTED)

    def test_platform_admin_can_invite_first_institution_admin_in_django_admin(self):
        platform_admin = get_user_model().objects.create_superuser(
            'platform@example.edu',
            'platform-password',
        )
        self.client.force_login(platform_admin)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse(
                    'admin:institutions_institution_invite_admin',
                    args=[self.institution.pk],
                ),
                {'email': 'first.admin@example.edu'},
            )

        self.assertEqual(response.status_code, 302)
        invitation = InstitutionInvitation.objects.get(
            email='first.admin@example.edu',
            institution=self.institution,
        )
        self.assertIsNone(invitation.invited_by_membership)
        self.assertFalse(
            InstitutionMembership.objects.filter(
                user__email='first.admin@example.edu',
                institution=self.institution,
            ).exists()
        )
        self.assertEqual(
            invitation.events.get().actor,
            platform_admin,
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_campus_manager_can_invite_only_allowed_roles_and_assigned_campuses(self):
        self.client.force_authenticate(self.manager)
        payload = {
            'email': 'new.lecturer@example.edu',
            'role': InstitutionMembership.Role.LECTURER,
            'campus_ids': [str(self.assigned_campus.pk)],
        }
        with self.captureOnCommitCallbacks(execute=True):
            allowed = self.client.post(
                reverse('invitation-list'),
                payload,
                format='json',
                **self.headers,
            )

        outside_campus = self.client.post(
            reverse('invitation-list'),
            {
                **payload,
                'email': 'outside@example.edu',
                'campus_ids': [str(self.unassigned_campus.pk)],
            },
            format='json',
            **self.headers,
        )
        cross_tenant = self.client.post(
            reverse('invitation-list'),
            {
                **payload,
                'email': 'cross-tenant@example.edu',
                'campus_ids': [str(self.outside_campus.pk)],
            },
            format='json',
            **self.headers,
        )
        restricted_role = self.client.post(
            reverse('invitation-list'),
            {
                **payload,
                'email': 'admin-invite@example.edu',
                'role': InstitutionMembership.Role.INSTITUTION_ADMIN,
            },
            format='json',
            **self.headers,
        )
        invitation = InstitutionInvitation.objects.get(email='new.lecturer@example.edu')
        hidden = self.client.get(
            reverse('invitation-list'),
            HTTP_X_INSTITUTION_ID=str(self.other_institution.pk),
        )

        self.assertEqual(allowed.status_code, 201, allowed.data)
        self.assertEqual(outside_campus.status_code, 404)
        self.assertEqual(cross_tenant.status_code, 404)
        self.assertEqual(restricted_role.status_code, 403)
        self.assertEqual(list(invitation.campuses.all()), [self.assigned_campus])
        self.assertEqual(hidden.status_code, 404)

    def test_duplicate_pending_invitation_is_conflicted_case_insensitively(self):
        self._create_invitation(
            'duplicate.student@example.edu',
            InstitutionMembership.Role.STUDENT,
        )
        duplicate = self.client.post(
            reverse('invitation-list'),
            {
                'email': 'Duplicate.Student@example.edu',
                'role': InstitutionMembership.Role.STUDENT,
            },
            format='json',
            **self.headers,
        )

        self.assertEqual(duplicate.status_code, 409, duplicate.data)
        self.assertEqual(
            InstitutionInvitation.objects.filter(
                institution=self.institution,
                email__iexact='duplicate.student@example.edu',
                status=InstitutionInvitation.Status.PENDING,
            ).count(),
            1,
        )

    def test_resend_rotates_token_and_revoke_invalidates_it(self):
        invitation = self._create_invitation(
            'resend.student@example.edu',
            InstitutionMembership.Role.STUDENT,
        )
        original_token = self._token_from_last_email()
        with self.captureOnCommitCallbacks(execute=True):
            resent = self.client.post(
                reverse('invitation-resend', args=[invitation.pk]),
                **self.headers,
            )
        new_token = self._token_from_last_email()
        old_preview = self.client.post(
            reverse('invitation-preview'),
            {'token': original_token},
            format='json',
        )
        new_preview = self.client.post(
            reverse('invitation-preview'),
            {'token': new_token},
            format='json',
        )

        self.assertEqual(resent.status_code, 200, resent.data)
        invitation.refresh_from_db()
        self.assertEqual(invitation_token_hash(new_token), invitation.token_hash)
        self.assertEqual(old_preview.status_code, 404)
        self.assertEqual(new_preview.status_code, 200)

        revoked = self.client.post(
            reverse('invitation-revoke', args=[invitation.pk]),
            **self.headers,
        )
        invalidated_preview = self.client.post(
            reverse('invitation-preview'),
            {'token': new_token},
            format='json',
        )
        invitation.refresh_from_db()
        self.assertEqual(revoked.status_code, 200, revoked.data)
        self.assertEqual(invitation.status, InstitutionInvitation.Status.REVOKED)
        self.assertEqual(invalidated_preview.status_code, 404)

    def test_student_cannot_post_invalid_invitation_data(self):
        student = get_user_model().objects.create_user(
            'invite-student@example.edu',
            'test-password',
        )
        InstitutionMembership.objects.create(
            user=student,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.client.force_authenticate(student)
        response = self.client.post(
            reverse('invitation-list'),
            {},
            format='json',
            HTTP_X_INSTITUTION_ID=str(self.institution.id),
        )
        self.assertEqual(response.status_code, 403)

    def test_expired_invitation_is_marked_and_cannot_be_accepted(self):
        invitation = self._create_invitation(
            'expired.student@example.edu',
            InstitutionMembership.Role.STUDENT,
        )
        token = self._token_from_last_email()
        invitation.expires_at = timezone.now() - timedelta(seconds=1)
        invitation.save(update_fields=['expires_at'])

        response = self.client.post(
            reverse('invitation-accept'),
            {'token': token, 'password': 'new-password'},
            format='json',
        )

        invitation.refresh_from_db()
        self.assertEqual(response.status_code, 410)
        self.assertEqual(invitation.status, InstitutionInvitation.Status.EXPIRED)
        self.assertTrue(
            invitation.events.filter(
                event_type=InstitutionInvitationEvent.Type.EXPIRED,
            ).exists()
        )
        self.assertFalse(
            get_user_model().objects.filter(email='expired.student@example.edu').exists()
        )
