from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .permissions import (
    get_active_membership,
    scope_queryset_to_active_campuses,
    scope_queryset_to_active_institution,
)


class InstitutionAndCampusScopedQuerysetMixin:
    institution_lookup = 'institution_id'
    campus_lookup = None

    def get_queryset(self):
        membership = get_active_membership(self.request)
        queryset = scope_queryset_to_active_institution(
            super().get_queryset(),
            self.request,
            institution_lookup=self.institution_lookup,
            membership=membership,
        )
        if self.campus_lookup:
            queryset = scope_queryset_to_active_campuses(
                queryset,
                self.request,
                campus_lookup=self.campus_lookup,
                membership=membership,
            )
        return queryset


class StatusActionMixin:
    target_status = None

    def post(self, request, *args, **kwargs):
        if request.data:
            raise ValidationError('Status actions do not accept request fields.')
        instance = self.get_object()
        instance.status = self.target_status
        instance.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(instance).data)
