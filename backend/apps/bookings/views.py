from django.shortcuts import get_object_or_404
from datetime import timedelta
from django_filters import rest_framework as filters
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics
from rest_framework.exceptions import APIException
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.response import Response
from rest_framework.status import (
    HTTP_201_CREATED,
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
from apps.institutions.timezones import parse_campus_datetime
from apps.resources.models import Resource

from .exceptions import (
    BookingConflict,
    BookingNotFound,
    BookingPermissionDenied,
    BookingStateError,
    BookingValidationError,
    MaintenanceBookingConflict,
    MaintenanceConflict,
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
from .models import Booking, BookingAmendment, BookingEvent, MaintenanceRecord
from .serializers import (
    BookingAmendmentRequestSerializer,
    BookingAmendmentSerializer,
    BookingAvailabilitySerializer,
    BookingCreateSerializer,
    BookingDetailSerializer,
    BookingEditSerializer,
    BookingEmptyActionSerializer,
    BookingEventSerializer,
    BookingReasonSerializer,
    BookingRecordSerializer,
    MaintenanceCreateSerializer,
    MaintenanceDetailSerializer,
    MaintenanceReasonSerializer,
    MaintenanceRecordSerializer,
    MaintenanceRescheduleSerializer,
)
from .services import (
    approve_amendment,
    approve_booking,
    cancel_booking,
    check_resource_availability,
    complete_booking,
    create_booking,
    edit_pending_booking,
    reject_amendment,
    reject_booking,
    request_amendment,
)


class HasBookingMembership(BasePermission):
    def has_permission(self, request, view):
        get_active_membership(request)
        return True


class BookingDomainAPIException(APIException):
    def __init__(self, error, status_code):
        self.status_code = status_code
        super().__init__(
            detail={'code': error.code, 'detail': error.detail},
            code=error.code,
        )


def _run_booking_service(operation):
    try:
        return operation()
    except BookingValidationError as error:
        raise BookingDomainAPIException(
            error,
            HTTP_400_BAD_REQUEST,
        ) from error
    except BookingPermissionDenied as error:
        raise BookingDomainAPIException(
            error,
            HTTP_403_FORBIDDEN,
        ) from error
    except BookingNotFound as error:
        raise BookingDomainAPIException(
            error,
            HTTP_404_NOT_FOUND,
        ) from error
    except (BookingConflict, BookingStateError) as error:
        raise BookingDomainAPIException(
            error,
            HTTP_409_CONFLICT,
        ) from error


def _scoped_booking_queryset(request):
    membership = get_active_membership(request)
    queryset = Booking.objects.select_related(
        'requester_membership__user',
        'requester_membership__institution',
        'resource__building__campus__institution',
        'reviewed_by',
    ).filter(
        requester_membership__institution_id=membership.institution_id,
    )
    if membership.role == InstitutionMembership.Role.CAMPUS_MANAGER:
        assigned_campuses = MembershipCampus.objects.filter(
            membership=membership,
        ).values('campus_id')
        queryset = queryset.filter(
            resource__building__campus_id__in=assigned_campuses,
        )
    elif membership.role != InstitutionMembership.Role.INSTITUTION_ADMIN:
        queryset = queryset.filter(requester_membership=membership)
    return queryset


def _scoped_resource_queryset(membership):
    queryset = Resource.objects.select_related(
        'building__campus__institution',
    ).filter(
        building__campus__institution_id=membership.institution_id,
    )
    if membership.role == InstitutionMembership.Role.CAMPUS_MANAGER:
        assigned_campuses = MembershipCampus.objects.filter(
            membership=membership,
        ).values('campus_id')
        queryset = queryset.filter(
            building__campus_id__in=assigned_campuses,
        )
    return queryset


class BookingFilter(filters.FilterSet):
    status = filters.ChoiceFilter(choices=Booking.Status.choices)
    resource_id = filters.UUIDFilter(field_name='resource_id')
    campus_id = filters.UUIDFilter(field_name='resource__building__campus_id')
    start_from = filters.IsoDateTimeFilter(field_name='end_at', lookup_expr='gt')
    end_to = filters.IsoDateTimeFilter(field_name='start_at', lookup_expr='lt')

    class Meta:
        model = Booking
        fields = []


class BookingListCreateView(generics.ListAPIView):
    serializer_class = BookingRecordSerializer
    permission_classes = [IsAuthenticated, HasBookingMembership]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_class = BookingFilter
    ordering_fields = ['start_at', 'end_at', 'created_at', 'status']
    ordering = ['-start_at']
    search_fields = [
        'purpose',
        'resource__name',
        'resource__building__name',
        'resource__building__campus__name',
        'requester_membership__user__email',
        'requester_membership__user__first_name',
        'requester_membership__user__last_name',
    ]

    def get_queryset(self):
        return _scoped_booking_queryset(self.request)

    def post(self, request, *args, **kwargs):
        self.check_permissions(request)
        membership = get_active_membership(request)
        serializer = BookingCreateSerializer(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        booking = _run_booking_service(
            lambda: create_booking(
                actor=request.user,
                requester_membership_id=membership.pk,
                resource_id=values['resource'].pk,
                start_at=values['start_at'],
                end_at=values['end_at'],
                purpose=values['purpose'],
            )
        )
        booking = (
            _scoped_booking_queryset(request)
            .prefetch_related(
                'events__actor',
                'amendments__proposed_resource__building__campus',
            )
            .get(pk=booking.pk)
        )
        return Response(
            BookingDetailSerializer(booking).data,
            status=HTTP_201_CREATED,
        )


class BookingDetailView(generics.RetrieveAPIView):
    serializer_class = BookingDetailSerializer
    permission_classes = [IsAuthenticated, HasBookingMembership]

    def get_queryset(self):
        return _scoped_booking_queryset(self.request).prefetch_related(
            'events__actor',
            'amendments__proposed_resource__building__campus',
        )

    def patch(self, request, *args, **kwargs):
        self.check_permissions(request)
        booking = self.get_object()
        serializer = BookingEditSerializer(
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        if 'resource' in values:
            values['resource_id'] = values.pop('resource').pk
        booking = _run_booking_service(
            lambda: edit_pending_booking(
                actor=request.user,
                booking_id=booking.pk,
                **values,
            )
        )
        booking = self.get_queryset().get(pk=booking.pk)
        return Response(BookingDetailSerializer(booking).data)


class BookingActionView(APIView):
    permission_classes = [IsAuthenticated, HasBookingMembership]
    serializer_class = BookingEmptyActionSerializer
    service = None
    reviewer_required = False

    def post(self, request, pk):
        self.check_permissions(request)
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = get_object_or_404(_scoped_booking_queryset(request), pk=pk)
        values = dict(serializer.validated_data)
        if self.reviewer_required:
            values['reviewer_membership_id'] = get_active_membership(request).pk
        booking = _run_booking_service(
            lambda: type(self).service(
                actor=request.user,
                booking_id=booking.pk,
                **values,
            )
        )
        booking = (
            _scoped_booking_queryset(request)
            .prefetch_related(
                'events__actor',
                'amendments__proposed_resource__building__campus',
            )
            .get(pk=booking.pk)
        )
        return Response(BookingDetailSerializer(booking).data)


class BookingApproveView(BookingActionView):
    service = approve_booking
    reviewer_required = True


class BookingRejectView(BookingActionView):
    serializer_class = BookingReasonSerializer
    service = reject_booking
    reviewer_required = True


class BookingCancelView(BookingActionView):
    serializer_class = BookingReasonSerializer
    service = cancel_booking
    reviewer_required = True


class BookingCompleteView(BookingActionView):
    service = complete_booking
    reviewer_required = True


class BookingEventListView(generics.ListAPIView):
    serializer_class = BookingEventSerializer
    permission_classes = [IsAuthenticated, HasBookingMembership]

    def get_queryset(self):
        booking = get_object_or_404(
            _scoped_booking_queryset(self.request),
            pk=self.kwargs['pk'],
        )
        return BookingEvent.objects.filter(booking=booking).select_related('actor')


class BookingAmendmentRequestView(generics.ListAPIView):
    serializer_class = BookingAmendmentSerializer
    permission_classes = [IsAuthenticated, HasBookingMembership]

    def get_queryset(self):
        booking = get_object_or_404(
            _scoped_booking_queryset(self.request),
            pk=self.kwargs['pk'],
        )
        return BookingAmendment.objects.filter(booking=booking).select_related(
            'proposed_resource__building__campus'
        )

    def post(self, request, pk):
        self.check_permissions(request)
        serializer = BookingAmendmentRequestSerializer(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        if 'resource' in values:
            values['resource_id'] = values.pop('resource').pk
        booking = get_object_or_404(_scoped_booking_queryset(request), pk=pk)
        amendment = _run_booking_service(
            lambda: request_amendment(
                actor=request.user,
                booking_id=booking.pk,
                **values,
            )
        )
        amendment = BookingAmendment.objects.select_related(
            'proposed_resource__building__campus'
        ).get(pk=amendment.pk)
        return Response(
            BookingAmendmentSerializer(amendment).data,
            status=HTTP_201_CREATED,
        )


class BookingAmendmentDetailView(generics.RetrieveAPIView):
    serializer_class = BookingAmendmentSerializer
    permission_classes = [IsAuthenticated, HasBookingMembership]
    lookup_url_kwarg = 'amendment_id'

    def get_queryset(self):
        booking = get_object_or_404(
            _scoped_booking_queryset(self.request),
            pk=self.kwargs['pk'],
        )
        return BookingAmendment.objects.filter(booking=booking).select_related(
            'proposed_resource__building__campus'
        )


class BookingAmendmentActionView(APIView):
    permission_classes = [IsAuthenticated, HasBookingMembership]
    serializer_class = BookingEmptyActionSerializer
    service = None
    reviewer_required = False

    def post(self, request, pk, amendment_id):
        self.check_permissions(request)
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = get_object_or_404(_scoped_booking_queryset(request), pk=pk)
        values = dict(serializer.validated_data)
        if self.reviewer_required:
            values['reviewer_membership_id'] = get_active_membership(request).pk
        amendment = _run_booking_service(
            lambda: type(self).service(
                actor=request.user,
                booking_id=booking.pk,
                amendment_id=amendment_id,
                **values,
            )
        )
        return Response(BookingAmendmentSerializer(amendment).data)


class BookingAmendmentApproveView(BookingAmendmentActionView):
    service = approve_amendment
    reviewer_required = True


class BookingAmendmentRejectView(BookingAmendmentActionView):
    serializer_class = BookingReasonSerializer
    service = reject_amendment
    reviewer_required = True


class BookingAvailabilityView(APIView):
    permission_classes = [IsAuthenticated, HasBookingMembership]

    def get(self, request):
        self.check_permissions(request)
        serializer = BookingAvailabilitySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        membership = get_active_membership(request)
        resource = get_object_or_404(
            _scoped_resource_queryset(membership),
            pk=serializer.validated_data['resource_id'],
        )
        available = _run_booking_service(
            lambda: check_resource_availability(
                actor=request.user,
                requester_membership_id=membership.pk,
                resource_id=resource.pk,
                start_at=serializer.validated_data['start_at'],
                end_at=serializer.validated_data['end_at'],
            )
        )
        if available:
            return Response({
                'available': True,
                'blocked_by': [],
                'blockers': [],
                'next_available_at': None,
            })

        start_at = parse_campus_datetime(
            serializer.validated_data['start_at'], resource.building.campus, 'start_at'
        )
        end_at = parse_campus_datetime(
            serializer.validated_data['end_at'], resource.building.campus, 'end_at'
        )

        duration = end_at - start_at
        candidate = start_at
        blocked_by = set()
        blockers = []
        for attempt in range(1000):
            candidate_end = candidate + duration
            bookings = list(Booking.objects.filter(
                resource=resource, status=Booking.Status.APPROVED,
                start_at__lt=candidate_end, end_at__gt=candidate,
            ).values_list('start_at', 'end_at'))
            maintenance_records = list(MaintenanceRecord.objects.filter(
                resource=resource, status__in=MaintenanceRecord.BLOCKING_STATUSES,
                start_at__lt=candidate_end, end_at__gt=candidate,
            ).values('issue', 'start_at', 'end_at'))
            maintenance = [(item['start_at'], item['end_at']) for item in maintenance_records]
            if attempt == 0:
                if bookings:
                    blocked_by.add('booking')
                    blockers.extend({
                        'type': 'booking',
                        'start_at': booking_start,
                        'end_at': booking_end,
                    } for booking_start, booking_end in bookings)
                if maintenance:
                    blocked_by.add('maintenance')
                    blockers.extend({
                        'type': 'maintenance',
                        'reason': item['issue'],
                        'start_at': item['start_at'],
                        'end_at': item['end_at'],
                    } for item in maintenance_records)
            conflicts = bookings + maintenance
            if not conflicts:
                break
            candidate = max(end for _, end in conflicts)
        else:
            candidate = None
        return Response({
            'available': False,
            'blocked_by': sorted(blocked_by),
            'blockers': blockers,
            'next_available_at': candidate,
        })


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


class MaintenanceFilter(filters.FilterSet):
    campus_id = filters.UUIDFilter(field_name='resource__building__campus_id')
    resource_id = filters.UUIDFilter(field_name='resource_id')
    status = filters.ChoiceFilter(choices=MaintenanceRecord.Status.choices)
    start_from = filters.IsoDateTimeFilter(field_name='end_at', lookup_expr='gt')
    end_to = filters.IsoDateTimeFilter(field_name='start_at', lookup_expr='lt')

    class Meta:
        model = MaintenanceRecord
        fields = []


class MaintenanceListCreateView(generics.ListAPIView):
    serializer_class = MaintenanceRecordSerializer
    permission_classes = [IsAuthenticated, CanManageMaintenance]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_class = MaintenanceFilter
    ordering_fields = ['start_at', 'end_at', 'created_at', 'status']
    ordering = ['start_at']
    search_fields = [
        'issue',
        'resolution',
        'resource__name',
        'resource__building__name',
        'resource__building__campus__name',
    ]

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
        record = (
            _scoped_maintenance_queryset(request)
            .prefetch_related('events__actor')
            .get(pk=record.pk)
        )
        return Response(
            MaintenanceDetailSerializer(record).data,
            status=201,
        )


class MaintenanceDetailView(generics.RetrieveAPIView):
    serializer_class = MaintenanceDetailSerializer
    permission_classes = [IsAuthenticated, CanManageMaintenance]
    queryset = MaintenanceRecord.objects.all()

    def get_queryset(self):
        return _scoped_maintenance_queryset(self.request).prefetch_related(
            'events__actor'
        )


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
        record = (
            _scoped_maintenance_queryset(request)
            .prefetch_related('events__actor')
            .get(pk=record.pk)
        )
        return Response(MaintenanceDetailSerializer(record).data)


class MaintenanceRescheduleView(MaintenanceActionView):
    serializer_class = MaintenanceRescheduleSerializer
    service = reschedule_maintenance


class MaintenanceStartView(MaintenanceActionView):
    service = start_maintenance


class MaintenanceCompleteView(MaintenanceActionView):
    service = complete_maintenance


class MaintenanceCancelView(MaintenanceActionView):
    service = cancel_maintenance
