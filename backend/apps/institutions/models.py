import uuid

from django.conf import settings
from django.db import models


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
