from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.status import HTTP_204_NO_CONTENT
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.institutions.permissions import (
    ACTIVE_INSTITUTION_HEADER,
    _normalize_institution_header,
    resolve_active_membership,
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
