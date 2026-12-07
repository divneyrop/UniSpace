from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient


class HealthEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_is_public_uncached_and_reports_database_success(self):
        response = self.client.get('/health/', HTTP_X_INSTITUTION_ID='ignored')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {'status': 'ok', 'checks': {'database': 'ok'}},
        )
        self.assertIn('no-store', response['Cache-Control'])

    @mock.patch('config.views.connection.cursor', side_effect=RuntimeError('sensitive database detail'))
    def test_database_failure_returns_generic_503(self, _cursor):
        response = self.client.get('/health/')

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {'status': 'unavailable', 'checks': {'database': 'error'}},
        )
        self.assertNotIn('sensitive database detail', response.content.decode())
