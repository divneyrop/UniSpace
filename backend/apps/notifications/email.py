import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone

from .models import EmailDelivery, Notification

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 500


def _subject(notification):
    return f'UniSpace: {notification.get_type_display()}'


def _body(notification):
    return (
        f'{notification.message}\n\n'
        f'Open UniSpace to review this booking:\n'
        f'{settings.FRONTEND_BASE_URL}/\n'
    )


def queue_delivery(notification_id):
    """Create a delivery row for a notification and send it synchronously.

    Called from the notification transaction's on_commit callback, so a
    rolled-back booking never produces a row or an email.
    """
    notification = (
        Notification.objects.select_related('user')
        .filter(pk=notification_id)
        .first()
    )
    if notification is None or not notification.user.email:
        return None

    delivery = EmailDelivery.objects.create(
        notification=notification,
        recipient=notification.user.email,
        subject=_subject(notification),
        body=_body(notification),
    )
    send_delivery(delivery.pk)
    return delivery


def send_delivery(delivery_id):
    delivery = EmailDelivery.objects.filter(pk=delivery_id).first()
    if delivery is None or delivery.status == EmailDelivery.Status.SENT:
        return delivery

    message = EmailMultiAlternatives(
        subject=delivery.subject,
        body=delivery.body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[delivery.recipient],
    )
    delivery.attempts += 1
    try:
        message.send(fail_silently=False)
    except Exception as error:  # noqa: BLE001 - delivery must never fail a booking
        delivery.status = EmailDelivery.Status.FAILED
        delivery.last_error = str(error)[:MAX_ERROR_LENGTH]
        delivery.save(
            update_fields=['status', 'attempts', 'last_error'],
        )
        logger.warning(
            'Email delivery %s failed for %s: %s',
            delivery.pk,
            delivery.recipient,
            delivery.last_error,
        )
        return delivery

    delivery.status = EmailDelivery.Status.SENT
    delivery.last_error = ''
    delivery.sent_at = timezone.now()
    delivery.save(
        update_fields=['status', 'attempts', 'last_error', 'sent_at'],
    )
    return delivery
