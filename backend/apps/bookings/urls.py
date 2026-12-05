from django.urls import path

from .views import (
    MaintenanceCancelView,
    MaintenanceCompleteView,
    MaintenanceDetailView,
    MaintenanceListCreateView,
    MaintenanceRescheduleView,
    MaintenanceStartView,
)

urlpatterns = [
    path('maintenance/', MaintenanceListCreateView.as_view(), name='maintenance-list'),
    path(
        'maintenance/<uuid:pk>/',
        MaintenanceDetailView.as_view(),
        name='maintenance-detail',
    ),
    path(
        'maintenance/<uuid:pk>/reschedule/',
        MaintenanceRescheduleView.as_view(),
        name='maintenance-reschedule',
    ),
    path(
        'maintenance/<uuid:pk>/start/',
        MaintenanceStartView.as_view(),
        name='maintenance-start',
    ),
    path(
        'maintenance/<uuid:pk>/complete/',
        MaintenanceCompleteView.as_view(),
        name='maintenance-complete',
    ),
    path(
        'maintenance/<uuid:pk>/cancel/',
        MaintenanceCancelView.as_view(),
        name='maintenance-cancel',
    ),
]
