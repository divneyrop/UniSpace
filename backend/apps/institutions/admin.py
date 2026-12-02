from django.contrib import admin

from .models import Building, Campus, Institution, InstitutionMembership, MembershipCampus


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'email', 'phone', 'created_at')
    list_filter = ('status',)
    search_fields = ('name', 'email')
    ordering = ('name',)


@admin.register(InstitutionMembership)
class InstitutionMembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'institution', 'role', 'status', 'joined_at')
    list_filter = ('institution', 'role', 'status')
    search_fields = ('user__email', 'institution__name')
    autocomplete_fields = ('user', 'institution')
    list_select_related = ('user', 'institution')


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
