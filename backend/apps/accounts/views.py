import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.status import HTTP_204_NO_CONTENT
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.institutions.models import Institution, InstitutionMembership
from apps.institutions.permissions import (
    ACTIVE_INSTITUTION_HEADER,
    _normalize_institution_header,
    resolve_active_membership,
)

from .serializers import (
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
)
from .throttle import ConfigurableScopedRateThrottle, ThrottleCacheGuardMixin

logger = logging.getLogger(__name__)

GENERIC_PASSWORD_RESET_DETAIL = (
    'If that email address belongs to an active account, a password reset link '
    'has been sent.'
)


class InvalidPasswordReset(APIException):
    status_code = 400

    def __init__(self):
        super().__init__(
            detail={
                'code': 'invalid_password_reset',
                'detail': 'This password reset link is invalid or has expired.',
            },
            code='invalid_password_reset',
        )


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class UserMeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        requested_institution = _normalize_institution_header(
            request.headers.get(ACTIVE_INSTITUTION_HEADER)
        )
        active_membership = resolve_active_membership(
            request.user,
            institution_id=requested_institution,
        )
        if requested_institution is not None and active_membership is None:
            raise NotFound('Institution not found.')

        memberships = (
            request.user.institution_memberships.select_related('institution')
            .prefetch_related('campus_assignments__campus')
        )
        data = {
            'id': str(request.user.id),
            'email': request.user.email,
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
            'is_platform_admin': request.user.is_platform_admin,
            'memberships': [
                {
                    'id': str(membership.id),
                    'institution': {
                        'id': str(membership.institution_id),
                        'name': membership.institution.name,
                        'status': membership.institution.status,
                    },
                    'role': membership.role,
                    'status': membership.status,
                    'joined_at': membership.joined_at,
                    'campus_assignments': [
                        {
                            'id': str(assignment.campus_id),
                            'name': assignment.campus.name,
                            'status': assignment.campus.status,
                        }
                        for assignment in membership.campus_assignments.all()
                    ],
                }
                for membership in memberships
            ],
            'active_institution': (
                {
                    'id': str(active_membership.institution_id),
                    'name': active_membership.institution.name,
                }
                if active_membership
                else None
            ),
        }
        return Response(data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            refresh_token = RefreshToken(serializer.validated_data['refresh'])
        except TokenError as error:
            raise InvalidToken(str(error)) from error

        if refresh_token.get('user_id') != str(request.user.pk):
            raise PermissionDenied('The refresh token does not belong to this user.')

        refresh_token.blacklist()
        return Response(status=HTTP_204_NO_CONTENT)


class ThrottledTokenObtainPairView(ThrottleCacheGuardMixin, TokenObtainPairView):
    throttle_classes = [ConfigurableScopedRateThrottle]
    throttle_scope = 'auth_login'


def _eligible_for_password_reset(user):
    if not user.is_active:
        return False
    return InstitutionMembership.objects.filter(
        user=user,
        status=InstitutionMembership.Status.ACTIVE,
        institution__status=Institution.Status.ACTIVE,
    ).exists()


def _send_password_reset_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    reset_url = f'{settings.FRONTEND_BASE_URL}/#reset?uid={uid}&token={token}'
    timeout_minutes = max(settings.PASSWORD_RESET_TIMEOUT // 60, 1)
    body = (
        f'Hello {user.first_name or user.email},\n\n'
        'Use the link below to choose a new UniSpace password. The link works '
        f'once and expires in {timeout_minutes} minutes.\n\n'
        f'{reset_url}\n\n'
        'If you did not request a password reset, you can ignore this email.\n'
    )
    try:
        send_mail(
            'UniSpace password reset',
            body,
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )
    except Exception as error:  # noqa: BLE001 - reset requests never fail on mail
        logger.warning(
            'Password reset email failed for user %s (%s).',
            user.pk,
            error.__class__.__name__,
        )


class PasswordResetRequestView(ThrottleCacheGuardMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ConfigurableScopedRateThrottle]
    throttle_scope = 'auth_password_reset'

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip().lower()
        user = (
            get_user_model().objects.filter(email__iexact=email).first()
        )
        if user is not None and _eligible_for_password_reset(user):
            _send_password_reset_email(user)
        return Response({'detail': GENERIC_PASSWORD_RESET_DETAIL})


class PasswordResetConfirmView(ThrottleCacheGuardMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ConfigurableScopedRateThrottle]
    throttle_scope = 'auth_password_reset_confirm'

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            user_id = force_str(urlsafe_base64_decode(values['uid']))
            user = get_user_model().objects.get(pk=user_id)
        except (
            TypeError,
            ValueError,
            OverflowError,
            DjangoValidationError,
            get_user_model().DoesNotExist,
        ) as error:
            raise InvalidPasswordReset() from error

        if not user.is_active or not default_token_generator.check_token(
            user,
            values['token'],
        ):
            raise InvalidPasswordReset()

        try:
            validate_password(values['new_password'], user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {'new_password': list(error.messages)},
            ) from error

        user.set_password(values['new_password'])
        user.save(update_fields=['password'])
        return Response(status=HTTP_204_NO_CONTENT)
