"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.views import (
    LogoutView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    ThrottledTokenObtainPairView,
    UserMeView,
)
from config.views import HealthView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('health/', HealthView.as_view(), name='health'),
    path('api/v1/', include('apps.institutions.urls')),
    path('api/v1/', include('apps.resources.urls')),
    path('api/v1/', include('apps.bookings.urls')),
    path('api/v1/', include('apps.notifications.urls')),
    path('api/v1/', include('apps.analytics.urls')),
    path(
        'api/v1/auth/token/',
        ThrottledTokenObtainPairView.as_view(),
        name='token_obtain_pair',
    ),
    path('api/v1/auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path(
        'api/v1/auth/password-reset/',
        PasswordResetRequestView.as_view(),
        name='password_reset_request',
    ),
    path(
        'api/v1/auth/password-reset/confirm/',
        PasswordResetConfirmView.as_view(),
        name='password_reset_confirm',
    ),
    path('api/v1/auth/logout/', LogoutView.as_view(), name='token_logout'),
    path('api/v1/users/me/', UserMeView.as_view(), name='user_me'),
]
