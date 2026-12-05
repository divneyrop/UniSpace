from rest_framework import serializers
from rest_framework.exceptions import NotFound

from apps.institutions.permissions import can_access_campus, get_active_membership
from apps.resources.models import Resource

from .models import Booking, BookingAmendment, MaintenanceRecord


class RejectUnexpectedFieldsMixin:
    def to_internal_value(self, data):
        if not hasattr(data, 'keys'):
            return super().to_internal_value(data)
        unknown_fields = set(data.keys()) - set(self.fields)
        if unknown_fields:
            raise serializers.ValidationError(
                {
                    field: 'This field is not accepted.'
                    for field in sorted(unknown_fields)
                }
            )
        return super().to_internal_value(data)


class MaintenanceRecordSerializer(serializers.ModelSerializer):
    institution_id = serializers.UUIDField(
        source='resource.building.campus.institution_id',
        read_only=True,
    )
    campus_id = serializers.UUIDField(
        source='resource.building.campus_id',
        read_only=True,
    )
    resource_id = serializers.UUIDField(read_only=True)
    created_by_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = MaintenanceRecord
        fields = [
            'id',
            'institution_id',
            'campus_id',
            'resource_id',
            'issue',
            'start_at',
            'end_at',
            'status',
            'resolution',
            'created_by_id',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class MaintenanceCreateSerializer(
    RejectUnexpectedFieldsMixin,
    serializers.Serializer,
):
    resource_id = serializers.PrimaryKeyRelatedField(
        queryset=Resource.objects.select_related(
            'building__campus__institution'
        ),
        source='resource',
    )
    start_at = serializers.CharField()
    end_at = serializers.CharField()
    issue = serializers.CharField(allow_blank=False, trim_whitespace=True)

    def validate_resource_id(self, resource):
        membership = get_active_membership(self.context['request'])
        if not can_access_campus(membership, resource.building.campus):
            raise NotFound('Resource not found.')
        return resource


class MaintenanceRescheduleSerializer(
    RejectUnexpectedFieldsMixin,
    serializers.Serializer,
):
    start_at = serializers.CharField()
    end_at = serializers.CharField()
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )


class MaintenanceReasonSerializer(
    RejectUnexpectedFieldsMixin,
    serializers.Serializer,
):
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )


class BookingRecordSerializer(serializers.ModelSerializer):
    institution_id = serializers.UUIDField(
        source='resource.building.campus.institution_id',
        read_only=True,
    )
    campus_id = serializers.UUIDField(
        source='resource.building.campus_id',
        read_only=True,
    )

    class Meta:
        model = Booking
        fields = [
            'id',
            'institution_id',
            'campus_id',
            'resource_id',
            'requester_membership_id',
            'start_at',
            'end_at',
            'purpose',
            'status',
            'reviewed_by_id',
            'reviewed_at',
            'review_note',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class BookingAmendmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = BookingAmendment
        fields = [
            'id',
            'booking_id',
            'requested_by_membership_id',
            'proposed_resource_id',
            'proposed_start_at',
            'proposed_end_at',
            'proposed_purpose',
            'status',
            'reviewed_by_id',
            'reviewed_at',
            'review_note',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class BookingResourceSerializerMixin:
    def validate_resource_id(self, resource):
        membership = get_active_membership(self.context['request'])
        if not can_access_campus(membership, resource.building.campus):
            raise NotFound('Resource not found.')
        return resource


class BookingCreateSerializer(
    RejectUnexpectedFieldsMixin,
    BookingResourceSerializerMixin,
    serializers.Serializer,
):
    resource_id = serializers.PrimaryKeyRelatedField(
        queryset=Resource.objects.select_related(
            'building__campus__institution'
        ),
        source='resource',
    )
    start_at = serializers.CharField()
    end_at = serializers.CharField()
    purpose = serializers.CharField(allow_blank=False, trim_whitespace=True)

    def validate_resource_id(self, resource):
        membership = get_active_membership(self.context['request'])
        if not can_access_campus(membership, resource.building.campus):
            raise NotFound('Resource not found.')
        return resource


class BookingEditSerializer(
    RejectUnexpectedFieldsMixin,
    BookingResourceSerializerMixin,
    serializers.Serializer,
):
    resource_id = serializers.PrimaryKeyRelatedField(
        queryset=Resource.objects.select_related(
            'building__campus__institution'
        ),
        required=False,
        source='resource',
    )
    start_at = serializers.CharField(required=False)
    end_at = serializers.CharField(required=False)
    purpose = serializers.CharField(
        required=False,
        allow_blank=False,
        trim_whitespace=True,
    )


class BookingAmendmentRequestSerializer(
    RejectUnexpectedFieldsMixin,
    BookingResourceSerializerMixin,
    serializers.Serializer,
):
    resource_id = serializers.PrimaryKeyRelatedField(
        queryset=Resource.objects.select_related(
            'building__campus__institution'
        ),
        required=False,
        source='resource',
    )
    start_at = serializers.CharField(required=False)
    end_at = serializers.CharField(required=False)
    purpose = serializers.CharField(
        required=False,
        allow_blank=False,
        trim_whitespace=True,
    )


class BookingReasonSerializer(
    RejectUnexpectedFieldsMixin,
    serializers.Serializer,
):
    reason = serializers.CharField(allow_blank=False, trim_whitespace=True)


class BookingEmptyActionSerializer(
    RejectUnexpectedFieldsMixin,
    serializers.Serializer,
):
    pass


class BookingAvailabilitySerializer(
    RejectUnexpectedFieldsMixin,
    serializers.Serializer,
):
    resource_id = serializers.UUIDField()
    start_at = serializers.CharField()
    end_at = serializers.CharField()
