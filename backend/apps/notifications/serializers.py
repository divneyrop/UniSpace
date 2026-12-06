from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    institution_id = serializers.UUIDField(read_only=True)
    target_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = [
            'id',
            'institution_id',
            'type',
            'message',
            'target_type',
            'target_id',
            'is_read',
            'created_at',
            'read_at',
        ]
        read_only_fields = fields
