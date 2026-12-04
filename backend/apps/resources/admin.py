from django.contrib import admin

from .models import Resource, ResourceFeature, ResourceFeatureLink, ResourceType


@admin.register(ResourceType)
class ResourceTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'institution', 'is_active')
    list_filter = ('is_active', 'institution')
    search_fields = ('name', 'institution__name')
    autocomplete_fields = ('institution',)
    list_select_related = ('institution',)


@admin.register(ResourceFeature)
class ResourceFeatureAdmin(admin.ModelAdmin):
    list_display = ('name', 'institution')
    list_filter = ('institution',)
    search_fields = ('name', 'institution__name')
    autocomplete_fields = ('institution',)
    list_select_related = ('institution',)


class ResourceFeatureInline(admin.TabularInline):
    model = ResourceFeatureLink
    extra = 0
    autocomplete_fields = ('feature',)


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'resource_type', 'building', 'status', 'capacity')
    list_filter = ('status', 'resource_type', 'building__campus')
    search_fields = ('name', 'building__name', 'building__campus__name')
    autocomplete_fields = ('building', 'resource_type')
    list_select_related = ('building', 'building__campus', 'resource_type')
    inlines = (ResourceFeatureInline,)
