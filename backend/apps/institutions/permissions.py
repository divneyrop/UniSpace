from uuid import UUID

from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Campus, Institution, InstitutionMembership, MembershipCampus

ACTIVE_INSTITUTION_HEADER = 'X-Institution-ID'


def _normalize_institution_header(institution_id):
    if institution_id is None:
        return None
    normalized = str(institution_id).strip()
    return normalized or None


def resolve_active_membership(user, institution_id=None):
    memberships = InstitutionMembership.objects.filter(
        user=user,
        status=InstitutionMembership.Status.ACTIVE,
        institution__status=Institution.Status.ACTIVE,
    ).select_related('institution')

    institution_id = _normalize_institution_header(institution_id)
    if institution_id is not None:
        try:
            institution_id = UUID(institution_id)
        except ValueError:
            return None

        membership = InstitutionMembership.objects.filter(
            user=user,
            institution_id=institution_id,
        ).select_related('institution').first()
        if membership is None:
            return None
        if membership.institution.status != Institution.Status.ACTIVE:
            raise PermissionDenied('Institution is not active.')
        return (
            membership
            if membership.status == InstitutionMembership.Status.ACTIVE
            else None
        )

    matches = list(memberships[:2])
    return matches[0] if len(matches) == 1 else None


def get_active_membership(request):
    institution_id = _normalize_institution_header(
        request.headers.get(ACTIVE_INSTITUTION_HEADER)
    )
    if institution_id is not None:
        membership = resolve_active_membership(request.user, institution_id)
        if membership is None:
            raise NotFound('Institution not found.')
        return membership

    matches = list(
        InstitutionMembership.objects.filter(
            user=request.user,
            status=InstitutionMembership.Status.ACTIVE,
            institution__status=Institution.Status.ACTIVE,
        ).select_related('institution')[:2]
    )
    if not matches:
        raise PermissionDenied('An active institution membership is required.')
    if len(matches) > 1:
        raise ValidationError(
            {ACTIVE_INSTITUTION_HEADER: 'Select an institution you belong to.'}
        )
    return matches[0]


def scope_queryset_to_active_institution(
    queryset,
    request,
    institution_lookup='institution_id',
    membership=None,
):
    membership = membership or get_active_membership(request)
    return queryset.filter(**{institution_lookup: membership.institution_id})


def can_access_campus(membership, campus):
    if campus.institution_id != membership.institution_id:
        return False
    if membership.role != InstitutionMembership.Role.CAMPUS_MANAGER:
        return True
    return MembershipCampus.objects.filter(
        membership=membership,
        campus=campus,
    ).exists()


def scope_queryset_to_active_campuses(
    queryset,
    request,
    campus_lookup='campus_id',
    membership=None,
):
    membership = membership or get_active_membership(request)
    if membership.role != InstitutionMembership.Role.CAMPUS_MANAGER:
        return queryset

    assigned_campuses = MembershipCampus.objects.filter(
        membership=membership,
        campus__institution_id=membership.institution_id,
    ).values('campus_id')
    return queryset.filter(**{f'{campus_lookup}__in': assigned_campuses})


class HasInstitutionMembership(BasePermission):
    def has_permission(self, request, view):
        get_active_membership(request)
        return True


class HasInstitutionRole(BasePermission):
    allowed_roles = ()

    def has_permission(self, request, view):
        membership = get_active_membership(request)
        return membership.role in self.allowed_roles


class CanManageCampuses(BasePermission):
    def has_permission(self, request, view):
        membership = get_active_membership(request)
        if request.method in SAFE_METHODS:
            return True
        if request.method == 'POST':
            return membership.role == InstitutionMembership.Role.INSTITUTION_ADMIN
        return membership.role in (
            InstitutionMembership.Role.INSTITUTION_ADMIN,
            InstitutionMembership.Role.CAMPUS_MANAGER,
        )


class CanManageCampusResources(BasePermission):
    def has_permission(self, request, view):
        membership = get_active_membership(request)
        if request.method in SAFE_METHODS:
            return True
        return membership.role in (
            InstitutionMembership.Role.INSTITUTION_ADMIN,
            InstitutionMembership.Role.CAMPUS_MANAGER,
        )


class CanManageInstitutionCatalog(BasePermission):
    def has_permission(self, request, view):
        membership = get_active_membership(request)
        if request.method in SAFE_METHODS:
            return True
        return membership.role == InstitutionMembership.Role.INSTITUTION_ADMIN


class CanManageCampusAssignments(BasePermission):
    def has_permission(self, request, view):
        membership = get_active_membership(request)
        return membership.role == InstitutionMembership.Role.INSTITUTION_ADMIN


class CanManageMemberships(BasePermission):
    def has_permission(self, request, view):
        membership = get_active_membership(request)
        return membership.role == InstitutionMembership.Role.INSTITUTION_ADMIN


class IsPlatformAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_platform_admin
        )
