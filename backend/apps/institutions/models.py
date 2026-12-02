import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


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
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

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
