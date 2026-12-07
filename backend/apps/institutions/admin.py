from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import path, reverse
from rest_framework.exceptions import APIException

from .invitations import create_invitation
from .models import (
    Building,
    Campus,
    AuditEvent,
    Institution,
    InstitutionInvitation,
    InstitutionInvitationEmailDelivery,
    InstitutionInvitationEvent,
    InstitutionMembership,
    MembershipCampus,
)


class InstitutionAdminInvitationForm(forms.Form):
    email = forms.EmailField()


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'email', 'phone', 'created_at')
    list_filter = ('status',)
    search_fields = ('name', 'email')
    ordering = ('name',)
    change_form_template = 'admin/institutions/institution/change_form.html'

    def get_urls(self):
        custom_urls = [
            path(
                '<path:object_id>/invite-admin/',
                self.admin_site.admin_view(self.invite_admin_view),
                name='institutions_institution_invite_admin',
            ),
        ]
        return custom_urls + super().get_urls()

    def invite_admin_view(self, request, object_id):
        if not request.user.is_platform_admin:
            raise PermissionDenied
        institution = self.get_object(request, object_id)
        if institution is None:
            raise Http404

        form = InstitutionAdminInvitationForm(request.POST or None)
        if request.method == 'POST' and form.is_valid():
            try:
                invitation = create_invitation(
                    email=form.cleaned_data['email'],
                    role=InstitutionMembership.Role.INSTITUTION_ADMIN,
                    campuses=[],
                    institution=institution,
                    actor=request.user,
                )
            except APIException as error:
                form.add_error(None, str(error.detail))
            else:
                delivery = invitation.email_deliveries.order_by(
                    '-created_at',
                    '-id',
                ).first()
                if (
                    delivery is not None
                    and delivery.status
                    == InstitutionInvitationEmailDelivery.Status.FAILED
                ):
                    message = (
                        'Invitation created, but email delivery failed. '
                        'Check mail configuration and resend the invitation.'
                    )
                    level = messages.WARNING
                elif (
                    delivery is not None
                    and delivery.status
                    == InstitutionInvitationEmailDelivery.Status.SENT
                ):
                    message = f'Invitation email sent to {form.cleaned_data["email"]}.'
                    level = messages.SUCCESS
                else:
                    message = (
                        f'Invitation created for {form.cleaned_data["email"]}; '
                        'email delivery is pending.'
                    )
                    level = messages.INFO
                self.message_user(
                    request,
                    message,
                    level=level,
                )
                return HttpResponseRedirect(
                    reverse(
                        'admin:institutions_institution_change',
                        args=[institution.pk],
                    )
                )

        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': f'Invite an Institution Admin to {institution.name}',
            'institution': institution,
            'form': form,
        }
        return render(
            request,
            'admin/institutions/institution/invite_admin.html',
            context,
        )


@admin.register(InstitutionMembership)
class InstitutionMembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'institution', 'role', 'status', 'joined_at')
    list_filter = ('institution', 'role', 'status')
    search_fields = ('user__email', 'institution__name')
    autocomplete_fields = ('user', 'institution')
    list_select_related = ('user', 'institution')


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ('action', 'object_type', 'object_id', 'actor_user', 'institution', 'created_at')
    list_filter = ('institution', 'action', 'object_type')
    search_fields = ('action', 'object_type', 'actor_user__email')
    readonly_fields = (
        'actor_user',
        'institution',
        'action',
        'object_type',
        'object_id',
        'metadata',
        'created_at',
    )
    list_select_related = ('actor_user', 'institution')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Campus)
class CampusAdmin(admin.ModelAdmin):
    list_display = ('name', 'institution', 'code', 'status')
    list_filter = ('institution', 'status')
    search_fields = ('name', 'code', 'institution__name')
    autocomplete_fields = ('institution',)
    list_select_related = ('institution',)


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ('name', 'campus', 'code', 'status')
    list_filter = ('campus__institution', 'campus', 'status')
    search_fields = ('name', 'code', 'campus__name', 'campus__institution__name')
    autocomplete_fields = ('campus',)
    list_select_related = ('campus', 'campus__institution')


@admin.register(MembershipCampus)
class MembershipCampusAdmin(admin.ModelAdmin):
    list_display = ('membership', 'campus', 'created_at')
    list_filter = ('campus__institution', 'campus')
    search_fields = ('membership__user__email', 'campus__name')
    autocomplete_fields = ('membership', 'campus')
    list_select_related = ('membership', 'membership__user', 'campus')


@admin.register(InstitutionInvitation)
class InstitutionInvitationAdmin(admin.ModelAdmin):
    list_display = (
        'email',
        'institution',
        'role',
        'status',
        'created_at',
        'expires_at',
    )
    list_filter = ('institution', 'role', 'status')
    search_fields = ('email', 'institution__name')
    readonly_fields = (
        'institution',
        'invited_by_membership',
        'email',
        'role',
        'campuses',
        'status',
        'created_at',
        'expires_at',
        'accepted_at',
        'accepted_by',
        'revoked_at',
        'revoked_by',
        'expired_at',
        'last_sent_at',
        'resend_count',
    )
    exclude = ('token_hash',)
    list_select_related = ('institution', 'invited_by_membership')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InstitutionInvitationEvent)
class InstitutionInvitationEventAdmin(admin.ModelAdmin):
    list_display = ('invitation', 'event_type', 'actor', 'created_at')
    list_filter = ('event_type', 'created_at')
    search_fields = ('invitation__email', 'actor__email')
    readonly_fields = ('invitation', 'event_type', 'actor', 'created_at')
    list_select_related = ('invitation', 'actor')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InstitutionInvitationEmailDelivery)
class InstitutionInvitationEmailDeliveryAdmin(admin.ModelAdmin):
    list_display = (
        'invitation',
        'recipient',
        'status',
        'attempts',
        'created_at',
        'sent_at',
    )
    list_filter = ('status', 'created_at')
    search_fields = ('recipient', 'invitation__institution__name')
    readonly_fields = (
        'invitation',
        'recipient',
        'status',
        'attempts',
        'last_error',
        'created_at',
        'sent_at',
    )
    list_select_related = ('invitation', 'invitation__institution')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
