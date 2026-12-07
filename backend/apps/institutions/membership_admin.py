from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from .audit import record_audit_event
from .models import Institution, InstitutionMembership, MembershipCampus


def _membership_or_404(institution, membership_id):
    try:
        return InstitutionMembership.objects.select_for_update().select_related(
            'user',
            'institution',
        ).get(pk=membership_id, institution=institution)
    except InstitutionMembership.DoesNotExist as error:
        raise NotFound('Membership not found.') from error


def _guard_last_active_admin(membership):
    if (
        membership.role == InstitutionMembership.Role.INSTITUTION_ADMIN
        and membership.status == InstitutionMembership.Status.ACTIVE
        and not InstitutionMembership.objects.filter(
            institution_id=membership.institution_id,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        ).exclude(pk=membership.pk).exists()
    ):
        raise ValidationError({
            'detail': 'The last active Institution Admin cannot be demoted or suspended.',
            'code': 'last_institution_admin',
        })


def change_membership_role(*, institution_id, membership_id, role, actor_user):
    with transaction.atomic():
        institution = Institution.objects.select_for_update().get(pk=institution_id)
        membership = _membership_or_404(institution, membership_id)
        if role == membership.role:
            return membership
        if membership.user_id == actor_user.pk:
            raise ValidationError({
                'detail': 'An administrator cannot change their own role.',
                'code': 'self_administration_not_allowed',
            })
        _guard_last_active_admin(membership)

        previous_role = membership.role
        membership.role = role
        membership.save(update_fields=['role'])
        if (
            previous_role == InstitutionMembership.Role.CAMPUS_MANAGER
            and role != InstitutionMembership.Role.CAMPUS_MANAGER
        ):
            MembershipCampus.objects.filter(membership=membership).delete()

        record_audit_event(
            actor_user=actor_user,
            institution=institution,
            action='membership.role_changed',
            object_type='institution_membership',
            object_id=membership.pk,
            metadata={
                'target_email': membership.user.email,
                'from_role': previous_role,
                'to_role': role,
            },
        )
        return membership


def change_membership_status(*, institution_id, membership_id, status, actor_user):
    with transaction.atomic():
        institution = Institution.objects.select_for_update().get(pk=institution_id)
        membership = _membership_or_404(institution, membership_id)
        if membership.status == InstitutionMembership.Status.INVITED:
            raise ValidationError({
                'detail': 'Invited memberships must be accepted before status changes.',
                'code': 'invitation_required',
            })

        expected_status = (
            InstitutionMembership.Status.ACTIVE
            if status == InstitutionMembership.Status.SUSPENDED
            else InstitutionMembership.Status.SUSPENDED
        )
        if membership.status != expected_status:
            raise ValidationError({
                'detail': 'The membership is not in a state that allows this action.',
                'code': 'invalid_membership_transition',
            })
        if (
            status == InstitutionMembership.Status.SUSPENDED
            and membership.user_id == actor_user.pk
        ):
            raise ValidationError({
                'detail': 'An administrator cannot suspend their own membership.',
                'code': 'self_administration_not_allowed',
            })
        if status == InstitutionMembership.Status.SUSPENDED:
            _guard_last_active_admin(membership)

        previous_status = membership.status
        membership.status = status
        membership.save(update_fields=['status'])
        action = (
            'membership.suspended'
            if status == InstitutionMembership.Status.SUSPENDED
            else 'membership.reactivated'
        )
        record_audit_event(
            actor_user=actor_user,
            institution=institution,
            action=action,
            object_type='institution_membership',
            object_id=membership.pk,
            metadata={
                'target_email': membership.user.email,
                'from_status': previous_status,
                'to_status': status,
            },
        )
        return membership
