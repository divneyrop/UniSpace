from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import OuterRef, Subquery
from django.db import transaction
from rest_framework import generics, mixins
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .invitations import (
    InvitationExpired,
    accept_invitation,
    expire_invitations,
    get_invitation_for_token,
    resend_invitation,
    revoke_invitation,
)
from .audit import record_audit_event
from .membership_admin import change_membership_role, change_membership_status
from .models import (
    AuditEvent,
    Building,
    Campus,
    Institution,
    InstitutionInvitation,
    InstitutionInvitationEmailDelivery,
    InstitutionMembership,
    MembershipCampus,
)
from .mixins import InstitutionAndCampusScopedQuerysetMixin, StatusActionMixin
from .permissions import (
    CanManageCampusAssignments,
    CanManageCampuses,
    CanManageCampusResources,
    CanManageInstitutionCatalog,
    CanManageMemberships,
    get_active_membership,
)
from .serializers import (
    AcceptInstitutionInvitationSerializer,
    BuildingSerializer,
    CampusAssignmentSerializer,
    CampusSerializer,
    InstitutionInvitationSerializer,
    InstitutionInvitationTokenSerializer,
    InstitutionSettingsSerializer,
    InstitutionMembershipSummarySerializer,
    InstitutionMembershipRoleUpdateSerializer,
    AuditEventSerializer,
)


class CampusListCreateView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.ListCreateAPIView,
):
    queryset = Campus.objects.select_related('institution')
    serializer_class = CampusSerializer
    permission_classes = [IsAuthenticated, CanManageCampuses]
    campus_lookup = 'pk'
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ['status']
    ordering_fields = ['name', 'created_at']
    search_fields = ['name', 'code', 'location']

    def perform_create(self, serializer):
        membership = get_active_membership(self.request)
        serializer.save(institution=membership.institution)


class InstitutionSettingsView(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    generics.GenericAPIView,
):
    serializer_class = InstitutionSettingsSerializer
    permission_classes = [IsAuthenticated, CanManageInstitutionCatalog]

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return Institution.objects.filter(pk=membership.institution_id)

    def get(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)

    def patch(self, request, *args, **kwargs):
        with transaction.atomic():
            instance = self.get_object()
            serializer = self.get_serializer(instance, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            changed_fields = [
                field
                for field, value in serializer.validated_data.items()
                if getattr(instance, field) != value
            ]
            if changed_fields:
                serializer.save()
                record_audit_event(
                    actor_user=request.user,
                    institution=instance,
                    action='institution.settings_updated',
                    object_type='institution',
                    object_id=instance.pk,
                    metadata={'institution_id': str(instance.pk)},
                )
            return Response(serializer.data)


class CampusDetailView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.RetrieveUpdateAPIView,
):
    queryset = Campus.objects.select_related('institution')
    serializer_class = CampusSerializer
    permission_classes = [IsAuthenticated, CanManageInstitutionCatalog]
    campus_lookup = 'pk'


class CampusStatusActionView(
    StatusActionMixin,
    InstitutionAndCampusScopedQuerysetMixin,
    generics.GenericAPIView,
):
    queryset = Campus.objects.select_related('institution')
    serializer_class = CampusSerializer
    permission_classes = [IsAuthenticated, CanManageInstitutionCatalog]
    campus_lookup = 'pk'


class CampusDeactivateView(CampusStatusActionView):
    target_status = Campus.Status.INACTIVE


class CampusActivateView(CampusStatusActionView):
    target_status = Campus.Status.ACTIVE


class BuildingListCreateView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.ListCreateAPIView,
):
    queryset = Building.objects.select_related('campus', 'campus__institution')
    serializer_class = BuildingSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
    institution_lookup = 'campus__institution_id'
    campus_lookup = 'campus_id'
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ['campus_id', 'status']
    ordering_fields = ['name', 'created_at']
    search_fields = ['name', 'code', 'description']


class BuildingDetailView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.RetrieveUpdateAPIView,
):
    queryset = Building.objects.select_related('campus', 'campus__institution')
    serializer_class = BuildingSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
    institution_lookup = 'campus__institution_id'
    campus_lookup = 'campus_id'


