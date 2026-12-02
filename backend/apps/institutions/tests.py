from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.test import APIRequestFactory

from .models import Institution, InstitutionMembership
from .permissions import (
    HasInstitutionRole,
    get_active_membership,
    scope_queryset_to_active_institution,
)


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


class InstitutionPermissionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('person@example.edu', 'test-password')
        self.first = Institution.objects.create(name='First University')
        self.second = Institution.objects.create(name='Second University')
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
