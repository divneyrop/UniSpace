from rest_framework import serializers
from rest_framework.exceptions import NotFound

from apps.institutions.permissions import can_access_campus, get_active_membership
from apps.resources.models import Resource

from .models import (
    Booking,
    BookingAmendment,
    BookingEvent,
    MaintenanceEvent,
    MaintenanceRecord,
)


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


def _format_user_name(user):
    if user is None:
        return ''
    full_name = f'{user.first_name} {user.last_name}'.strip()
    return full_name or user.email


class MaintenanceEventSerializer(serializers.ModelSerializer):
    actor_id = serializers.UUIDField(read_only=True)
    actor_email = serializers.EmailField(source='actor.email', read_only=True)
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = MaintenanceEvent
        fields = [
            'id',
            'event_type',
            'occurred_at',
            'actor_id',
            'actor_email',
            'actor_name',
            'previous_state',
            'new_state',
            'reason',
        ]
        read_only_fields = fields

    def get_actor_name(self, event):
        return _format_user_name(event.actor)


class MaintenanceRecordSerializer(serializers.ModelSerializer):
    institution_id = serializers.UUIDField(
        source='resource.building.campus.institution_id',
        read_only=True,
    )
    campus_id = serializers.UUIDField(
        source='resource.building.campus_id',
        read_only=True,
    )
    campus_name = serializers.CharField(
        source='resource.building.campus.name',
        read_only=True,
    )
    campus_timezone = serializers.CharField(
        source='resource.building.campus.timezone',
        read_only=True,
    )
    building_id = serializers.UUIDField(
        source='resource.building_id',
        read_only=True,
    )
    building_name = serializers.CharField(
        source='resource.building.name',
        read_only=True,
    )
    resource_id = serializers.UUIDField(read_only=True)
    resource_name = serializers.CharField(
        source='resource.name',
        read_only=True,
    )
    created_by_id = serializers.UUIDField(read_only=True)
    created_by_email = serializers.EmailField(
        source='created_by.email',
        read_only=True,
    )
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = MaintenanceRecord
        fields = [
            'id',
            'institution_id',
            'campus_id',
            'campus_name',
            'campus_timezone',
            'building_id',
            'building_name',
            'resource_id',
            'resource_name',
            'issue',
            'start_at',
            'end_at',
            'status',
            'resolution',
            'created_by_id',
            'created_by_email',
            'created_by_name',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_created_by_name(self, record):
        return _format_user_name(record.created_by)


class MaintenanceDetailSerializer(MaintenanceRecordSerializer):
    events = MaintenanceEventSerializer(many=True, read_only=True)

    class Meta(MaintenanceRecordSerializer.Meta):
        fields = [*MaintenanceRecordSerializer.Meta.fields, 'events']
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


class BookingEventSerializer(serializers.ModelSerializer):
    actor_id = serializers.UUIDField(read_only=True)
    actor_email = serializers.EmailField(source='actor.email', read_only=True)
    actor_name = serializers.SerializerMethodField()
    amendment_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = BookingEvent
        fields = [
            'id',
            'event_type',
            'occurred_at',
            'actor_id',
            'actor_email',
            'actor_name',
            'amendment_id',
            'previous_state',
            'new_state',
            'changes',
            'reason',
        ]
        read_only_fields = fields

    def get_actor_name(self, event):
        return _format_user_name(event.actor)


class BookingAmendmentSerializer(serializers.ModelSerializer):
    proposed_resource_name = serializers.CharField(
        source='proposed_resource.name',
        read_only=True,
    )
    proposed_building_name = serializers.CharField(
        source='proposed_resource.building.name',
        read_only=True,
    )
    proposed_campus_id = serializers.UUIDField(
        source='proposed_resource.building.campus_id',
        read_only=True,
    )
    proposed_campus_name = serializers.CharField(
        source='proposed_resource.building.campus.name',
        read_only=True,
    )
    proposed_campus_timezone = serializers.CharField(
        source='proposed_resource.building.campus.timezone',
        read_only=True,
    )

    class Meta:
        model = BookingAmendment
        fields = [
            'id',
            'booking_id',
            'requested_by_membership_id',
            'proposed_resource_id',
            'proposed_resource_name',
            'proposed_building_name',
            'proposed_campus_id',
            'proposed_campus_name',
            'proposed_campus_timezone',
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


class BookingRecordSerializer(serializers.ModelSerializer):
    institution_id = serializers.UUIDField(
        source='resource.building.campus.institution_id',
        read_only=True,
    )
    campus_id = serializers.UUIDField(
        source='resource.building.campus_id',
        read_only=True,
    )
    campus_name = serializers.CharField(
        source='resource.building.campus.name',
        read_only=True,
    )
    campus_timezone = serializers.CharField(
        source='resource.building.campus.timezone',
        read_only=True,
    )
    building_id = serializers.UUIDField(
        source='resource.building_id',
        read_only=True,
    )
    building_name = serializers.CharField(
        source='resource.building.name',
        read_only=True,
    )
    resource_name = serializers.CharField(
        source='resource.name',
        read_only=True,
    )
    resource_status = serializers.CharField(
        source='resource.status',
        read_only=True,
    )
    requester_email = serializers.EmailField(
        source='requester_membership.user.email',
        read_only=True,
    )
    requester_name = serializers.SerializerMethodField()
    reviewed_by_email = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            'id',
            'institution_id',
            'campus_id',
            'campus_name',
            'campus_timezone',
            'building_id',
            'building_name',
            'resource_id',
            'resource_name',
            'resource_status',
            'requester_membership_id',
            'requester_email',
            'requester_name',
            'start_at',
            'end_at',
            'purpose',
            'status',
            'reviewed_by_id',
            'reviewed_by_email',
            'reviewed_by_name',
            'reviewed_at',
            'review_note',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields

    def get_requester_name(self, booking):
        return _format_user_name(booking.requester_membership.user)

    def get_reviewed_by_email(self, booking):
        return booking.reviewed_by.email if booking.reviewed_by else ''

    def get_reviewed_by_name(self, booking):
        return _format_user_name(booking.reviewed_by)


class BookingDetailSerializer(BookingRecordSerializer):
    events = BookingEventSerializer(many=True, read_only=True)
    amendments = BookingAmendmentSerializer(many=True, read_only=True)

    class Meta(BookingRecordSerializer.Meta):
        fields = [*BookingRecordSerializer.Meta.fields, 'events', 'amendments']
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
