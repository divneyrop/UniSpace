from django.core.management.base import BaseCommand

from apps.notifications.email import send_delivery
from apps.notifications.models import EmailDelivery


class Command(BaseCommand):
    help = 'Send pending notification emails and retry failed deliveries.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--limit',
            type=int,
            default=50,
            help='Maximum number of deliveries to process (default 50).',
        )

    def handle(self, *args, **options):
        limit = max(options.get('limit') or 0, 0)
        delivery_ids = list(
            EmailDelivery.objects.filter(
                status__in=[
                    EmailDelivery.Status.PENDING,
                    EmailDelivery.Status.FAILED,
                ],
            )
            .order_by('created_at', 'id')
            .values_list('pk', flat=True)[:limit]
        )

        sent = 0
        failed = 0
        for delivery_id in delivery_ids:
            delivery = send_delivery(delivery_id)
            if delivery is None:
                continue
            if delivery.status == EmailDelivery.Status.SENT:
                sent += 1
            else:
                failed += 1

        self.stdout.write(
            f'Processed {len(delivery_ids)} deliveries: {sent} sent, {failed} failed.'
        )
