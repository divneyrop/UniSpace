from django.urls import path

from .views import (
    ResourceActivateView,
    ResourceDeactivateView,
    ResourceDetailView,
    ResourceFeatureDetailView,
    ResourceFeatureListCreateView,
    ResourceListCreateView,
    ResourceTypeDetailView,
    ResourceTypeListCreateView,
)

urlpatterns = [
    path('resources/', ResourceListCreateView.as_view(), name='resource-list'),
    path('resources/<uuid:pk>/', ResourceDetailView.as_view(), name='resource-detail'),
    path(
        'resources/<uuid:pk>/activate/',
        ResourceActivateView.as_view(),
        name='resource-activate',
    ),
    path(
        'resources/<uuid:pk>/deactivate/',
        ResourceDeactivateView.as_view(),
        name='resource-deactivate',
    ),
    path('resource-types/', ResourceTypeListCreateView.as_view(), name='resource-type-list'),
    path(
        'resource-types/<uuid:pk>/',
        ResourceTypeDetailView.as_view(),
        name='resource-type-detail',
    ),
    path(
        'resource-features/',
        ResourceFeatureListCreateView.as_view(),
        name='resource-feature-list',
    ),
    path(
        'resource-features/<uuid:pk>/',
        ResourceFeatureDetailView.as_view(),
        name='resource-feature-detail',
    ),
]
