import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.institutions.models import Building, Institution


class ResourceType(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        related_name='resource_types',
        blank=True,
        null=True,
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                Lower('name'),
                condition=Q(institution__isnull=True),
                name='res_type_global_name_uniq',
            ),
            models.UniqueConstraint(
                'institution',
                Lower('name'),
                condition=Q(institution__isnull=False),
                name='res_type_inst_name_uniq',
            ),
        ]
        indexes = [
            models.Index(
                fields=['institution', 'is_active'],
                name='restype_inst_active_idx',
            ),
        ]

    def __str__(self):
        return self.name


class ResourceFeature(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        related_name='resource_features',
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                'institution',
                Lower('name'),
                name='res_feature_inst_name_uniq',
            ),
        ]

    def __str__(self):
        return self.name


class Resource(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    building = models.ForeignKey(
        Building,
        on_delete=models.PROTECT,
        related_name='resources',
    )
    resource_type = models.ForeignKey(
        ResourceType,
        on_delete=models.PROTECT,
        related_name='resources',
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    capacity = models.PositiveIntegerField(blank=True, null=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    features = models.ManyToManyField(
        ResourceFeature,
        through='ResourceFeatureLink',
        related_name='resources',
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['building', 'status'], name='resource_build_status_idx'),
            models.Index(
                fields=['resource_type', 'status'],
                name='resource_type_status_idx',
            ),
        ]

    def clean(self):
        if self.building_id and self.resource_type_id:
            type_institution_id = self.resource_type.institution_id
            building_institution_id = self.building.campus.institution_id
            if (
                type_institution_id is not None
                and type_institution_id != building_institution_id
            ):
                raise ValidationError(
                    {'resource_type': 'Resource type must be global or belong to the building institution.'}
                )

    def __str__(self):
        return self.name


class ResourceFeatureLink(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource = models.ForeignKey(
        Resource,
        on_delete=models.CASCADE,
        related_name='feature_links',
    )
    feature = models.ForeignKey(
        ResourceFeature,
        on_delete=models.PROTECT,
        related_name='resource_links',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['resource', 'feature'],
                name='resource_feature_link_uniq',
            ),
        ]

    def clean(self):
        if self.resource_id and self.feature_id:
            resource_institution_id = self.resource.building.campus.institution_id
            if resource_institution_id != self.feature.institution_id:
                raise ValidationError(
                    {'feature': 'Feature and resource must belong to the same institution.'}
                )

    def __str__(self):
        return f'{self.resource} - {self.feature}'
