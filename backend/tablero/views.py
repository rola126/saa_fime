"""API del Tablero de la dirección (``/api/tablero/``)."""

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.serializers import PeriodoSerializer

from . import pdf, services


def _periodo(request):
    entrada = PeriodoSerializer(data=request.query_params)
    entrada.is_valid(raise_exception=True)
    hoy = timezone.localdate()
    desde = entrada.validated_data.get("desde") or hoy.replace(day=1)
    hasta = entrada.validated_data.get("hasta") or max(hoy, desde)
    return desde, hasta


class ResumenTableroView(APIView):
    """Indicadores consolidados del periodo y comparativo previo."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Solo consulta los módulos actualmente encendidos."""
        desde, hasta = _periodo(request)
        return Response(services.resumen_ejecutivo(desde, hasta))


class InformeTableroPdfView(APIView):
    """Descarga el informe ejecutivo en PDF listo para junta o archivo."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Entrega el PDF con ``Cache-Control: private, no-store``."""
        desde, hasta = _periodo(request)
        datos = services.resumen_ejecutivo(desde, hasta)
        respuesta = HttpResponse(
            pdf.generar_informe(datos), content_type="application/pdf"
        )
        nombre = f"informe-fime-{desde}-{hasta}.pdf"
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta
