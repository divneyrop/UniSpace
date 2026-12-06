import uuid

from django.conf import settings
from django.db import models

from apps.institutions.models import Institution


class Notification(models.Model):
    class Type(models.TextChoices):
        BOOKING_SUBMITTED = 'booking_submitted', 'Booking submitted'
        BOOKING_APPROVED = 'booking_approved', 'Booking approved'
        BOOKING_REJECTED = 'booking_rejected', 'Booking rejected'
        BOOKING_CANCELLED = 'booking_cancelled', 'Booking cancelled'
        AMENDMENT_REQUESTED = 'amendment_requested', 'Amendment requested'
        AMENDMENT_APPROVED = 'amendment_approved', 'Amendment approved'
        AMENDMENT_REJECTED = 'amendment_rejected', 'Amendment rejected'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    institution = models.ForeignKey(
        Institution,
        on_delete=models.PROTECT,
        related_name='notifications',
    )
    type = models.CharField(max_length=32, choices=Type.choices)
    message = models.TextField()
    target_type = models.CharField(max_length=32, blank=True)
    target_id = models.UUIDField(blank=True, null=True)
    source_event = models.ForeignKey(
        'bookings.BookingEvent',
        on_delete=models.PROTECT,
        related_name='notifications',
        blank=True,
        null=True,
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'source_event'],
                name='notification_user_source_uniq',
            ),
        ]
        indexes = [
            models.Index(
                fields=['user', 'is_read', '-created_at'],
                name='notif_user_read_time_idx',
            ),
        ]

    def __str__(self):
        return f'{self.user} - {self.get_type_display()}'


class EmailDelivery(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        SENT = 'sent', 'Sent'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    notification = models.ForeignKey(
        Notification,
        on_delete=models.PROTECT,
        related_name='deliveries',
    )
    recipient = models.EmailField()
    subject = models.CharField(max_length=255)
    body = models.TextField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [
            models.Index(
                fields=['status', 'created_at'],
                name='email_status_created_idx',
            ),
        ]

    def __str__(self):
        return f'{self.recipient} - {self.status}'
