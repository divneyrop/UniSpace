from datetime import datetime, timedelta
from datetime import timezone as datetime_timezone

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.bookings.models import Booking
from apps.institutions.models import (
    Building,
    Campus,
    Institution,
    InstitutionMembership,
    MembershipCampus,
)
from apps.resources.models import Resource, ResourceType

from . import selectors

WINDOW_START = datetime(2026, 1, 5, tzinfo=datetime_timezone.utc)
WINDOW_END = datetime(2026, 1, 12, tzinfo=datetime_timezone.utc)


class AnalyticsFixturesMixin:
    """One institution with two campuses and a fixed reporting window.

    Approved bookings cover a booking fully inside the window, bookings clipped
    at either edge, an adjacent booking, an outside booking, and rejected,
    cancelled and pending bookings that must never contribute.
    """

    def setUp(self):
        user_model = get_user_model()
        self.institution = Institution.objects.create(
            name='Reporting University',
            status=Institution.Status.ACTIVE,
        )
        self.other_institution = Institution.objects.create(
            name='Other University',
            status=Institution.Status.ACTIVE,
        )
        self.campus = Campus.objects.create(
            institution=self.institution,
            name='Main Campus',
            timezone='Africa/Nairobi',
        )
        self.other_campus = Campus.objects.create(
            institution=self.institution,
            name='Annex Campus',
            timezone='Africa/Nairobi',
        )
        self.outside_campus = Campus.objects.create(
            institution=self.other_institution,
            name='Elsewhere Campus',
            timezone='Africa/Nairobi',
        )
        self.building = Building.objects.create(
            campus=self.campus,
            name='Science Block',
        )
        self.other_building = Building.objects.create(
            campus=self.other_campus,
            name='Annex Block',
        )
        self.outside_building = Building.objects.create(
            campus=self.outside_campus,
            name='Elsewhere Block',
        )
        self.resource_type = ResourceType.objects.create(
            name='Lecture Hall',
            institution=self.institution,
        )
        self.outside_resource_type = ResourceType.objects.create(
            name='Other Type',
            institution=self.other_institution,
        )
        self.hall = Resource.objects.create(
            building=self.building,
            resource_type=self.resource_type,
            name='Hall A',
        )
        self.lab = Resource.objects.create(
            building=self.building,
            resource_type=self.resource_type,
            name='Lab 1',
        )
        self.annex_hall = Resource.objects.create(
            building=self.other_building,
            resource_type=self.resource_type,
            name='Annex Hall',
        )
        self.zero_use = Resource.objects.create(
            building=self.building,
            resource_type=self.resource_type,
            name='Store Room',
        )

        self.admin_user = user_model.objects.create_user(
            'admin@example.edu', 'test-password'
        )
        self.manager_user = user_model.objects.create_user(
            'manager@example.edu', 'test-password'
        )
        self.lecturer_user = user_model.objects.create_user(
            'lecturer@example.edu', 'test-password'
        )
        self.student_user = user_model.objects.create_user(
            'student@example.edu', 'test-password'
        )
        self.platform_admin_user = user_model.objects.create_user(
            'platform@example.edu', 'test-password', is_platform_admin=True
        )
        self.outsider_user = user_model.objects.create_user(
            'outsider@example.edu', 'test-password'
        )

        self.admin_membership = InstitutionMembership.objects.create(
            user=self.admin_user,
            institution=self.institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.manager_membership = InstitutionMembership.objects.create(
            user=self.manager_user,
            institution=self.institution,
            role=InstitutionMembership.Role.CAMPUS_MANAGER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        MembershipCampus.objects.create(
            membership=self.manager_membership,
            campus=self.campus,
        )
        self.lecturer_membership = InstitutionMembership.objects.create(
            user=self.lecturer_user,
            institution=self.institution,
            role=InstitutionMembership.Role.LECTURER,
            status=InstitutionMembership.Status.ACTIVE,
        )
        self.student_membership = InstitutionMembership.objects.create(
            user=self.student_user,
            institution=self.institution,
            role=InstitutionMembership.Role.STUDENT,
            status=InstitutionMembership.Status.ACTIVE,
        )
        InstitutionMembership.objects.create(
            user=self.outsider_user,
            institution=self.other_institution,
            role=InstitutionMembership.Role.INSTITUTION_ADMIN,
            status=InstitutionMembership.Status.ACTIVE,
        )

        self.hall_inside = self.create_booking(
            self.hall,
            datetime(2026, 1, 6, 6, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 6, 10, tzinfo=datetime_timezone.utc),
        )
        self.lab_inside = self.create_booking(
            self.lab,
            datetime(2026, 1, 6, 6, 30, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 6, 9, 30, tzinfo=datetime_timezone.utc),
        )
        self.lab_clipped_start = self.create_booking(
            self.lab,
            datetime(2026, 1, 4, 23, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 5, 1, tzinfo=datetime_timezone.utc),
        )
        self.annex_clipped_end = self.create_booking(
            self.annex_hall,
            datetime(2026, 1, 11, 23, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 12, 1, tzinfo=datetime_timezone.utc),
        )
        self.hall_adjacent = self.create_booking(
            self.hall,
            datetime(2026, 1, 12, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 12, 2, tzinfo=datetime_timezone.utc),
        )
        self.hall_outside = self.create_booking(
            self.hall,
            datetime(2026, 1, 13, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 13, 2, tzinfo=datetime_timezone.utc),
        )
        self.rejected = self.create_booking(
            self.hall,
            datetime(2026, 1, 7, 9, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 7, 10, tzinfo=datetime_timezone.utc),
            status=Booking.Status.REJECTED,
        )
        self.cancelled = self.create_booking(
            self.hall,
            datetime(2026, 1, 8, 9, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 8, 10, tzinfo=datetime_timezone.utc),
            status=Booking.Status.CANCELLED,
        )
        self.pending = self.create_booking(
            self.hall,
            datetime(2026, 1, 9, 9, tzinfo=datetime_timezone.utc),
            datetime(2026, 1, 9, 10, tzinfo=datetime_timezone.utc),
            status=Booking.Status.PENDING,
        )

    def create_booking(self, resource, start_at, end_at, status=Booking.Status.APPROVED):
        return Booking.objects.create(
            resource=resource,
            requester_membership=self.student_membership,
            start_at=start_at,
            end_at=end_at,
            purpose='Reporting fixture',
            status=status,
        )


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MetricDefinitionTests(AnalyticsFixturesMixin, TestCase):
    def setUp(self):
        super().setUp()

    def report(self, builder, membership=None, **kwargs):
        return builder(
            membership or self.admin_membership,
            WINDOW_START,
            WINDOW_END,
            **kwargs,
        )

    def test_clipped_hours_and_approved_counts(self):
        overview = self.report(selectors.overview_report)

        self.assertEqual(overview['active_resources'], 4)
        self.assertEqual(overview['approved_bookings'], 4)
        self.assertEqual(overview['booked_hours'], 9.0)
        self.assertEqual(overview['window']['start'], WINDOW_START.isoformat())
        self.assertEqual(overview['window']['end'], WINDOW_END.isoformat())

    def test_pending_demand_is_separate_and_rejected_and_cancelled_are_excluded(self):
        overview = self.report(selectors.overview_report)
        rows = {
            row['resource_id']: row
            for row in self.report(selectors.resource_report)['results']
        }

        self.assertEqual(overview['pending_demand'], 1)
        self.assertEqual(rows[str(self.hall.pk)]['approved_bookings'], 1)
        self.assertEqual(rows[str(self.hall.pk)]['booked_hours'], 4.0)
        self.assertEqual(rows[str(self.lab.pk)]['approved_bookings'], 2)
        self.assertEqual(rows[str(self.lab.pk)]['booked_hours'], 4.0)

    def test_zero_use_resource_reports_zeros_and_ranks_as_least_used(self):
        rows = self.report(selectors.resource_report, ordering='booked_hours')[
            'results'
        ]

        self.assertEqual(rows[0]['resource_name'], 'Store Room')
        self.assertEqual(rows[0]['approved_bookings'], 0)
        self.assertEqual(rows[0]['booked_hours'], 0.0)
        self.assertNotIn('Store Room', [
            row['resource_name']
            for row in self.report(
                selectors.resource_report,
                ordering='-booked_hours',
                limit=1,
            )['results']
        ])

    def test_ordering_tiebreak_is_resource_name_and_limit_applies(self):
        descending = self.report(selectors.resource_report, ordering='-booked_hours')
        ascending = self.report(
            selectors.resource_report,
            ordering='booked_hours',
            limit=2,
        )

        self.assertEqual(
            [row['resource_name'] for row in descending['results']],
            ['Hall A', 'Lab 1', 'Annex Hall', 'Store Room'],
        )
        self.assertEqual(descending['count'], 4)
        self.assertEqual(
            [row['resource_name'] for row in ascending['results']],
            ['Store Room', 'Annex Hall'],
        )
        self.assertEqual(ascending['count'], 2)

    def test_peak_periods_use_campus_local_time_and_resolve_ties_earliest(self):
        report = self.report(selectors.peak_period_report)

        self.assertEqual(
            report['peak'],
            {
                'weekday': 1,
                'weekday_name': 'Tuesday',
                'hour': 10,
                'booked_hours': 2.0,
            },
        )
        buckets = {
            (row['weekday'], row['hour']): row['booked_hours']
            for row in report['results']
        }
        # 06:00-10:00 UTC is 09:00-13:00 in Africa/Nairobi.
        self.assertEqual(buckets[(1, 9)], 1.5)
        self.assertEqual(buckets[(1, 10)], 2.0)
        self.assertNotIn((1, 13), buckets)
        self.assertNotIn((1, 6), buckets)
        # The clipped Sunday booking lands on Monday 03:00 campus-local time.
        self.assertEqual(buckets[(0, 3)], 1.0)
        self.assertEqual(sum(buckets.values()), 9.0)

    def test_campus_report_counts_and_hours_per_campus(self):
        rows = {
            row['campus_name']: row
            for row in self.report(selectors.campus_report)['results']
        }

        self.assertEqual(rows['Main Campus']['approved_bookings'], 3)
        self.assertEqual(rows['Main Campus']['booked_hours'], 8.0)
        self.assertEqual(rows['Annex Campus']['approved_bookings'], 1)
        self.assertEqual(rows['Annex Campus']['booked_hours'], 1.0)

    def test_filters_narrow_every_report(self):
        filters = {'campus_id': self.other_campus.pk}
        overview = self.report(selectors.overview_report, filters=filters)

        self.assertEqual(overview['active_resources'], 1)
        self.assertEqual(overview['approved_bookings'], 1)
        self.assertEqual(overview['booked_hours'], 1.0)

        type_filter = {'resource_type_id': self.resource_type.pk}
        self.assertEqual(
            self.report(selectors.overview_report, filters=type_filter)[
                'approved_bookings'
            ],
            4,
        )

    def test_empty_window_returns_zeros_and_empty_arrays(self):
        empty_start = datetime(2026, 3, 1, tzinfo=datetime_timezone.utc)
        empty_end = empty_start + timedelta(days=1)
        overview = selectors.overview_report(
            self.admin_membership, empty_start, empty_end
        )
        peak = selectors.peak_period_report(
            self.admin_membership, empty_start, empty_end
        )

        self.assertEqual(overview['approved_bookings'], 0)
        self.assertEqual(overview['booked_hours'], 0.0)
        self.assertEqual(overview['pending_demand'], 0)
        self.assertEqual(overview['window']['start'], empty_start.isoformat())
        self.assertEqual(peak['results'], [])
        self.assertIsNone(peak['peak'])

    def test_overview_never_exposes_a_utilisation_percentage(self):
        overview = self.report(selectors.overview_report)

        self.assertEqual(overview['utilisation'], 'deferred')
        self.assertNotIn('utilisation_percentage', overview)
        self.assertNotIn('available_hours', overview)
