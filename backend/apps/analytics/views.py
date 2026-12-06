from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.status import HTTP_400_BAD_REQUEST, HTTP_404_NOT_FOUND
from rest_framework.views import APIView

from apps.institutions.permissions import get_active_membership

from . import selectors
from .selectors import REPORTING_ROLES


class AnalyticsDomainAPIException(APIException):
    def __init__(self, error, status_code):
        self.status_code = status_code
        super().__init__(
            detail={'code': error.code, 'detail': error.detail},
            code=error.code,
        )


def _run(operation):
    try:
        return operation()
    except selectors.AnalyticsNotFound as error:
        raise AnalyticsDomainAPIException(
            error,
            HTTP_404_NOT_FOUND,
        ) from error
    except selectors.AnalyticsError as error:
        raise AnalyticsDomainAPIException(
            error,
            HTTP_400_BAD_REQUEST,
        ) from error


class AnalyticsBaseView(APIView):
    """Shared reporting context: role check, window and scoped filters."""

    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        membership = get_active_membership(request)
        if membership.role not in REPORTING_ROLES:
            raise PermissionDenied(
                'Reporting requires an Institution Admin or Campus Manager role.'
            )
        self.membership = membership
        self.window_start, self.window_end = _run(
            lambda: selectors.parse_window(
                request.query_params.get('start'),
                request.query_params.get('end'),
            )
        )
        self.filters = _run(
            lambda: selectors.resolve_filters(request.query_params)
        )

    def report(self, builder, **extra):
        payload = _run(
            lambda: builder(
                self.membership,
                self.window_start,
                self.window_end,
                filters=self.filters,
                **extra,
            )
        )
        return Response(payload)


class AnalyticsOverviewView(AnalyticsBaseView):
    def get(self, request):
        return self.report(selectors.overview_report)


class AnalyticsResourceView(AnalyticsBaseView):
    def get(self, request):
        ordering = _run(
            lambda: selectors.parse_ordering(request.query_params.get('ordering'))
        )
        limit = _run(
            lambda: selectors.parse_limit(request.query_params.get('limit'))
        )
        return self.report(
            selectors.resource_report,
            ordering=ordering,
            limit=limit,
        )


class AnalyticsPeakPeriodView(AnalyticsBaseView):
    def get(self, request):
        return self.report(selectors.peak_period_report)


class AnalyticsCampusView(AnalyticsBaseView):
    def get(self, request):
        return self.report(selectors.campus_report)
