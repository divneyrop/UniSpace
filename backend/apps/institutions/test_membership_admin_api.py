from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .models import (
    AuditEvent,
    Campus,
    Institution,
    InstitutionMembership,
    MembershipCampus,
)
from .membership_admin import change_membership_role, change_membership_status
from rest_framework.exceptions import ValidationError


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MembershipAdminAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.institution = Institution.objects.create(
            name='Membership University',
            status=Institution.Status.ACTIVE,
        )
        self.admin = get_user_model().objects.create_user(
            'admin@example.edu', 'test-password',
        )
        self.admin_membership = InstitutionMembership.objects.create(
            user=self.admin,
            institution=self.institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.target = self.create_member(
            'target@example.edu', InstitutionMembership.Role.LECTURER,
        )
        self.headers = {'HTTP_X_INSTITUTION_ID': str(self.institution.pk)}

    def create_member(self, email, role, institution=None, status=None, user=None):
        user = user or get_user_model().objects.create_user(email, 'test-password')
        return InstitutionMembership.objects.create(
            user=user,
            institution=institution or self.institution,
            role=role,
            status=status or InstitutionMembership.Status.ACTIVE,
        )

    def authenticate(self, user=None, institution=None):
        self.client.force_authenticate(user or self.admin)
        institution = institution or self.institution
        return {'HTTP_X_INSTITUTION_ID': str(institution.pk)}

    def url(self, membership=None):
        return reverse('membership-detail', kwargs={'pk': (membership or self.target).pk})

    def test_detail_is_scoped_to_active_institution(self):
        response = self.client.get(self.url(), **self.authenticate())
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['user_email'], 'target@example.edu')
        self.assertEqual(response.data['role'], InstitutionMembership.Role.LECTURER)
        self.assertEqual(response.data['campus_assignments'], [])

        other_institution = Institution.objects.create(
            name='Other University', status=Institution.Status.ACTIVE,
        )
        other_member = self.create_member(
            'other@example.edu', InstitutionMembership.Role.STUDENT, other_institution,
        )
        response = self.client.get(
            self.url(other_member), **self.authenticate(),
        )
        self.assertEqual(response.status_code, 404)

    def test_role_change_writes_one_audit_event_with_before_and_after_values(self):
        response = self.client.patch(
            self.url(),
            {'role': InstitutionMembership.Role.CAMPUS_MANAGER},
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['role'], InstitutionMembership.Role.CAMPUS_MANAGER)
        event = AuditEvent.objects.get(action='membership.role_changed')
        self.assertEqual(event.actor_user, self.admin)
        self.assertEqual(event.institution, self.institution)
        self.assertEqual(event.object_id, self.target.pk)
        self.assertEqual(event.metadata, {
            'target_email': 'target@example.edu',
            'from_role': InstitutionMembership.Role.LECTURER,
            'to_role': InstitutionMembership.Role.CAMPUS_MANAGER,
        })
        self.assertEqual(AuditEvent.objects.count(), 1)

    def test_demoting_campus_manager_removes_assignments(self):
        manager = self.create_member('manager@example.edu', InstitutionMembership.Role.CAMPUS_MANAGER)
        campus = Campus.objects.create(institution=self.institution, name='North Campus')
        assignment = MembershipCampus.objects.create(membership=manager, campus=campus)

        response = self.client.patch(
            self.url(manager),
            {'role': InstitutionMembership.Role.STUDENT},
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(MembershipCampus.objects.filter(pk=assignment.pk).exists())

    def test_last_admin_cannot_be_demoted_but_can_after_another_admin_is_added(self):
        with self.assertRaises(ValidationError) as caught:
            change_membership_role(
                institution_id=self.institution.pk,
                membership_id=self.admin_membership.pk,
                role=InstitutionMembership.Role.LECTURER,
                actor_user=self.target.user,
            )
        self.assertEqual(caught.exception.detail['code'], 'last_institution_admin')

        another_admin = self.create_member(
            'another-admin@example.edu', InstitutionMembership.Role.INSTITUTION_ADMIN,
        )
        response = self.client.patch(
            self.url(another_admin),
            {'role': InstitutionMembership.Role.LECTURER},
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_self_role_change_and_self_suspension_are_rejected_without_audit(self):
        response = self.client.patch(
            self.url(self.admin_membership),
            {'role': InstitutionMembership.Role.STUDENT},
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'self_administration_not_allowed')
        response = self.client.post(
            reverse('membership-suspend', kwargs={'pk': self.admin_membership.pk}),
            {},
            format='json',
            **self.authenticate(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'self_administration_not_allowed')
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_suspend_denies_next_tenant_request_and_reactivate_restores_access(self):
        campus = Campus.objects.create(institution=self.institution, name='North Campus')
        manager = self.create_member('manager@example.edu', InstitutionMembership.Role.CAMPUS_MANAGER)
        assignment = MembershipCampus.objects.create(membership=manager, campus=campus)

        suspend_url = reverse('membership-suspend', kwargs={'pk': manager.pk})
        response = self.client.post(suspend_url, {}, format='json', **self.authenticate())
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], InstitutionMembership.Status.SUSPENDED)
        event = AuditEvent.objects.get(action='membership.suspended')
        self.assertEqual(event.metadata, {
            'target_email': 'manager@example.edu',
            'from_status': InstitutionMembership.Status.ACTIVE,
            'to_status': InstitutionMembership.Status.SUSPENDED,
        })

        self.client.force_authenticate(manager.user)
        response = self.client.get(reverse('campus-list'), **self.headers)
        self.assertNotEqual(response.status_code, 200)

        self.client.force_authenticate(self.admin)
        response = self.client.post(
            reverse('membership-reactivate', kwargs={'pk': manager.pk}),
            {}, format='json', **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['status'], InstitutionMembership.Status.ACTIVE)
        self.assertTrue(MembershipCampus.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(AuditEvent.objects.filter(object_id=manager.pk).count(), 2)

    def test_invited_membership_cannot_be_suspended_or_reactivated(self):
        invited = self.create_member(
            'invited@example.edu', InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.INVITED,
        )
        for action in ('membership-suspend', 'membership-reactivate'):
            response = self.client.post(
                reverse(action, kwargs={'pk': invited.pk}),
                {}, format='json', **self.authenticate(),
            )
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data['code'], 'invitation_required')
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_last_admin_cannot_be_suspended(self):
        with self.assertRaises(ValidationError) as caught:
            change_membership_status(
                institution_id=self.institution.pk,
                membership_id=self.admin_membership.pk,
                status=InstitutionMembership.Status.SUSPENDED,
                actor_user=self.target.user,
            )
        self.assertEqual(caught.exception.detail['code'], 'last_institution_admin')

        another_admin = self.create_member(
            'another-admin@example.edu', InstitutionMembership.Role.INSTITUTION_ADMIN,
        )
        response = self.client.post(
            reverse('membership-suspend', kwargs={'pk': another_admin.pk}),
            {}, format='json', **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_invalid_role_and_managed_fields_are_rejected(self):
        for payload in (
            {'role': 'platform_admin'},
            {'role': InstitutionMembership.Role.STUDENT, 'status': InstitutionMembership.Status.SUSPENDED},
            {'role': InstitutionMembership.Role.STUDENT, 'user': str(self.target.user_id)},
            {'role': InstitutionMembership.Role.STUDENT, 'institution': str(self.institution.pk)},
            {'role': InstitutionMembership.Role.STUDENT, 'joined_at': '2026-01-01T00:00:00Z'},
            {'role': InstitutionMembership.Role.STUDENT, 'campus_assignments': []},
        ):
            response = self.client.patch(
                self.url(), payload, format='json', **self.authenticate(),
            )
            self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_status_action_rejects_request_fields(self):
        response = self.client.post(
            reverse('membership-suspend', kwargs={'pk': self.target.pk}),
            {'reason': 'not supported'}, format='json', **self.authenticate(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_non_admin_roles_and_platform_admin_without_membership_are_forbidden(self):
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 401)
        for role in (
            InstitutionMembership.Role.CAMPUS_MANAGER,
            InstitutionMembership.Role.LECTURER,
            InstitutionMembership.Role.STUDENT,
        ):
            actor = self.create_member(f'{role}@example.edu', role)
            self.client.force_authenticate(actor.user)
            for response in (
                self.client.get(self.url(), **self.headers),
                self.client.patch(self.url(), {'role': InstitutionMembership.Role.STUDENT}, format='json', **self.headers),
                self.client.post(reverse('membership-suspend', kwargs={'pk': self.target.pk}), {}, format='json', **self.headers),
                self.client.post(reverse('membership-reactivate', kwargs={'pk': self.target.pk}), {}, format='json', **self.headers),
                self.client.get(reverse('audit-event-list'), **self.headers),
            ):
                self.assertEqual(response.status_code, 403)

        platform_admin = get_user_model().objects.create_user(
            'platform@example.edu', 'test-password', is_platform_admin=True,
        )
        self.client.force_authenticate(platform_admin)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 403)

    def test_audit_list_is_tenant_scoped_filtered_and_newest_first(self):
        other_institution = Institution.objects.create(
            name='Other University', status=Institution.Status.ACTIVE,
        )
        older = AuditEvent.objects.create(
            actor_user=self.admin,
            institution=self.institution,
            action='membership.suspended',
            object_type='institution_membership',
            object_id=self.target.pk,
            metadata={'target_email': self.target.user.email},
        )
        newer = AuditEvent.objects.create(
            actor_user=self.admin,
            institution=self.institution,
            action='membership.reactivated',
            object_type='institution_membership',
            object_id=self.target.pk,
            metadata={'target_email': self.target.user.email},
        )
        AuditEvent.objects.create(
            actor_user=self.admin,
            institution=other_institution,
            action='membership.role_changed',
            object_type='institution_membership',
            object_id=self.target.pk,
            metadata={},
        )
        response = self.client.get(
            reverse('audit-event-list'), **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['count'], 2)
        self.assertEqual([row['id'] for row in response.data['results']], [str(newer.pk), str(older.pk)])
        self.assertEqual(response.data['results'][0]['actor_email'], self.admin.email)

        response = self.client.get(
            reverse('audit-event-list'),
            {'action': 'membership.suspended', 'object_type': 'institution_membership', 'object_id': str(self.target.pk)},
            **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['id'], str(older.pk))

    def test_audit_write_failure_rolls_back_membership_change(self):
        with patch('apps.institutions.membership_admin.record_audit_event', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.client.patch(
                    self.url(),
                    {'role': InstitutionMembership.Role.STUDENT},
                    format='json', **self.authenticate(),
                )
        self.target.refresh_from_db()
        self.assertEqual(self.target.role, InstitutionMembership.Role.LECTURER)
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_settings_patch_writes_one_non_sensitive_audit_event(self):
        response = self.client.patch(
            reverse('institution-settings', kwargs={'pk': self.institution.pk}),
            {'name': 'Updated University'}, format='json', **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200, response.data)
        event = AuditEvent.objects.get(action='institution.settings_updated')
        self.assertEqual(event.institution, self.institution)
        self.assertEqual(event.actor_user, self.admin)
        self.assertEqual(event.metadata, {'institution_id': str(self.institution.pk)})

        response = self.client.patch(
            reverse('institution-settings', kwargs={'pk': self.institution.pk}),
            {}, format='json', **self.authenticate(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AuditEvent.objects.filter(action='institution.settings_updated').count(), 1)

    def test_settings_audit_failure_rolls_back_settings_change(self):
        with patch('apps.institutions.views.record_audit_event', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.client.patch(
                    reverse('institution-settings', kwargs={'pk': self.institution.pk}),
                    {'name': 'Should Roll Back'}, format='json', **self.authenticate(),
                )
        self.institution.refresh_from_db()
        self.assertEqual(self.institution.name, 'Membership University')
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_audit_events_reject_model_update_and_delete_and_have_no_write_routes(self):
        event = AuditEvent.objects.create(
            actor_user=self.admin,
            institution=self.institution,
            action='membership.suspended',
            object_type='institution_membership',
            object_id=self.target.pk,
            metadata={},
        )
        event.action = 'changed'
        with self.assertRaises(Exception):
            event.save()
        with self.assertRaises(Exception):
            event.delete()
        with self.assertRaises(Exception):
            AuditEvent.objects.filter(pk=event.pk).delete()
        with self.assertRaises(Exception):
            AuditEvent.objects.filter(pk=event.pk).update(action='changed')

        list_url = reverse('audit-event-list')
        self.assertEqual(self.client.patch(list_url, {}, format='json', **self.authenticate()).status_code, 405)
        self.assertEqual(self.client.delete(list_url, **self.authenticate()).status_code, 405)
        detail_url = f'{list_url}{event.pk}/'
        self.assertEqual(self.client.patch(detail_url, {}, format='json', **self.authenticate()).status_code, 405)
        self.assertEqual(self.client.delete(detail_url, **self.authenticate()).status_code, 405)

    def test_actor_deletion_preserves_event_and_sets_actor_null(self):
        departing_user = get_user_model().objects.create_user(
            'departing@example.edu', 'test-password',
        )
        event = AuditEvent.objects.create(
            actor_user=departing_user,
            institution=self.institution,
            action='membership.role_changed',
            object_type='institution_membership',
            object_id=self.target.pk,
            metadata={},
        )
        departing_user.delete()
        event.refresh_from_db()
        self.assertIsNone(event.actor_user)
