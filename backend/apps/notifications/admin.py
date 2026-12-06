from django.contrib import admin

from .models import EmailDelivery, Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'type', 'institution', 'is_read', 'created_at')
    list_filter = ('type', 'is_read')
    search_fields = ('user__email', 'message')
    readonly_fields = (
        'id',
        'user',
        'institution',
        'type',
        'message',
        'target_type',
        'target_id',
        'source_event',
        'is_read',
        'created_at',
        'read_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EmailDelivery)
class EmailDeliveryAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'status', 'attempts', 'created_at', 'sent_at')
    list_filter = ('status',)
    search_fields = ('recipient', 'subject', 'last_error')
    readonly_fields = (
        'id',
        'notification',
        'recipient',
        'subject',
        'body',
        'status',
        'attempts',
        'last_error',
        'created_at',
        'sent_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
