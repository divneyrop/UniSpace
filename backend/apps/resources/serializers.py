from rest_framework import serializers
from rest_framework.exceptions import NotFound

from apps.institutions.models import Building, Campus
from apps.institutions.permissions import can_access_campus, get_active_membership
from apps.institutions.serializers import RejectManagedInputMixin

from .models import Resource, ResourceFeature, ResourceType


class ResourceTypeSerializer(RejectManagedInputMixin, serializers.ModelSerializer):
    institution_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = ResourceType
        fields = [
            'id',
            'institution_id',
            'name',
            'description',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'institution_id', 'created_at', 'updated_at']

    def validate(self, attrs):
        name = attrs.get('name')
        if name is not None:
            membership = get_active_membership(self.context['request'])
            existing = ResourceType.objects.filter(
                institution_id=membership.institution_id,
                name__iexact=name.strip(),
            )
            if self.instance is not None:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError(
                    {'name': 'A resource type with this name already exists.'}
                )
        return attrs


class ResourceFeatureSerializer(RejectManagedInputMixin, serializers.ModelSerializer):
    institution_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = ResourceFeature
        fields = [
            'id',
            'institution_id',
            'name',
            'description',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'institution_id', 'created_at', 'updated_at']

    def validate(self, attrs):
        name = attrs.get('name')
        if name is not None:
            membership = get_active_membership(self.context['request'])
            existing = ResourceFeature.objects.filter(
                institution_id=membership.institution_id,
                name__iexact=name.strip(),
            )
            if self.instance is not None:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError(
                    {'name': 'A resource feature with this name already exists.'}
                )
        return attrs


class CampusSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Campus
        fields = ['id', 'name', 'status']


class BuildingSummarySerializer(serializers.ModelSerializer):
    campus = CampusSummarySerializer(read_only=True)

    class Meta:
        model = Building
        fields = ['id', 'name', 'campus']


class ResourceTypeSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceType
        fields = ['id', 'name']


class ResourceFeatureSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceFeature
        fields = ['id', 'name']


class ResourceSerializer(RejectManagedInputMixin, serializers.ModelSerializer):
    institution_id = serializers.UUIDField(
        source='building.campus.institution_id',
        read_only=True,
    )
    building = BuildingSummarySerializer(read_only=True)
    building_id = serializers.PrimaryKeyRelatedField(
        queryset=Building.objects.all(),
        source='building',
    )
    resource_type = ResourceTypeSummarySerializer(read_only=True)
    resource_type_id = serializers.PrimaryKeyRelatedField(
        queryset=ResourceType.objects.all(),
        source='resource_type',
    )
    features = ResourceFeatureSummarySerializer(many=True, read_only=True)
    feature_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=ResourceFeature.objects.all(),
        source='features',
        required=False,
    )

    class Meta:
        model = Resource
        fields = [
            'id',
            'institution_id',
            'building',
            'building_id',
            'resource_type',
            'resource_type_id',
            'features',
            'feature_ids',
            'name',
            'description',
            'capacity',
            'status',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'institution_id',
            'building',
            'resource_type',
            'features',
            'status',
            'created_at',
            'updated_at',
        ]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            fields['building_id'].read_only = True
        return fields

    def validate_building_id(self, building):
        membership = get_active_membership(self.context['request'])
        if not can_access_campus(membership, building.campus):
            raise NotFound('Building not found.')
        if building.status != Building.Status.ACTIVE:
            raise serializers.ValidationError('Resources require an active building.')
        return building

    def validate_resource_type_id(self, resource_type):
        membership = get_active_membership(self.context['request'])
        if (
            resource_type.institution_id is not None
            and resource_type.institution_id != membership.institution_id
        ):
            raise NotFound('Resource type not found.')
        if not resource_type.is_active:
            raise serializers.ValidationError('Resource type is inactive.')
        return resource_type

    def validate_feature_ids(self, features):
        membership = get_active_membership(self.context['request'])
        if any(feature.institution_id != membership.institution_id for feature in features):
            raise NotFound('Resource feature not found.')
        return features

    def validate(self, attrs):
        building = attrs.get('building', getattr(self.instance, 'building', None))
        resource_type = attrs.get(
            'resource_type',
            getattr(self.instance, 'resource_type', None),
        )
        if (
            building is not None
            and resource_type is not None
            and resource_type.institution_id is not None
            and resource_type.institution_id != building.campus.institution_id
        ):
            raise NotFound('Resource type not found.')
        return attrs

    def to_internal_value(self, data):
        if (
            self.instance is not None
            and hasattr(data, 'keys')
            and 'building_id' in data
        ):
            raise serializers.ValidationError(
                {'building_id': 'A resource cannot be moved to another building.'}
            )
        return super().to_internal_value(data)
