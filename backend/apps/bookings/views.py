from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.response import Response
from rest_framework.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_403_FORBIDDEN,
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
)
from rest_framework.views import APIView

from apps.institutions.models import (
    InstitutionMembership,
    MembershipCampus,
)
from apps.institutions.permissions import get_active_membership

from .exceptions import (
    MaintenanceBookingConflict,
    MaintenanceConflict,
    MaintenanceDomainError,
    MaintenanceNotFound,
    MaintenancePermissionDenied,
    MaintenanceStateError,
    MaintenanceValidationError,
)
from .maintenance_services import (
    cancel_maintenance,
    complete_maintenance,
    create_maintenance,
    reschedule_maintenance,
    start_maintenance,
)
from .models import MaintenanceRecord
from .serializers import (
    MaintenanceCreateSerializer,
    MaintenanceReasonSerializer,
    MaintenanceRecordSerializer,
    MaintenanceRescheduleSerializer,
)


class CanManageMaintenance(BasePermission):
    allowed_roles = (
        InstitutionMembership.Role.INSTITUTION_ADMIN,
        InstitutionMembership.Role.CAMPUS_MANAGER,
    )

    def has_permission(self, request, view):
        membership = get_active_membership(request)
        if request.method in SAFE_METHODS:
            return True
        return membership.role in self.allowed_roles


class MaintenanceDomainAPIException(APIException):
    def __init__(self, error, status_code):
        self.status_code = status_code
        super().__init__(
            detail={'code': error.code, 'detail': error.detail},
            code=error.code,
        )


def _run_maintenance_service(operation):
    try:
        return operation()
    except MaintenanceValidationError as error:
        raise MaintenanceDomainAPIException(
            error,
            HTTP_400_BAD_REQUEST,
        ) from error
    except MaintenancePermissionDenied as error:
        raise MaintenanceDomainAPIException(
            error,
            HTTP_403_FORBIDDEN,
        ) from error
    except MaintenanceNotFound as error:
        raise MaintenanceDomainAPIException(
            error,
            HTTP_404_NOT_FOUND,
        ) from error
    except (MaintenanceBookingConflict, MaintenanceConflict, MaintenanceStateError) as error:
        raise MaintenanceDomainAPIException(
            error,
            HTTP_409_CONFLICT,
        ) from error


def _scoped_maintenance_queryset(request):
    membership = get_active_membership(request)
    queryset = MaintenanceRecord.objects.select_related(
        'resource__building__campus__institution',
        'created_by',
    ).filter(
        resource__building__campus__institution_id=membership.institution_id,
    )
    if membership.role == InstitutionMembership.Role.CAMPUS_MANAGER:
        assigned_campuses = MembershipCampus.objects.filter(
            membership=membership,
        ).values('campus_id')
        queryset = queryset.filter(
            resource__building__campus_id__in=assigned_campuses,
        )
    return queryset


class MaintenanceListCreateView(generics.ListAPIView):
    serializer_class = MaintenanceRecordSerializer
    permission_classes = [IsAuthenticated, CanManageMaintenance]

    def get_queryset(self):
        return _scoped_maintenance_queryset(self.request)

    def post(self, request, *args, **kwargs):
        self.check_permissions(request)
        serializer = MaintenanceCreateSerializer(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        record = _run_maintenance_service(
            lambda: create_maintenance(
                actor=request.user,
                resource_id=values['resource'].pk,
                start_at=values['start_at'],
                end_at=values['end_at'],
                issue=values['issue'],
            )
        )
        return Response(
            MaintenanceRecordSerializer(record).data,
            status=201,
        )


class MaintenanceDetailView(generics.RetrieveAPIView):
    serializer_class = MaintenanceRecordSerializer
    permission_classes = [IsAuthenticated, CanManageMaintenance]
    queryset = MaintenanceRecord.objects.all()

    def get_queryset(self):
        return _scoped_maintenance_queryset(self.request)


class MaintenanceActionView(APIView):
    permission_classes = [IsAuthenticated, CanManageMaintenance]
    serializer_class = MaintenanceReasonSerializer
    service = None

    def post(self, request, pk):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = get_object_or_404(
            _scoped_maintenance_queryset(request),
            pk=pk,
        )
        record = _run_maintenance_service(
            lambda: type(self).service(
                actor=request.user,
                maintenance_id=record.pk,
                **serializer.validated_data,
            )
        )
        return Response(MaintenanceRecordSerializer(record).data)


class MaintenanceRescheduleView(MaintenanceActionView):
    serializer_class = MaintenanceRescheduleSerializer
    service = reschedule_maintenance


class MaintenanceStartView(MaintenanceActionView):
    service = start_maintenance


class MaintenanceCompleteView(MaintenanceActionView):
    service = complete_maintenance


class MaintenanceCancelView(MaintenanceActionView):
    service = cancel_maintenance
