from django.urls import path

from .views import (
    AnalyticsCampusView,
    AnalyticsOverviewView,
    AnalyticsPeakPeriodView,
    AnalyticsResourceView,
)

urlpatterns = [
    path('analytics/overview/', AnalyticsOverviewView.as_view(), name='analytics-overview'),
    path('analytics/resources/', AnalyticsResourceView.as_view(), name='analytics-resources'),
    path(
        'analytics/peak-periods/',
        AnalyticsPeakPeriodView.as_view(),
        name='analytics-peak-periods',
    ),
    path('analytics/campuses/', AnalyticsCampusView.as_view(), name='analytics-campuses'),
]
