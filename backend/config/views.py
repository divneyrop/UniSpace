from django.db import connection
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


@method_decorator(never_cache, name='dispatch')
class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
                cursor.fetchone()
        except Exception:  # noqa: BLE001 - response must not expose database errors
            return Response(
                {'status': 'unavailable', 'checks': {'database': 'error'}},
                status=503,
            )
        return Response({'status': 'ok', 'checks': {'database': 'ok'}})
