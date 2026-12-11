from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied

from .invitations import create_invitation
from .booking_policies import (
    PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
    PLATFORM_MAX_BOOKING_DURATION_MINUTES,
)
from .models import (
    Building,
    Campus,
    AuditEvent,
    Institution,
    InstitutionInvitation,
    InstitutionMembership,
    MembershipCampus,
)
from .permissions import can_access_campus, get_active_membership
from .timezones import validate_iana_timezone


class RejectManagedInputMixin:
    managed_input_fields = {
        'campus_name',
        'created_at',
        'id',
        'institution_id',
        'membership_role',
        'owner',
        'role',
        'status',
        'updated_at',
        'user_email',
    }

    def to_internal_value(self, data):
        if not hasattr(data, 'keys'):
            return super().to_internal_value(data)
        supplied_fields = self.managed_input_fields.intersection(data.keys())
        if supplied_fields:
            raise serializers.ValidationError(
                {
                    field: 'This field is managed by the server.'
                    for field in sorted(supplied_fields)
                }
            )
        return super().to_internal_value(data)


class InstitutionSettingsSerializer(RejectManagedInputMixin, serializers.ModelSerializer):
    max_booking_duration_minutes = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
        max_value=PLATFORM_MAX_BOOKING_DURATION_MINUTES,
    )
    max_advance_booking_days = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
        max_value=PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
    )
    platform_max_booking_duration_minutes = serializers.SerializerMethodField()
    platform_max_advance_booking_days = serializers.SerializerMethodField()

    class Meta:
        model = Institution
        fields = [
            'id',
            'name',
            'email',
            'phone',
            'status',
            'max_booking_duration_minutes',
            'max_advance_booking_days',
            'platform_max_booking_duration_minutes',
            'platform_max_advance_booking_days',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'status',
            'platform_max_booking_duration_minutes',
            'platform_max_advance_booking_days',
            'created_at',
            'updated_at',
        ]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        fields['email'].allow_blank = True
        fields['phone'].allow_blank = True
        return fields

    def get_platform_max_booking_duration_minutes(self, instance):
        return PLATFORM_MAX_BOOKING_DURATION_MINUTES

    def get_platform_max_advance_booking_days(self, instance):
        return PLATFORM_MAX_ADVANCE_BOOKING_DAYS

    def validate_email(self, value):
        return value.strip().lower()

    def update(self, instance, validated_data):
        if not validated_data:
            return instance
        return super().update(instance, validated_data)


class CampusSerializer(RejectManagedInputMixin, serializers.ModelSerializer):
    institution_id = serializers.UUIDField(read_only=True)
    code = serializers.CharField(required=False, allow_blank=True, max_length=32)
    timezone = serializers.CharField(
        required=False,
        allow_blank=False,
        allow_null=True,
        max_length=64,
        validators=[validate_iana_timezone],
    )

    class Meta:
        model = Campus
        fields = [
            'id',
            'institution_id',
            'name',
            'code',
            'location',
            'timezone',
            'status',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'institution_id', 'status', 'created_at', 'updated_at']
        validators = []

    def validate(self, attrs):
        if 'timezone' in attrs:
            if self.instance is not None:
                membership = get_active_membership(self.context['request'])
                if membership.role != InstitutionMembership.Role.INSTITUTION_ADMIN:
                    raise PermissionDenied(
                        'Only institution administrators can change a campus timezone.'
                    )
            if attrs['timezone'] is None:
                if self.instance is not None and self.instance.timezone:
                    raise serializers.ValidationError(
                        {'timezone': 'A configured campus timezone cannot be cleared.'}
                    )
            elif (
                self.instance is not None
                and self.instance.timezone
                and attrs['timezone'] != self.instance.timezone
            ):
                from apps.bookings.models import Booking, MaintenanceRecord

                has_operational_records = (
                    Booking.objects.filter(
                        resource__building__campus=self.instance,
                    ).exists()
                    or MaintenanceRecord.objects.filter(
                        resource__building__campus=self.instance,
                    ).exists()
                )
                if has_operational_records:
                    raise serializers.ValidationError(
                        {
                            'timezone': (
                                'This campus timezone is locked because booking or '
                                'maintenance records already exist for this campus.'
                            )
                        },
                        code='campus_timezone_locked',
                    )
        code = attrs.get('code')
        if code:
            membership = get_active_membership(self.context['request'])
            campuses = Campus.objects.filter(
                institution_id=membership.institution_id,
                code=code,
            )
            if self.instance is not None:
                campuses = campuses.exclude(pk=self.instance.pk)
            if campuses.exists():
                raise serializers.ValidationError(
                    {'code': 'A campus with this code already exists.'}
                )
        return attrs


