from datetime import datetime, timedelta
from datetime import timezone as datetime_timezone

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .test_metric_definitions import (
    WINDOW_END,
    WINDOW_START,
    AnalyticsFixturesMixin,
)

WINDOW_PARAMS = {
    'start': WINDOW_START.isoformat(),
    'end': WINDOW_END.isoformat(),
}


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AnalyticsAPIPermissionTests(AnalyticsFixturesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()

    def authenticate(self, user):
        self.client.force_authenticate(user)
        return {'HTTP_X_INSTITUTION_ID': str(self.institution.pk)}

    def get(self, name, user, **params):
        return self.client.get(
            reverse(name),
            {**WINDOW_PARAMS, **params},
            **self.authenticate(user),
        )

    def test_institution_admin_sees_the_whole_institution(self):
        response = self.get('analytics-overview', self.admin_user)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['active_resources'], 4)
        self.assertEqual(response.data['approved_bookings'], 4)
        self.assertEqual(response.data['booked_hours'], 9.0)
        self.assertEqual(response.data['utilisation'], 'deferred')
        self.assertNotIn('available_hours', response.data)

    def test_campus_manager_is_limited_to_assigned_campuses(self):
        overview = self.get('analytics-overview', self.manager_user)
        campuses = self.get(
            'analytics-campuses',
            self.manager_user,
        )
        annex = self.get(
            'analytics-campuses',
            self.manager_user,
            campus_id=str(self.other_campus.pk),
        )
        annex_overview = self.get(
            'analytics-overview',
            self.manager_user,
            campus_id=str(self.other_campus.pk),
        )

        self.assertEqual(overview.status_code, 200, overview.data)
        self.assertEqual(overview.data['active_resources'], 3)
        self.assertEqual(overview.data['booked_hours'], 8.0)
        self.assertEqual(
            [row['campus_name'] for row in campuses.data['results']],
            ['Main Campus'],
        )
        self.assertEqual(annex.status_code, 404)
        self.assertEqual(annex_overview.status_code, 404)

    def test_institution_admin_can_filter_by_any_own_campus(self):
        response = self.get(
            'analytics-campuses',
            self.admin_user,
            campus_id=str(self.other_campus.pk),
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['campus_name'], 'Annex Campus')

    def test_lecturers_and_students_are_denied(self):
        for user in (self.lecturer_user, self.student_user):
            with self.subTest(user=user.email):
                response = self.get('analytics-overview', user)
                self.assertEqual(response.status_code, 403, response.data)

    def test_membershipless_platform_admin_gets_no_tenant_bypass(self):
        self.client.force_authenticate(self.platform_admin_user)
        response = self.client.get(reverse('analytics-overview'), WINDOW_PARAMS)

        self.assertEqual(response.status_code, 403, response.data)

        with_header = self.get('analytics-overview', self.platform_admin_user)
        self.assertEqual(with_header.status_code, 404, with_header.data)

    def test_cross_institution_identifiers_return_404(self):
        cases = {
            'analytics-overview': {'campus_id': str(self.outside_campus.pk)},
            'analytics-resources': {'building_id': str(self.outside_building.pk)},
            'analytics-peak-periods': {
                'resource_type_id': str(self.outside_resource_type.pk)
            },
            'analytics-campuses': {'campus_id': str(self.outside_campus.pk)},
        }
        for name, params in cases.items():
            with self.subTest(endpoint=name):
                response = self.get(name, self.admin_user, **params)
                self.assertEqual(response.status_code, 404, response.data)
                self.assertEqual(response.data['code'], 'analytics_not_found')

    def test_unknown_identifiers_return_404(self):
        response = self.get(
            'analytics-overview',
            self.admin_user,
            campus_id='00000000-0000-0000-0000-000000000000',
        )

        self.assertEqual(response.status_code, 404)

    def test_unconfigured_campus_timezone_blocks_peak_periods(self):
        self.campus.timezone = None
        self.campus.save(update_fields=['timezone'])

        response = self.get('analytics-peak-periods', self.admin_user)

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['code'], 'campus_timezone_not_configured')

    def test_window_and_parameter_validation(self):
        invalid_windows = [
            {
                'start': WINDOW_END.isoformat(),
                'end': WINDOW_START.isoformat(),
            },
            {
                'start': '2026-01-05T00:00:00',
                'end': WINDOW_END.isoformat(),
            },
            {
                'start': '2024-01-01T00:00:00Z',
                'end': '2025-12-31T00:00:00Z',
            },
        ]
        for params in invalid_windows:
            with self.subTest(params=params):
                response = self.client.get(
                    reverse('analytics-overview'),
                    params,
                    **self.authenticate(self.admin_user),
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(response.data['code'], 'invalid_analytics_query')

        malformed = [
            {'campus_id': 'not-a-uuid'},
            {'limit': '0'},
            {'limit': 'many'},
            {'ordering': 'start_at'},
        ]
        for params in malformed:
            with self.subTest(params=params):
                response = self.client.get(
                    reverse('analytics-resources'),
                    {**WINDOW_PARAMS, **params},
                    **self.authenticate(self.admin_user),
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(response.data['code'], 'invalid_analytics_query')

    def test_default_window_is_the_last_thirty_days(self):
        response = self.get('analytics-overview', self.admin_user)
        self.assertEqual(response.status_code, 200)

        response = self.client.get(
            reverse('analytics-overview'),
            **self.authenticate(self.admin_user),
        )

        self.assertEqual(response.status_code, 200, response.data)
        start = datetime.fromisoformat(response.data['window']['start'])
        end = datetime.fromisoformat(response.data['window']['end'])
        self.assertEqual(end - start, timedelta(days=30))

    def test_queries_per_request_stay_bounded(self):
        # Membership, scoped resources, approved rows and pending demand: one
        # query each, with no per-resource or per-booking query.
        with self.assertNumQueries(4):
            response = self.get('analytics-overview', self.admin_user)
        self.assertEqual(response.status_code, 200)

    def test_peak_periods_and_resources_do_not_leak_utc_buckets(self):
        peak = self.get('analytics-peak-periods', self.admin_user)
        resources = self.get('analytics-resources', self.admin_user)

        self.assertEqual(peak.status_code, 200, peak.data)
        self.assertEqual(peak.data['timezone'], 'campus_local')
        self.assertEqual(peak.data['peak']['hour'], 10)
        self.assertEqual(resources.status_code, 200, resources.data)
        self.assertEqual(
            [row['resource_name'] for row in resources.data['results']],
            ['Hall A', 'Lab 1', 'Annex Hall', 'Store Room'],
        )
        for row in resources.data['results']:
            self.assertNotIn('utilisation', row)
            self.assertNotIn('available_hours', row)
