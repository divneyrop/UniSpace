from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Institution, InstitutionMembership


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
