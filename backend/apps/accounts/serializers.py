from rest_framework import serializers


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    # Empty values are accepted here so an invalid uid or token always returns
    # the same generic invalid_password_reset error.
    uid = serializers.CharField(allow_blank=True)
    token = serializers.CharField(allow_blank=True)
    new_password = serializers.CharField(trim_whitespace=False)
