from django.db import transaction
from django.db.models import Count, Q
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .audit import record_audit_event
from .models import Institution, InstitutionMembership
from .permissions import IsPlatformAdmin


class PlatformInstitutionStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Institution.Status.choices)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)


class PlatformInstitutionListView(APIView):
    """Platform-only directory; tenant context never scopes this query."""

    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    def get(self, request):
        institutions = Institution.objects.annotate(
            campus_count=Count('campuses', distinct=True),
            active_member_count=Count(
                'memberships',
                filter=Q(memberships__status=InstitutionMembership.Status.ACTIVE),
                distinct=True,
            ),
            resource_count=Count('campuses__buildings__resources', distinct=True),
        )
        status_filter = request.query_params.get('status')
        if status_filter:
            if status_filter not in Institution.Status.values:
                raise ValidationError({'status': 'Choose pending, active, or suspended.'})
            institutions = institutions.filter(status=status_filter)
        search = request.query_params.get('search', '').strip()
        if search:
            institutions = institutions.filter(
                Q(name__icontains=search)
                | Q(email__icontains=search)
                | Q(phone__icontains=search)
            )
        return Response([
            {
                'id': str(item.pk),
                'name': item.name,
                'email': item.email,
                'phone': item.phone,
                'status': item.status,
                'created_at': item.created_at,
                'campus_count': item.campus_count,
                'active_member_count': item.active_member_count,
                'resource_count': item.resource_count,
            }
            for item in institutions.order_by('name')
        ])


class PlatformInstitutionStatusView(APIView):
    """Apply an explicit, audited institution lifecycle transition."""

    permission_classes = [IsAuthenticated, IsPlatformAdmin]

    def post(self, request, pk):
        serializer = PlatformInstitutionStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        next_status = serializer.validated_data['status']
        reason = serializer.validated_data.get('reason', '').strip()
        if next_status == Institution.Status.SUSPENDED and not reason:
            raise ValidationError(
                {'reason': 'Provide a reason when suspending an institution.'}
            )

        with transaction.atomic():
            try:
                institution = Institution.objects.select_for_update().get(pk=pk)
            except Institution.DoesNotExist as error:
                raise NotFound('Institution not found.') from error
            previous_status = institution.status
            allowed = {
                Institution.Status.PENDING: {
                    Institution.Status.ACTIVE,
                    Institution.Status.SUSPENDED,
                },
                Institution.Status.ACTIVE: {Institution.Status.SUSPENDED},
                Institution.Status.SUSPENDED: {Institution.Status.ACTIVE},
            }
            if next_status not in allowed[previous_status]:
                raise ValidationError(
                    {'status': f'Cannot change {previous_status} to {next_status}.'}
                )
            institution.status = next_status
            institution.save(update_fields=['status', 'updated_at'])
            record_audit_event(
                actor_user=request.user,
                institution=institution,
                action='institution.status_changed',
                object_type='institution',
                object_id=institution.pk,
                metadata={
                    'previous_status': previous_status,
                    'status': next_status,
                    'reason': reason,
                },
            )
        return Response({'id': str(institution.pk), 'status': institution.status})
