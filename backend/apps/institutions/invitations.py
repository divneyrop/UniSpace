import hashlib
import logging
import secrets
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import (
    APIException,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    ValidationError,
)

from .models import (
    Campus,
    InstitutionInvitation,
    InstitutionInvitationEmailDelivery,
    InstitutionInvitationEvent,
    InstitutionMembership,
    MembershipCampus,
)

logger = logging.getLogger(__name__)


class InvitationConflict(APIException):
    status_code = 409
    default_detail = 'An invitation or membership already exists for this email.'
    default_code = 'invitation_conflict'


class InvitationExpired(APIException):
    status_code = 410
    default_detail = 'This invitation has expired.'
    default_code = 'invitation_expired'


def invitation_token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _new_invitation_token():
    return secrets.token_urlsafe(32)


def _record_event(invitation, event_type, actor=None):
    InstitutionInvitationEvent.objects.create(
        invitation=invitation,
        event_type=event_type,
        actor=actor,
    )


def _expire_if_due(invitation, at=None):
    at = at or timezone.now()
    if (
        invitation.status != InstitutionInvitation.Status.PENDING
        or invitation.expires_at > at
    ):
        return False

    invitation.status = InstitutionInvitation.Status.EXPIRED
    invitation.expired_at = at
    invitation.save(update_fields=['status', 'expired_at'])
    _record_event(invitation, InstitutionInvitationEvent.Type.EXPIRED)
    return True


def expire_invitations(queryset):
    at = timezone.now()
    invitation_ids = list(
        queryset.filter(
            status=InstitutionInvitation.Status.PENDING,
            expires_at__lte=at,
        ).order_by().values_list('pk', flat=True).distinct()
    )

    with transaction.atomic():
        for invitation_id in invitation_ids:
            invitation = InstitutionInvitation.objects.select_for_update().get(
                pk=invitation_id,
            )
            _expire_if_due(invitation, at)


def _deliver_invitation_email(delivery_id, token):
    delivery = InstitutionInvitationEmailDelivery.objects.select_related(
        'invitation__institution',
    ).get(pk=delivery_id)
    if delivery.status != InstitutionInvitationEmailDelivery.Status.PENDING:
        return delivery

    invitation = delivery.invitation
    invitation_url = (
        f'{settings.FRONTEND_BASE_URL}/#invite={quote(token, safe="")}'
    )
    delivery.attempts += 1
    try:
        sent_count = send_mail(
            subject=f'Invitation to join {invitation.institution.name} on UniSpace',
            message=(
                f'You have been invited to join {invitation.institution.name} '
                f'as {invitation.get_role_display()}.\n\n'
                f'Open this link to review and accept the invitation:\n'
                f'{invitation_url}\n\n'
                f'This link expires in {settings.INVITATION_EXPIRY_DAYS} days. '
                'If you were not expecting this invitation, you can ignore this email.'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[delivery.recipient],
            fail_silently=False,
        )
    except Exception as error:
        delivery.status = InstitutionInvitationEmailDelivery.Status.FAILED
        delivery.last_error = error.__class__.__name__
        delivery.save(update_fields=['status', 'attempts', 'last_error'])
        logger.warning(
            'Invitation email delivery %s failed (%s).',
            delivery.pk,
            error.__class__.__name__,
        )
        return delivery

    if sent_count != 1:
        delivery.status = InstitutionInvitationEmailDelivery.Status.FAILED
        delivery.last_error = 'Email backend did not accept the message.'
        delivery.save(update_fields=['status', 'attempts', 'last_error'])
        logger.warning(
            'Invitation email delivery %s was not accepted by the email backend.',
            delivery.pk,
        )
        return delivery

    delivery.status = InstitutionInvitationEmailDelivery.Status.SENT
    delivery.last_error = ''
    delivery.sent_at = timezone.now()
    delivery.save(
        update_fields=['status', 'attempts', 'last_error', 'sent_at'],
    )
    return delivery


def _queue_invitation_email(invitation, token):
    delivery = InstitutionInvitationEmailDelivery.objects.create(
        invitation=invitation,
        recipient=invitation.email,
    )
    transaction.on_commit(
        lambda: _deliver_invitation_email(delivery.pk, token)
    )


def _validate_invitation_authority(membership, role, campuses):
    institution_id = membership.institution_id
    campus_ids = {campus.pk for campus in campuses}

    if any(campus.institution_id != institution_id for campus in campuses):
        raise NotFound('Campus not found.')
    if any(campus.status != Campus.Status.ACTIVE for campus in campuses):
        raise ValidationError({'campus_ids': 'Invitations require active campuses.'})

    if membership.role == InstitutionMembership.Role.INSTITUTION_ADMIN:
        if (
            role == InstitutionMembership.Role.CAMPUS_MANAGER
            and not campus_ids
        ):
            raise ValidationError(
                {'campus_ids': 'Assign at least one campus to the Campus Manager.'}
            )
        return

    if membership.role != InstitutionMembership.Role.CAMPUS_MANAGER:
        raise PermissionDenied('You cannot invite users for this institution.')

    if role not in (
        InstitutionMembership.Role.STUDENT,
        InstitutionMembership.Role.LECTURER,
    ):
        raise PermissionDenied(
            'Campus Managers may invite only Students and Lecturers.'
        )
    if not campus_ids:
        raise ValidationError(
            {'campus_ids': 'Select at least one campus assigned to you.'}
        )

    assigned_campus_ids = set(
        MembershipCampus.objects.filter(
            membership=membership,
            campus_id__in=campus_ids,
        ).values_list('campus_id', flat=True)
    )
    if assigned_campus_ids != campus_ids:
        raise NotFound('Campus not found.')


def create_invitation(
    *,
    email,
    role,
    campuses,
    membership=None,
    institution=None,
    actor=None,
):
    email = email.strip().lower()
    if membership is not None:
        institution = membership.institution
        actor = membership.user
        _validate_invitation_authority(membership, role, campuses)
    elif (
        actor is None
        or not actor.is_platform_admin
        or institution is None
        or role != InstitutionMembership.Role.INSTITUTION_ADMIN
        or campuses
    ):
        raise PermissionDenied(
            'Only platform administrators can bootstrap an Institution Admin.'
        )

    existing_membership = InstitutionMembership.objects.filter(
        user__email__iexact=email,
        institution_id=institution.pk,
    ).first()
    if existing_membership is not None and (
        existing_membership.status != InstitutionMembership.Status.INVITED
        or existing_membership.role != role
    ):
        raise InvitationConflict()

    now = timezone.now()
    token = _new_invitation_token()
    try:
        with transaction.atomic():
            pending = InstitutionInvitation.objects.select_for_update().filter(
                institution_id=institution.pk,
                email__iexact=email,
                status=InstitutionInvitation.Status.PENDING,
            ).first()
            if pending is not None:
                if _expire_if_due(pending, now):
                    pending = None
                else:
                    raise InvitationConflict()

            invitation = InstitutionInvitation.objects.create(
                institution=institution,
                invited_by_membership=membership,
                email=email,
                role=role,
                token_hash=invitation_token_hash(token),
                expires_at=now + timedelta(days=settings.INVITATION_EXPIRY_DAYS),
                last_sent_at=now,
            )
            invitation.campuses.set(campuses)
            _record_event(
                invitation,
                InstitutionInvitationEvent.Type.CREATED,
                actor=actor,
            )
            _queue_invitation_email(invitation, token)
    except IntegrityError as error:
        raise InvitationConflict() from error

    return invitation


def resend_invitation(*, invitation, actor):
    token = _new_invitation_token()
    now = timezone.now()

    with transaction.atomic():
        invitation = InstitutionInvitation.objects.select_for_update().get(
            pk=invitation.pk,
        )
        if _expire_if_due(invitation, now):
            return None
        if invitation.status != InstitutionInvitation.Status.PENDING:
            raise ValidationError('Only pending invitations can be resent.')

        invitation.token_hash = invitation_token_hash(token)
        invitation.expires_at = now + timedelta(days=settings.INVITATION_EXPIRY_DAYS)
        invitation.last_sent_at = now
        invitation.resend_count += 1
        invitation.save(
            update_fields=[
                'token_hash',
                'expires_at',
                'last_sent_at',
                'resend_count',
            ],
        )
        _record_event(
            invitation,
            InstitutionInvitationEvent.Type.RESENT,
            actor=actor,
        )
        _queue_invitation_email(invitation, token)

    return invitation


def revoke_invitation(*, invitation, actor):
    now = timezone.now()
    with transaction.atomic():
        invitation = InstitutionInvitation.objects.select_for_update().get(
            pk=invitation.pk,
        )
        if _expire_if_due(invitation, now):
            return None
        if invitation.status != InstitutionInvitation.Status.PENDING:
            raise ValidationError('Only pending invitations can be revoked.')

        invitation.status = InstitutionInvitation.Status.REVOKED
        invitation.revoked_at = now
        invitation.revoked_by = actor
        invitation.save(update_fields=['status', 'revoked_at', 'revoked_by'])
        _record_event(
            invitation,
            InstitutionInvitationEvent.Type.REVOKED,
            actor=actor,
        )

    return invitation


def get_invitation_for_token(token):
    expired = False
    with transaction.atomic():
        try:
            invitation = InstitutionInvitation.objects.select_for_update().select_related(
                'institution',
            ).prefetch_related('campuses').get(
                token_hash=invitation_token_hash(token),
            )
        except InstitutionInvitation.DoesNotExist as error:
            raise NotFound('Invitation not found.') from error

        expired = _expire_if_due(invitation)
        if not expired and invitation.status != InstitutionInvitation.Status.PENDING:
            raise NotFound('Invitation not found.')

    if expired:
        raise InvitationExpired()
    return invitation


def accept_invitation(
    *,
    token,
    request_user,
    password=None,
    first_name='',
    last_name='',
):
    expired = False
    membership = None
    now = timezone.now()

    with transaction.atomic():
        try:
            invitation = InstitutionInvitation.objects.select_for_update().select_related(
                'institution',
            ).prefetch_related('campuses').get(
                token_hash=invitation_token_hash(token),
            )
        except InstitutionInvitation.DoesNotExist as error:
            raise NotFound('Invitation not found.') from error

        if _expire_if_due(invitation, now):
            expired = True
        elif invitation.status != InstitutionInvitation.Status.PENDING:
            raise NotFound('Invitation not found.')
        else:
            user_model = get_user_model()
            user = user_model.objects.filter(email__iexact=invitation.email).first()
            if user is not None:
                if not getattr(request_user, 'is_authenticated', False):
                    raise NotAuthenticated(
                        'Sign in to the invited account before accepting.'
                    )
                if request_user.pk != user.pk:
                    raise PermissionDenied(
                        'Sign in with the account invited at this email address.'
                    )
                if not user.is_active:
                    raise PermissionDenied('This account is inactive.')
                if password is not None:
                    raise ValidationError(
                        {'password': 'Existing account passwords cannot be changed here.'}
                    )
                user.email_verified_at = user.email_verified_at or now
                user.save(update_fields=['email_verified_at'])
            else:
                if getattr(request_user, 'is_authenticated', False):
                    raise PermissionDenied(
                        'Sign out before creating the account for this invitation.'
                    )
                if not first_name.strip() or not last_name.strip():
                    raise ValidationError(
                        {
                            'first_name': "Enter the invitee's first name.",
                            'last_name': "Enter the invitee's last name.",
                        }
                    )
                if not password:
                    raise ValidationError(
                        {'password': 'Set a password to create your UniSpace account.'}
                    )
                user = user_model(
                    email=invitation.email,
                    first_name=first_name,
                    last_name=last_name,
                    email_verified_at=now,
                )
                try:
                    password_validation.validate_password(password, user=user)
                except DjangoValidationError as error:
                    raise ValidationError({'password': error.messages}) from error
                user.set_password(password)
                try:
                    user.save()
                except IntegrityError as error:
                    raise InvitationConflict() from error

            membership = InstitutionMembership.objects.select_for_update().filter(
                user=user,
                institution=invitation.institution,
            ).first()
            if membership is not None:
                if (
                    membership.status != InstitutionMembership.Status.INVITED
                    or membership.role != invitation.role
                ):
                    raise InvitationConflict()
                membership.status = InstitutionMembership.Status.ACTIVE
                membership.joined_at = now
                membership.save(update_fields=['status', 'joined_at'])
            else:
                try:
                    membership = InstitutionMembership.objects.create(
                        user=user,
                        institution=invitation.institution,
                        role=invitation.role,
                        status=InstitutionMembership.Status.ACTIVE,
                        joined_at=now,
                    )
                except IntegrityError as error:
                    raise InvitationConflict() from error

            if invitation.role == InstitutionMembership.Role.CAMPUS_MANAGER:
                invitation_campuses = invitation.campuses.all()
                if not invitation_campuses.exists() or invitation_campuses.exclude(
                    institution_id=invitation.institution_id,
                    status=Campus.Status.ACTIVE,
                ).exists():
                    raise ValidationError(
                        {'campuses': 'The invited Campus Manager must have active campuses.'}
                    )
                MembershipCampus.objects.filter(
                    membership=membership,
                ).exclude(campus__in=invitation_campuses).delete()
                assigned_campus_ids = set(
                    MembershipCampus.objects.filter(
                        membership=membership,
                        campus__in=invitation_campuses,
                    ).values_list('campus_id', flat=True)
                )
                MembershipCampus.objects.bulk_create(
                    [
                        MembershipCampus(membership=membership, campus=campus)
                        for campus in invitation_campuses
                        if campus.pk not in assigned_campus_ids
                    ]
                )

            invitation.status = InstitutionInvitation.Status.ACCEPTED
            invitation.accepted_at = now
            invitation.accepted_by = user
            invitation.save(
                update_fields=['status', 'accepted_at', 'accepted_by'],
            )
            _record_event(
                invitation,
                InstitutionInvitationEvent.Type.ACCEPTED,
                actor=user,
            )

    if expired:
        raise InvitationExpired()
    return membership