class BuildingStatusActionView(
    StatusActionMixin,
    InstitutionAndCampusScopedQuerysetMixin,
    generics.GenericAPIView,
):
    queryset = Building.objects.select_related('campus', 'campus__institution')
    serializer_class = BuildingSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
    institution_lookup = 'campus__institution_id'
    campus_lookup = 'campus_id'


class BuildingDeactivateView(BuildingStatusActionView):
    target_status = Building.Status.INACTIVE


class BuildingActivateView(BuildingStatusActionView):
    target_status = Building.Status.ACTIVE


class CampusAssignmentListCreateView(generics.ListCreateAPIView):
    serializer_class = CampusAssignmentSerializer
    permission_classes = [IsAuthenticated, CanManageCampusAssignments]

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return MembershipCampus.objects.filter(
            campus__institution_id=membership.institution_id,
        ).select_related('membership__user', 'campus')


class CampusAssignmentDetailView(generics.DestroyAPIView):
    serializer_class = CampusAssignmentSerializer
    permission_classes = [IsAuthenticated, CanManageCampusAssignments]

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return MembershipCampus.objects.filter(
            campus__institution_id=membership.institution_id,
        ).select_related('membership__user', 'campus')


class InstitutionMembershipListView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.ListAPIView,
):
    queryset = InstitutionMembership.objects.select_related(
        'user',
        'institution',
    ).prefetch_related('campus_assignments__campus')
    serializer_class = InstitutionMembershipSummarySerializer
    permission_classes = [IsAuthenticated, CanManageMemberships]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ['role', 'status']
    ordering_fields = ['joined_at', 'user__email']
    search_fields = ['user__email', 'user__first_name', 'user__last_name']