class InstitutionMembershipSummarySerializer(serializers.ModelSerializer):
    institution_id = serializers.UUIDField(read_only=True)
    user_email = serializers.EmailField(source='user.email', read_only=True)
    first_name = serializers.CharField(source='user.first_name', read_only=True)
    last_name = serializers.CharField(source='user.last_name', read_only=True)
    campus_assignments = serializers.SerializerMethodField()

    class Meta:
        model = InstitutionMembership
        fields = [
            'id',
            'institution_id',
            'user_email',
            'first_name',
            'last_name',
            'role',
            'status',
            'joined_at',
            'campus_assignments',
        ]
        read_only_fields = fields

    def get_campus_assignments(self, membership):
        return [
            {
                'id': str(assignment.campus_id),
                'assignment_id': str(assignment.pk),
                'name': assignment.campus.name,
                'status': assignment.campus.status,
            }
            for assignment in membership.campus_assignments.all()
        ]


class InstitutionMembershipRoleUpdateSerializer(
    RejectManagedInputMixin,
    serializers.ModelSerializer,
):
    managed_input_fields = (RejectManagedInputMixin.managed_input_fields - {'role'}) | {
        'campus_assignments',
        'institution',
        'joined_at',
        'user',
    }
    role = serializers.ChoiceField(choices=InstitutionMembership.Role.choices)

    class Meta:
        model = InstitutionMembership
        fields = ['role']


class AuditEventSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(
        source='actor_user.email',
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = AuditEvent
        fields = [
            'id',
            'actor_email',
            'action',
            'object_type',
            'object_id',
            'metadata',
            'created_at',
        ]
        read_only_fields = fields


class BuildingSerializer(RejectManagedInputMixin, serializers.ModelSerializer):
    code = serializers.CharField(required=False, allow_blank=True, max_length=32)
    campus_id = serializers.PrimaryKeyRelatedField(
        queryset=Campus.objects.all(),
        source='campus',
    )
    institution_id = serializers.UUIDField(
        source='campus.institution_id',
        read_only=True,
    )

    class Meta:
        model = Building
        fields = [
            'id',
            'institution_id',
            'campus_id',
            'name',
            'code',
            'description',
            'status',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'institution_id',
            'status',
            'created_at',
            'updated_at',
        ]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            fields['campus_id'].read_only = True
        return fields

    def validate_campus_id(self, campus):
        membership = get_active_membership(self.context['request'])
        if not can_access_campus(membership, campus):
            raise NotFound('Campus not found.')
        if campus.status != Campus.Status.ACTIVE:
            raise serializers.ValidationError('Buildings require an active campus.')
        return campus

    def validate(self, attrs):
        code = attrs.get('code')
        if code:
            campus = attrs.get('campus', getattr(self.instance, 'campus', None))
            buildings = Building.objects.filter(campus=campus, code=code)
            if self.instance is not None:
                buildings = buildings.exclude(pk=self.instance.pk)
            if buildings.exists():
                raise serializers.ValidationError(
                    {'code': 'A building with this code already exists on this campus.'}
                )
        return attrs

    def to_internal_value(self, data):
        if (
            self.instance is not None
            and hasattr(data, 'keys')
            and 'campus_id' in data
        ):
            raise serializers.ValidationError(
                {'campus_id': 'A building cannot be moved to another campus.'}
            )
        return super().to_internal_value(data)


class CampusAssignmentSerializer(RejectManagedInputMixin, serializers.ModelSerializer):
    membership_id = serializers.PrimaryKeyRelatedField(
        queryset=InstitutionMembership.objects.all(),
        source='membership',
    )
    campus_id = serializers.PrimaryKeyRelatedField(
        queryset=Campus.objects.all(),
        source='campus',
    )
    user_email = serializers.EmailField(source='membership.user.email', read_only=True)
    membership_role = serializers.CharField(source='membership.role', read_only=True)
    campus_name = serializers.CharField(source='campus.name', read_only=True)

    class Meta:
        model = MembershipCampus
        fields = [
            'id',
            'membership_id',
            'user_email',
            'membership_role',
            'campus_id',
            'campus_name',
            'created_at',
        ]
        read_only_fields = [
            'id',
            'user_email',
            'membership_role',
            'campus_name',
            'created_at',
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request is not None:
            active_membership = get_active_membership(request)
            fields['membership_id'].queryset = InstitutionMembership.objects.filter(
                institution_id=active_membership.institution_id,
            )
            fields['campus_id'].queryset = Campus.objects.filter(
                institution_id=active_membership.institution_id,
            )
        return fields

    def validate(self, attrs):
        membership = attrs['membership']
        campus = attrs['campus']
        if membership.institution_id != campus.institution_id:
            raise serializers.ValidationError(
                'Campus and membership must belong to the same institution.'
            )
        if membership.role != InstitutionMembership.Role.CAMPUS_MANAGER:
            raise serializers.ValidationError(
                {'membership_id': 'Only Campus Managers can receive campus assignments.'}
            )
        if membership.status != InstitutionMembership.Status.ACTIVE:
            raise serializers.ValidationError(
                {'membership_id': 'Only active memberships can receive assignments.'}
            )
        return attrs


class InvitationCampusSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Campus
        fields = ['id', 'name']


class InstitutionInvitationSerializer(serializers.ModelSerializer):
    campus_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Campus.objects.all(),
        source='campuses',
        required=False,
        write_only=True,
    )
    campuses = InvitationCampusSummarySerializer(many=True, read_only=True)
    email_delivery_status = serializers.SerializerMethodField()

    class Meta:
        model = InstitutionInvitation
        fields = [
            'id',
            'email',
            'role',
            'campuses',
            'campus_ids',
            'status',
            'created_at',
            'expires_at',
            'last_sent_at',
            'resend_count',
            'email_delivery_status',
            'accepted_at',
            'revoked_at',
            'expired_at',
        ]
        read_only_fields = [
            'id',
            'campuses',
            'status',
            'created_at',
            'expires_at',
            'last_sent_at',
            'resend_count',
            'email_delivery_status',
            'accepted_at',
            'revoked_at',
            'expired_at',
        ]

    def get_email_delivery_status(self, invitation):
        if 'email_delivery_status' in invitation.__dict__:
            return invitation.email_delivery_status
        return invitation.email_deliveries.values_list('status', flat=True).first()

    def validate_email(self, value):
        return value.strip().lower()

    def create(self, validated_data):
        campuses = validated_data.pop('campuses', [])
        membership = get_active_membership(self.context['request'])
        return create_invitation(
            membership=membership,
            email=validated_data['email'],
            role=validated_data['role'],
            campuses=campuses,
        )


class AcceptInstitutionInvitationSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128)
    password = serializers.CharField(
        max_length=128,
        required=False,
        write_only=True,
        trim_whitespace=False,
    )
    first_name = serializers.CharField(max_length=150, required=False)
    last_name = serializers.CharField(max_length=150, required=False)


class InstitutionInvitationTokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=128)
