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
    InstitutionMembershipListView,
    CampusListCreateView,
)

urlpatterns = [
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
]
