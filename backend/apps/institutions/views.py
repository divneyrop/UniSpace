from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated

from .models import Building, Campus, InstitutionMembership, MembershipCampus
from .mixins import InstitutionAndCampusScopedQuerysetMixin, StatusActionMixin
from .permissions import (
    CanManageCampusAssignments,
    CanManageCampuses,
    CanManageCampusResources,
    get_active_membership,
)
from .serializers import (
    BuildingSerializer,
    CampusAssignmentSerializer,
    CampusSerializer,
    InstitutionMembershipSummarySerializer,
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


class CampusDetailView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.RetrieveUpdateAPIView,
):
    queryset = Campus.objects.select_related('institution')
    serializer_class = CampusSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
    campus_lookup = 'pk'


class CampusStatusActionView(
    StatusActionMixin,
    InstitutionAndCampusScopedQuerysetMixin,
    generics.GenericAPIView,
):
    queryset = Campus.objects.select_related('institution')
    serializer_class = CampusSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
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
    permission_classes = [IsAuthenticated, CanManageCampusAssignments]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ['role', 'status']
    ordering_fields = ['joined_at', 'user__email']
    search_fields = ['user__email', 'user__first_name', 'user__last_name']