class InstitutionMembershipDetailView(
    mixins.RetrieveModelMixin,
    generics.GenericAPIView,
):
    queryset = InstitutionMembership.objects.select_related(
        'user',
        'institution',
    ).prefetch_related('campus_assignments__campus')
    serializer_class = InstitutionMembershipSummarySerializer
    permission_classes = [IsAuthenticated, CanManageMemberships]

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return self.queryset.filter(institution_id=membership.institution_id)

    def get(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)

    def patch(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = InstitutionMembershipRoleUpdateSerializer(
            instance,
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        actor_membership = get_active_membership(request)
        updated = change_membership_role(
            institution_id=actor_membership.institution_id,
            membership_id=instance.pk,
            role=serializer.validated_data['role'],
            actor_user=request.user,
        )
        return Response(InstitutionMembershipSummarySerializer(updated).data)


class InstitutionMembershipStatusActionView(APIView):
    permission_classes = [IsAuthenticated, CanManageMemberships]
    target_status = None

    def post(self, request, pk):
        if request.data:
            raise ValidationError('Membership status actions do not accept request fields.')
        actor_membership = get_active_membership(request)
        membership = change_membership_status(
            institution_id=actor_membership.institution_id,
            membership_id=pk,
            status=self.target_status,
            actor_user=request.user,
        )
        return Response(InstitutionMembershipSummarySerializer(membership).data)


class InstitutionMembershipSuspendView(InstitutionMembershipStatusActionView):
    target_status = InstitutionMembership.Status.SUSPENDED


class InstitutionMembershipReactivateView(InstitutionMembershipStatusActionView):
    target_status = InstitutionMembership.Status.ACTIVE


class AuditEventListView(generics.ListAPIView):
    serializer_class = AuditEventSerializer
    permission_classes = [IsAuthenticated, CanManageMemberships]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ['action', 'object_type', 'object_id']
    ordering_fields = ['created_at']
    ordering = ['-created_at']

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return AuditEvent.objects.filter(
            institution_id=membership.institution_id,
        ).select_related('actor_user')


class AuditEventDetailReadOnlyView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated, CanManageMemberships]


def _invitation_queryset_for_request(request):
    membership = get_active_membership(request)
    queryset = InstitutionInvitation.objects.filter(
        institution_id=membership.institution_id,
    )

    if membership.role == InstitutionMembership.Role.CAMPUS_MANAGER:
        assigned_campuses = MembershipCampus.objects.filter(
            membership=membership,
            campus__institution_id=membership.institution_id,
        ).values('campus_id')
        unassigned_campuses = Campus.objects.exclude(pk__in=assigned_campuses)
        invitations_with_unassigned_campuses = InstitutionInvitation.objects.filter(
            pk=OuterRef('pk'),
            campuses__in=unassigned_campuses,
        ).values('pk')
        queryset = queryset.filter(
            role__in=[
                InstitutionMembership.Role.STUDENT,
                InstitutionMembership.Role.LECTURER,
            ],
            campuses__in=assigned_campuses,
        ).exclude(
            pk__in=Subquery(invitations_with_unassigned_campuses),
        )
    elif membership.role != InstitutionMembership.Role.INSTITUTION_ADMIN:
        raise PermissionDenied('You cannot manage invitations for this institution.')

    queryset = queryset.distinct()
    expire_invitations(queryset)
    queryset = queryset.select_related(
        'institution',
        'invited_by_membership__user',
        'accepted_by',
        'revoked_by',
    )
    latest_delivery_status = InstitutionInvitationEmailDelivery.objects.filter(
        invitation_id=OuterRef('pk'),
    ).order_by('-created_at', '-id').values('status')[:1]
    return queryset.annotate(
        email_delivery_status=Subquery(latest_delivery_status),
    ).prefetch_related('campuses')


class CanManageInvitations(BasePermission):
    def has_permission(self, request, view):
        membership = get_active_membership(request)
        return membership.role in (
            InstitutionMembership.Role.INSTITUTION_ADMIN,
            InstitutionMembership.Role.CAMPUS_MANAGER,
        )


class InstitutionInvitationListCreateView(generics.ListCreateAPIView):
    serializer_class = InstitutionInvitationSerializer
    permission_classes = [IsAuthenticated, CanManageInvitations]

    def get_queryset(self):
        return _invitation_queryset_for_request(self.request)


class InstitutionInvitationActionView(APIView):
    permission_classes = [IsAuthenticated]

    def get_invitation(self, request, pk):
        try:
            return _invitation_queryset_for_request(request).get(pk=pk)
        except InstitutionInvitation.DoesNotExist as error:
            raise NotFound('Invitation not found.') from error


class InstitutionInvitationResendView(InstitutionInvitationActionView):
    def post(self, request, pk):
        invitation = self.get_invitation(request, pk)
        invitation = resend_invitation(
            invitation=invitation,
            actor=request.user,
        )
        if invitation is None:
            raise InvitationExpired()
        return Response(InstitutionInvitationSerializer(invitation).data)


class InstitutionInvitationRevokeView(InstitutionInvitationActionView):
    def post(self, request, pk):
        invitation = self.get_invitation(request, pk)
        invitation = revoke_invitation(
            invitation=invitation,
            actor=request.user,
        )
        if invitation is None:
            raise InvitationExpired()
        return Response(InstitutionInvitationSerializer(invitation).data)


class InstitutionInvitationPreviewView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = InstitutionInvitationTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data['token']
        invitation = get_invitation_for_token(token)
        return Response(
            {
                'email': invitation.email,
                'institution': {
                    'id': str(invitation.institution_id),
                    'name': invitation.institution.name,
                },
                'role': invitation.role,
                'role_display': invitation.get_role_display(),
                'expires_at': invitation.expires_at,
                'campuses': [
                    {'id': str(campus.pk), 'name': campus.name}
                    for campus in invitation.campuses.all()
                ],
            }
        )


class InstitutionInvitationAcceptView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = AcceptInstitutionInvitationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = accept_invitation(
            token=serializer.validated_data['token'],
            request_user=request.user,
            password=serializer.validated_data.get('password'),
            first_name=serializer.validated_data.get('first_name', ''),
            last_name=serializer.validated_data.get('last_name', ''),
        )
        return Response(
            {
                'membership_id': str(membership.pk),
                'institution_id': str(membership.institution_id),
                'role': membership.role,
                'status': membership.status,
            },
            status=201,
        )
