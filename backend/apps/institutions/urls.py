from django.urls import path

from .views import (
    BuildingDetailView,
    BuildingListCreateView,
    BuildingActivateView,
    BuildingDeactivateView,
    CampusActivateView,
    CampusAssignmentDetailView,
    CampusAssignmentListCreateView,
    CampusDetailView,
    CampusDeactivateView,
    InstitutionInvitationAcceptView,
    InstitutionInvitationPreviewView,
    InstitutionInvitationResendView,
    InstitutionInvitationRevokeView,
    InstitutionInvitationListCreateView,
    InstitutionMembershipListView,
    InstitutionMembershipDetailView,
    InstitutionMembershipSuspendView,
    InstitutionMembershipReactivateView,
    AuditEventListView,
    AuditEventDetailReadOnlyView,
    InstitutionSettingsView,
    CampusListCreateView,
)
from .platform_views import PlatformInstitutionListView, PlatformInstitutionStatusView

urlpatterns = [
    path('platform/institutions/', PlatformInstitutionListView.as_view(), name='platform-institution-list'),
    path('platform/institutions/<uuid:pk>/status/', PlatformInstitutionStatusView.as_view(), name='platform-institution-status'),
    path(
        'institutions/<uuid:pk>/',
        InstitutionSettingsView.as_view(),
        name='institution-settings',
    ),
    path('campuses/', CampusListCreateView.as_view(), name='campus-list'),
    path('campuses/<uuid:pk>/', CampusDetailView.as_view(), name='campus-detail'),
    path(
        'campuses/<uuid:pk>/activate/',
        CampusActivateView.as_view(),
        name='campus-activate',
    ),
    path(
        'campuses/<uuid:pk>/deactivate/',
        CampusDeactivateView.as_view(),
        name='campus-deactivate',
    ),
    path('buildings/', BuildingListCreateView.as_view(), name='building-list'),
    path('buildings/<uuid:pk>/', BuildingDetailView.as_view(), name='building-detail'),
    path(
        'buildings/<uuid:pk>/activate/',
        BuildingActivateView.as_view(),
        name='building-activate',
    ),
    path(
        'buildings/<uuid:pk>/deactivate/',
        BuildingDeactivateView.as_view(),
        name='building-deactivate',
    ),
    path(
        'campus-assignments/',
        CampusAssignmentListCreateView.as_view(),
        name='campus-assignment-list',
    ),
    path(
        'campus-assignments/<uuid:pk>/',
        CampusAssignmentDetailView.as_view(),
        name='campus-assignment-detail',
    ),
    path('memberships/', InstitutionMembershipListView.as_view(), name='membership-list'),
    path(
        'memberships/<uuid:pk>/',
        InstitutionMembershipDetailView.as_view(),
        name='membership-detail',
    ),
    path(
        'memberships/<uuid:pk>/suspend/',
        InstitutionMembershipSuspendView.as_view(),
        name='membership-suspend',
    ),
    path(
        'memberships/<uuid:pk>/reactivate/',
        InstitutionMembershipReactivateView.as_view(),
        name='membership-reactivate',
    ),
    path('audit-events/', AuditEventListView.as_view(), name='audit-event-list'),
    path(
        'audit-events/<uuid:pk>/',
        AuditEventDetailReadOnlyView.as_view(),
        name='audit-event-detail-read-only',
    ),
    path(
        'invitations/',
        InstitutionInvitationListCreateView.as_view(),
        name='invitation-list',
    ),
    path(
        'invitations/<uuid:pk>/resend/',
        InstitutionInvitationResendView.as_view(),
        name='invitation-resend',
    ),
    path(
        'invitations/<uuid:pk>/revoke/',
        InstitutionInvitationRevokeView.as_view(),
        name='invitation-revoke',
    ),
    path(
        'invitations/preview/',
        InstitutionInvitationPreviewView.as_view(),
        name='invitation-preview',
    ),
    path(
        'invitations/accept/',
        InstitutionInvitationAcceptView.as_view(),
        name='invitation-accept',
    ),
]
