from django.db.models import Q
from django_filters import rest_framework as filters
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics
from rest_framework.exceptions import NotFound
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated, SAFE_METHODS

from apps.institutions.mixins import (
    InstitutionAndCampusScopedQuerysetMixin,
    StatusActionMixin,
)
from apps.institutions.permissions import (
    CanManageCampusResources,
    CanManageInstitutionCatalog,
    get_active_membership,
)

from .models import Resource, ResourceFeature, ResourceType
from .serializers import ResourceFeatureSerializer, ResourceSerializer, ResourceTypeSerializer


class ResourceFilter(filters.FilterSet):
    campus_id = filters.UUIDFilter(field_name='building__campus_id')
    building_id = filters.UUIDFilter(field_name='building_id')
    resource_type_id = filters.UUIDFilter(field_name='resource_type_id')
    capacity_min = filters.NumberFilter(field_name='capacity', lookup_expr='gte')
    capacity_max = filters.NumberFilter(field_name='capacity', lookup_expr='lte')
    feature_id = filters.UUIDFilter(field_name='features__id')
    status = filters.ChoiceFilter(
        choices=Resource.Status.choices,
        method='filter_status',
    )

    class Meta:
        model = Resource
        fields = []

    def filter_status(self, queryset, name, value):
        queryset = queryset.filter(**{name: value})
        if value == Resource.Status.ACTIVE:
            queryset = queryset.filter(
                building__status='active',
                building__campus__status='active',
            )
        return queryset


class ResourceTypeListCreateView(generics.ListCreateAPIView):
    queryset = ResourceType.objects.select_related('institution')
    serializer_class = ResourceTypeSerializer
    permission_classes = [IsAuthenticated, CanManageInstitutionCatalog]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ['is_active']
    ordering_fields = ['name', 'created_at']
    search_fields = ['name', 'description']

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return super().get_queryset().filter(
            Q(institution__isnull=True)
            | Q(institution_id=membership.institution_id),
        )

    def perform_create(self, serializer):
        membership = get_active_membership(self.request)
        serializer.save(institution=membership.institution)


class ResourceTypeDetailView(generics.RetrieveUpdateAPIView):
    queryset = ResourceType.objects.select_related('institution')
    serializer_class = ResourceTypeSerializer
    permission_classes = [IsAuthenticated, CanManageInstitutionCatalog]

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return super().get_queryset().filter(
            Q(institution__isnull=True)
            | Q(institution_id=membership.institution_id),
        )

    def get_object(self):
        instance = super().get_object()
        if self.request.method not in SAFE_METHODS and instance.institution_id is None:
            raise NotFound('Resource type not found.')
        return instance


class ResourceFeatureListCreateView(generics.ListCreateAPIView):
    queryset = ResourceFeature.objects.select_related('institution')
    serializer_class = ResourceFeatureSerializer
    permission_classes = [IsAuthenticated, CanManageInstitutionCatalog]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    ordering_fields = ['name', 'created_at']
    search_fields = ['name', 'description']

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return super().get_queryset().filter(
            institution_id=membership.institution_id,
        )

    def perform_create(self, serializer):
        membership = get_active_membership(self.request)
        serializer.save(institution=membership.institution)


class ResourceFeatureDetailView(generics.RetrieveUpdateAPIView):
    queryset = ResourceFeature.objects.select_related('institution')
    serializer_class = ResourceFeatureSerializer
    permission_classes = [IsAuthenticated, CanManageInstitutionCatalog]

    def get_queryset(self):
        membership = get_active_membership(self.request)
        return super().get_queryset().filter(
            institution_id=membership.institution_id,
        )


class ResourceListCreateView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.ListCreateAPIView,
):
    queryset = Resource.objects.select_related(
        'building',
        'building__campus',
        'building__campus__institution',
        'resource_type',
    ).prefetch_related('features')
    serializer_class = ResourceSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
    institution_lookup = 'building__campus__institution_id'
    campus_lookup = 'building__campus_id'
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_class = ResourceFilter
    ordering_fields = ['name', 'capacity', 'created_at']
    search_fields = ['name', 'description', 'building__name', 'building__campus__name']


class ResourceDetailView(
    InstitutionAndCampusScopedQuerysetMixin,
    generics.RetrieveUpdateAPIView,
):
    queryset = Resource.objects.select_related(
        'building',
        'building__campus',
        'building__campus__institution',
        'resource_type',
    ).prefetch_related('features')
    serializer_class = ResourceSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
    institution_lookup = 'building__campus__institution_id'
    campus_lookup = 'building__campus_id'


class ResourceStatusActionView(
    StatusActionMixin,
    InstitutionAndCampusScopedQuerysetMixin,
    generics.GenericAPIView,
):
    queryset = Resource.objects.select_related(
        'building',
        'building__campus',
        'building__campus__institution',
        'resource_type',
    ).prefetch_related('features')
    serializer_class = ResourceSerializer
    permission_classes = [IsAuthenticated, CanManageCampusResources]
    institution_lookup = 'building__campus__institution_id'
    campus_lookup = 'building__campus_id'


class ResourceDeactivateView(ResourceStatusActionView):
    target_status = Resource.Status.INACTIVE


class ResourceActivateView(ResourceStatusActionView):
    target_status = Resource.Status.ACTIVE
