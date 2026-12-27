"""API de capacitación y certificaciones (``/api/capacitacion/``)."""

import io
from datetime import timedelta

import openpyxl
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from openpyxl.styles import Font
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from constancias.gestion import busca_nombre
from constancias.models import permisos_de
from constancias.reportes import _agregar

from .models import RegistroCapacitacion
from .serializers import (
    DIAS_ALERTA,
    ConstanciaPdfSerializer,
    RegistroCapacitacionSerializer,
)


class ManejaCapacitacion(IsAuthenticated):
    """El administrador o quien registra capacitaciones y descarga el Excel."""

    message = "No tienes permiso para modificar capacitaciones."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).maneja_capacitacion
        )


class RegistroCapacitacionViewSet(viewsets.ModelViewSet):
    """Cursos, certificaciones, PRODEP/SNI y constancias PDF del personal."""

    serializer_class = RegistroCapacitacionSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Consultar va con entrar; editar, subir PDF y Excel requieren administrar."""
        solo_ver = self.action in ("list", "retrieve", "resumen") or (
            self.action == "constancia" and self.request.method == "GET"
        )
        return [IsAuthenticated() if solo_ver else ManejaCapacitacion()]

    def get_queryset(self):
        """Filtra por tipo, estado de vigencia, empleado o búsqueda."""
        qs = RegistroCapacitacion.objects.sin_archivo().select_related(
            "empleado", "registrado_por"
        )
        if self.action != "list":
            return qs
        params = self.request.query_params
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if empleado := params.get("empleado", "").strip():
            if empleado.isdigit():
                qs = qs.filter(empleado_id=int(empleado))
            else:
                qs = qs.filter(empleado__expediente=empleado)
        estado = params.get("estado", "todos")
        hoy = timezone.localdate()
        if estado == "vencidas":
            qs = qs.filter(vence__lt=hoy)
        elif estado == "por_vencer":
            qs = qs.filter(vence__gte=hoy, vence__lte=hoy + timedelta(days=DIAS_ALERTA))
        elif estado == "vigentes":
            qs = qs.filter(Q(vence=None) | Q(vence__gte=hoy))
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("nombre", texto)
                | busca_nombre("institucion", texto)
                | busca_nombre("empleado__nombre", texto)
                | Q(empleado__expediente__icontains=texto)
            )
        return qs

    def perform_create(self, serializer):
        """Guarda quién registró la capacitación."""
        registro = serializer.save(registrado_por=self.request.user)
        serializer.instance = self.get_queryset().get(pk=registro.pk)

    @action(
        detail=True,
        methods=["get", "post", "delete"],
        parser_classes=[MultiPartParser],
    )
    def constancia(self, request, pk=None):
        """Descarga, sube o borra el PDF de la constancia."""
        registro = RegistroCapacitacion.objects.get(pk=self.get_object().pk)
        if request.method == "GET":
            if not registro.constancia_pdf:
                return Response(
                    {"detail": "Este registro no tiene constancia en PDF."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            respuesta = HttpResponse(
                bytes(registro.constancia_pdf), content_type="application/pdf"
            )
            nombre = f"constancia-{registro.pk}.pdf"
            respuesta["Content-Disposition"] = f'inline; filename="{nombre}"'
            respuesta["Cache-Control"] = "private, no-store"
            return respuesta
        if request.method == "DELETE":
            registro.constancia_pdf = None
            registro.constancia_nombre = ""
            registro.save(update_fields=["constancia_pdf", "constancia_nombre"])
            return Response(status=status.HTTP_204_NO_CONTENT)
        entrada = ConstanciaPdfSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nombre, contenido = entrada.validated_data["archivo"]
        registro.constancia_pdf = contenido
        registro.constancia_nombre = nombre
        registro.save(update_fields=["constancia_pdf", "constancia_nombre"])
        return Response(
            RegistroCapacitacionSerializer(self.get_queryset().get(pk=registro.pk)).data
        )

    @action(detail=False)
    def personas(self, request):
        """Lista de empleados para elegir a quién registrar la capacitación."""
        from constancias.models import Empleado

        return Response(
            list(
                Empleado.objects.order_by("nombre", "expediente").values(
                    "id", "nombre", "expediente"
                )
            )
        )

    @action(detail=False)
    def resumen(self, request):
        """Indicadores para Dirección y alertas de vencimiento (60 días)."""
        hoy = timezone.localdate()
        limite = hoy + timedelta(days=DIAS_ALERTA)
        base = RegistroCapacitacion.objects.all()
        por_tipo = {
            fila["tipo"]: fila["total"]
            for fila in base.values("tipo").annotate(total=Count("id"))
        }
        horas_anio = (
            base.filter(fecha__year=hoy.year).aggregate(total=Sum("horas"))["total"]
            or 0
        )
        return Response(
            {
                "total": base.count(),
                "vencidas": base.filter(vence__lt=hoy).count(),
                "por_vencer": base.filter(vence__gte=hoy, vence__lte=limite).count(),
                "horas_anio": horas_anio,
                "empleados_anio": base.filter(fecha__year=hoy.year)
                .values("empleado")
                .distinct()
                .count(),
                "por_tipo": por_tipo,
            }
        )

    @action(detail=False)
    def excel(self, request):
        """Exporta todos los registros a Excel para evidencias CACEI/SEAES."""
        if not permisos_de(request.user).maneja_capacitacion:
            return Response(
                {"detail": "No tienes permiso para descargar este Excel."},
                status=status.HTTP_403_FORBIDDEN,
            )
        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.title = "Capacitación"
        encabezados = [
            "Expediente",
            "Empleado",
            "Puesto",
            "Tipo",
            "Nombre",
            "Institución",
            "Horas",
            "Fecha",
            "Vence",
            "Con constancia",
            "Notas",
        ]
        hoja.append(encabezados)
        for celda in hoja[1]:
            celda.font = Font(bold=True)
        for r in (
            RegistroCapacitacion.objects.sin_archivo()
            .select_related("empleado")
            .order_by("empleado__nombre", "-fecha")
        ):
            _agregar(
                hoja,
                [
                    r.empleado.expediente,
                    r.empleado.nombre,
                    r.empleado.puesto,
                    r.get_tipo_display(),
                    r.nombre,
                    r.institucion,
                    r.horas,
                    str(r.fecha),
                    str(r.vence or ""),
                    "Sí" if r.con_constancia else "No",
                    r.notas,
                ],
            )
        hoja.freeze_panes = "A2"
        salida = io.BytesIO()
        libro.save(salida)
        respuesta = HttpResponse(
            salida.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = 'attachment; filename="capacitacion.xlsx"'
        return respuesta
