from django.contrib import admin

from .models import Institution, InstitutionMembership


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
