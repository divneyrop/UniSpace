import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from .booking_policies import (
    PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
    PLATFORM_MAX_BOOKING_DURATION_MINUTES,
)
from .timezones import validate_iana_timezone


class Institution(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACTIVE = 'active', 'Active'
        SUSPENDED = 'suspended', 'Suspended'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    max_booking_duration_minutes = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
    )
    max_advance_booking_days = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(max_booking_duration_minutes__isnull=True)
                    | Q(
                        max_booking_duration_minutes__gte=1,
                        max_booking_duration_minutes__lte=PLATFORM_MAX_BOOKING_DURATION_MINUTES,
                    )
                ),
                name='institution_booking_duration_cap',
            ),
            models.CheckConstraint(
                condition=(
                    Q(max_advance_booking_days__isnull=True)
                    | Q(
                        max_advance_booking_days__gte=1,
                        max_advance_booking_days__lte=PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
                    )
                ),
                name='institution_booking_advance_cap',
            ),
        ]

    def __str__(self):
        return self.name


class InstitutionMembership(models.Model):
    class Role(models.TextChoices):
        INSTITUTION_ADMIN = 'institution_admin', 'Institution Admin'
        CAMPUS_MANAGER = 'campus_manager', 'Campus Manager'
        LECTURER = 'lecturer', 'Lecturer'
        STUDENT = 'student', 'Student'

    class Status(models.TextChoices):
        INVITED = 'invited', 'Invited'
        ACTIVE = 'active', 'Active'
        SUSPENDED = 'suspended', 'Suspended'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='institution_memberships',
    )
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        related_name='memberships',
    )
    role = models.CharField(max_length=32, choices=Role.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.INVITED)
    joined_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['institution__name', 'user__email']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'institution'],
                name='inst_member_user_inst_uniq',
            ),
        ]

    def __str__(self):
        return f'{self.user} - {self.institution} ({self.get_role_display()})'


class Campus(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        related_name='campuses',
    )
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=32, blank=True)
    location = models.CharField(max_length=255, blank=True)
    timezone = models.CharField(
        max_length=64,
        blank=True,
        null=True,
        validators=[validate_iana_timezone],
    )
    max_booking_duration_minutes = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
    )
    max_advance_booking_days = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['institution', 'code'],
                condition=~Q(code=''),
                name='campus_inst_code_uniq',
            ),
            models.CheckConstraint(
                condition=(
                    Q(max_booking_duration_minutes__isnull=True)
                    | Q(
                        max_booking_duration_minutes__gte=1,
                        max_booking_duration_minutes__lte=PLATFORM_MAX_BOOKING_DURATION_MINUTES,
                    )
                ),
                name='campus_booking_duration_cap',
            ),
            models.CheckConstraint(
                condition=(
                    Q(max_advance_booking_days__isnull=True)
                    | Q(
                        max_advance_booking_days__gte=1,
                        max_advance_booking_days__lte=PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
                    )
                ),
                name='campus_booking_advance_cap',
            ),
        ]
        indexes = [
            models.Index(
                fields=['institution', 'status'],
                name='campus_inst_status_idx',
            ),
        ]

    def __str__(self):
        return f'{self.name} ({self.institution})'


class Building(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    campus = models.ForeignKey(
        Campus,
        on_delete=models.PROTECT,
        related_name='buildings',
    )
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=32, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['campus', 'code'],
                condition=~Q(code=''),
                name='building_campus_code_uniq',
            ),
        ]
        indexes = [
            models.Index(
                fields=['campus', 'status'],
                name='building_camp_status_idx',
            ),
        ]

    def __str__(self):
        return f'{self.name} ({self.campus})'


class MembershipCampus(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership = models.ForeignKey(
        InstitutionMembership,
        on_delete=models.CASCADE,
        related_name='campus_assignments',
    )
    campus = models.ForeignKey(
        Campus,
        on_delete=models.PROTECT,
        related_name='membership_assignments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['campus__name']
        constraints = [
            models.UniqueConstraint(
                fields=['membership', 'campus'],
                name='membership_campus_uniq',
            ),
        ]
        indexes = [
            models.Index(
                fields=['campus', 'membership'],
                name='campus_member_idx',
            ),
        ]

    def clean(self):
        if (
            self.membership_id
            and self.campus_id
            and self.membership.institution_id != self.campus.institution_id
        ):
            raise ValidationError(
                {'campus': 'Campus and membership must belong to the same institution.'}
            )

    def __str__(self):
        return f'{self.membership} - {self.campus}'


class AuditEventQuerySet(models.QuerySet):
    def update(self, **kwargs):
        # Preserve the declared SET_NULL behavior when an actor is deleted;
        # reject all other direct QuerySet edits to the audit record.
        if kwargs != {'actor_user': None}:
            raise ValidationError('Audit events are immutable.')
        return super().update(**kwargs)

    def delete(self):
        raise ValidationError('Audit events are immutable.')


class AuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='institution_audit_events',
    )
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='audit_events',
    )
    action = models.CharField(max_length=100)
    object_type = models.CharField(max_length=64)
    object_id = models.UUIDField()
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AuditEventQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['institution', '-created_at'],
                name='audit_inst_created_idx',
            ),
            models.Index(
                fields=['object_type', 'object_id'],
                name='audit_obj_idx',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Audit events are immutable.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Audit events are immutable.')


class InstitutionInvitation(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'
        REVOKED = 'revoked', 'Revoked'
        EXPIRED = 'expired', 'Expired'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        related_name='invitations',
    )
    invited_by_membership = models.ForeignKey(
        InstitutionMembership,
        on_delete=models.SET_NULL,
        related_name='sent_invitations',
        blank=True,
        null=True,
    )
    email = models.EmailField()
    role = models.CharField(max_length=32, choices=InstitutionMembership.Role.choices)
    campuses = models.ManyToManyField(
        Campus,
        related_name='invitations',
        blank=True,
    )
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(blank=True, null=True)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='accepted_institution_invitations',
        blank=True,
        null=True,
    )
    revoked_at = models.DateTimeField(blank=True, null=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='revoked_institution_invitations',
        blank=True,
        null=True,
    )
    expired_at = models.DateTimeField(blank=True, null=True)
    last_sent_at = models.DateTimeField()
    resend_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                'institution',
                Lower('email'),
                condition=Q(status='pending'),
                name='inst_invite_pending_email_uniq',
            ),
        ]
        indexes = [
            models.Index(
                fields=['institution', 'status', 'expires_at'],
                name='inst_invite_status_exp_idx',
            ),
        ]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.email} - {self.institution} ({self.get_role_display()})'


class InstitutionInvitationEvent(models.Model):
    class Type(models.TextChoices):
        CREATED = 'created', 'Created'
        RESENT = 'resent', 'Resent'
        ACCEPTED = 'accepted', 'Accepted'
        REVOKED = 'revoked', 'Revoked'
        EXPIRED = 'expired', 'Expired'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invitation = models.ForeignKey(
        InstitutionInvitation,
        on_delete=models.CASCADE,
        related_name='events',
    )
    event_type = models.CharField(max_length=16, choices=Type.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='institution_invitation_events',
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.invitation} - {self.get_event_type_display()}'


class InstitutionInvitationEmailDelivery(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        SENT = 'sent', 'Sent'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invitation = models.ForeignKey(
        InstitutionInvitation,
        on_delete=models.PROTECT,
        related_name='email_deliveries',
    )
    recipient = models.EmailField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(
                fields=['status', 'created_at'],
                name='inst_inv_email_status_idx',
            ),
        ]

    def __str__(self):
        return f'{self.recipient} - {self.status}'
