"""API de actividades extracurriculares (``/api/extracurriculares/``)."""

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from acceso.modulos import encendidos
from constancias.gestion import busca_nombre
from constancias.models import Alumno, permisos_de
from solicitudes.views import PortalView

from . import excel, pdf, services
from .models import (
    ActividadAE,
    AreaAE,
    AsistenciaAE,
    InscripcionAE,
    LiberacionAE,
    SesionAE,
)
from .serializers import (
    ActividadAEDetalleSerializer,
    ActividadAESerializer,
    AreaAESerializer,
    CancelarInscripcionSerializer,
    InscribirAlumnoSerializer,
    InscribirsePortalSerializer,
    InscripcionAESerializer,
    LiberacionAESerializer,
    LiberarLoteSerializer,
    PaseListaSerializer,
    PersonaOpcionSerializer,
    ProgramaPdfSerializer,
    RechazoActividadSerializer,
    SesionAESerializer,
)

User = get_user_model()


class PuedeAprobarAE(IsAuthenticated):
    """Administrador, coordinador o quien libera AE."""

    message = "No tienes permiso para aprobar actividades ni ver reportes de AE."

    def has_permission(self, request, view) -> bool:
        """Verifica permiso de coordinación o liberación."""
        if not super().has_permission(request, view):
            return False
        perms = permisos_de(request.user)
        return perms.coordina_extracurriculares or perms.libera_extracurriculares


class PuedeLiberarAE(IsAuthenticated):
    """Administrador o quien puede liberar AE1..AE6."""

    message = "No tienes permiso para liberar actividades extracurriculares."

    def has_permission(self, request, view) -> bool:
        """Verifica permiso de liberación."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).libera_extracurriculares
        )


def _puede_operar(usuario, actividad: ActividadAE) -> bool:
    perms = permisos_de(usuario)
    if perms.coordina_extracurriculares or perms.libera_extracurriculares:
        return True
    if actividad.creada_por_id == usuario.id:
        return True
    return actividad.encargados.filter(pk=usuario.id).exists()


def _exigir_operar(usuario, actividad: ActividadAE) -> None:
    if not _puede_operar(usuario, actividad):
        raise PermissionDenied(
            "Solo quien creó la actividad, un encargado o coordinación "
            "puede hacer esto."
        )


class AreaAEViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Áreas oficiales de actividades extracurriculares y sus topes."""

    serializer_class = AreaAESerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Todos los del módulo ven áreas; editarlas requiere coordinación."""
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [PuedeAprobarAE()]

    def get_queryset(self):
        """Lista todas las áreas ordenadas por orden."""
        return AreaAE.objects.all().order_by("orden", "nombre")


class ActividadAEViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Gestión de actividades, programa PDF, sesiones, inscritos y asistencia."""

    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_serializer_class(self):
        """Detalle completo al abrir una actividad."""
        if self.action == "retrieve":
            return ActividadAEDetalleSerializer
        return ActividadAESerializer

    def get_queryset(self):
        """Evita cargar bytes del PDF y precarga relaciones."""
        qs = (
            ActividadAE.objects.sin_programa()
            .select_related("area", "creada_por", "revisada_por")
            .prefetch_related("carreras", "encargados")
            .annotate(
                inscritos_activos=Count(
                    "inscripciones",
                    filter=Q(inscripciones__estado=InscripcionAE.Estado.ACTIVA),
                )
            )
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related(
                "sesiones", "inscripciones__alumno", "inscripciones__asistencias"
            )
        if self.action != "list":
            return qs
        params = self.request.query_params
        if periodo := params.get("periodo", "").strip():
            qs = qs.filter(periodo=periodo)
        if area := params.get("area", "").strip():
            qs = (
                qs.filter(area_id=area)
                if area.isdigit()
                else qs.filter(area__clave=area)
            )
        if estado := params.get("estado", "").strip():
            qs = qs.filter(estado=estado)
        if modalidad := params.get("modalidad", "").strip():
            qs = qs.filter(modalidad=modalidad)
        if texto := params.get("q", "").strip()[:80]:
            qs = qs.filter(
                busca_nombre("nombre", texto)
                | busca_nombre("area__nombre", texto)
                | busca_nombre("ubicacion", texto)
            )
        return qs

    def perform_create(self, serializer):
        """Toda actividad propuesta nace pendiente de aprobación."""
        actividad = serializer.save(
            creada_por=self.request.user,
            estado=ActividadAE.Estado.PENDIENTE,
        )
        serializer.instance = self.get_queryset().get(pk=actividad.pk)

    def perform_update(self, serializer):
        """Coordinación edita cualquiera; el creador solo mientras no esté aprobada."""
        actividad = serializer.instance
        perms = permisos_de(self.request.user)
        coordina = perms.coordina_extracurriculares or perms.libera_extracurriculares
        if not coordina and not (
            actividad.creada_por_id == self.request.user.id
            and actividad.estado
            in (ActividadAE.Estado.PENDIENTE, ActividadAE.Estado.RECHAZADA)
        ):
            raise PermissionDenied("No tienes permiso para editar esta actividad.")
        guardada = serializer.save()
        serializer.instance = self.get_queryset().get(pk=guardada.pk)

    @action(detail=True, methods=["post"], permission_classes=[PuedeAprobarAE])
    def aprobar(self, request, pk=None):
        """Aprueba una actividad pendiente o previamente rechazada."""
        actividad = self.get_object()
        if actividad.estado not in (
            ActividadAE.Estado.PENDIENTE,
            ActividadAE.Estado.RECHAZADA,
        ):
            return Response(
                {"detail": "Solo se aprueban actividades pendientes o rechazadas."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        actividad.estado = ActividadAE.Estado.APROBADA
        actividad.motivo_rechazo = ""
        actividad.revisada_por = request.user
        actividad.revisada_en = timezone.now()
        actividad.save(
            update_fields=["estado", "motivo_rechazo", "revisada_por", "revisada_en"]
        )
        return Response(
            ActividadAESerializer(
                self.get_queryset().get(pk=actividad.pk), context={"request": request}
            ).data
        )

    @action(detail=True, methods=["post"], permission_classes=[PuedeAprobarAE])
    def rechazar(self, request, pk=None):
        """Rechaza una actividad exigiendo motivo."""
        actividad = self.get_object()
        entrada = RechazoActividadSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        actividad.estado = ActividadAE.Estado.RECHAZADA
        actividad.motivo_rechazo = entrada.validated_data["motivo"]
        actividad.revisada_por = request.user
        actividad.revisada_en = timezone.now()
        actividad.save(
            update_fields=["estado", "motivo_rechazo", "revisada_por", "revisada_en"]
        )
        return Response(
            ActividadAESerializer(
                self.get_queryset().get(pk=actividad.pk), context={"request": request}
            ).data
        )

    @action(detail=True, methods=["post"], permission_classes=[PuedeAprobarAE])
    def cancelar(self, request, pk=None):
        """Cancela una actividad."""
        actividad = self.get_object()
        if actividad.estado == ActividadAE.Estado.CANCELADA:
            return Response(
                {"detail": "Esta actividad ya está cancelada."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        actividad.estado = ActividadAE.Estado.CANCELADA
        actividad.revisada_por = request.user
        actividad.revisada_en = timezone.now()
        actividad.save(update_fields=["estado", "revisada_por", "revisada_en"])
        return Response(
            ActividadAESerializer(
                self.get_queryset().get(pk=actividad.pk), context={"request": request}
            ).data
        )

    @action(
        detail=True,
        methods=["get", "post", "delete"],
        parser_classes=[MultiPartParser],
    )
    def programa(self, request, pk=None):
        """Descarga, sube o elimina el programa en PDF (máximo 10 MB)."""
        actividad = ActividadAE.objects.get(pk=self.get_object().pk)
        if request.method == "GET":
            if not actividad.programa_pdf:
                return Response(
                    {"detail": "Esta actividad no tiene programa en PDF."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            resp = HttpResponse(
                bytes(actividad.programa_pdf), content_type="application/pdf"
            )
            nombre = f"programa-ae-{actividad.pk}.pdf"
            resp["Content-Disposition"] = f'inline; filename="{nombre}"'
            resp["Cache-Control"] = "private, no-store"
            return resp
        _exigir_operar(request.user, actividad)
        if request.method == "DELETE":
            actividad.programa_pdf = None
            actividad.programa_nombre = ""
            actividad.save(update_fields=["programa_pdf", "programa_nombre"])
            return Response(status=status.HTTP_204_NO_CONTENT)
        entrada = ProgramaPdfSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nombre, contenido = entrada.validated_data["archivo"]
        actividad.programa_pdf = contenido
        actividad.programa_nombre = nombre
        actividad.save(update_fields=["programa_pdf", "programa_nombre"])
        return Response(
            ActividadAESerializer(
                self.get_queryset().get(pk=actividad.pk), context={"request": request}
            ).data
        )

    @action(detail=True, methods=["get", "post"])
    def sesiones(self, request, pk=None):
        """Lista o agrega sesiones a la actividad."""
        actividad = self.get_object()
        if request.method == "GET":
            return Response(
                SesionAESerializer(actividad.sesiones.all(), many=True).data
            )
        _exigir_operar(request.user, actividad)
        entrada = SesionAESerializer(
            data=request.data, context={"actividad": actividad}
        )
        entrada.is_valid(raise_exception=True)
        sesion = entrada.save(actividad=actividad)
        return Response(SesionAESerializer(sesion).data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["patch", "delete"],
        url_path=r"sesiones/(?P<sid>\d+)",
    )
    def sesion_detalle(self, request, pk=None, sid=None):
        """Edita o elimina una sesión existente."""
        actividad = self.get_object()
        _exigir_operar(request.user, actividad)
        sesion = get_object_or_404(SesionAE, pk=sid, actividad=actividad)
        if request.method == "DELETE":
            sesion.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        entrada = SesionAESerializer(
            sesion,
            data=request.data,
            partial=True,
            context={"actividad": actividad},
        )
        entrada.is_valid(raise_exception=True)
        entrada.save()
        return Response(entrada.data)

    @action(detail=True, methods=["post"])
    def inscribir(self, request, pk=None):
        """Inscribe por matrícula; avisa sin bloquear si el área ya se cubrió."""
        actividad = self.get_object()
        _exigir_operar(request.user, actividad)
        entrada = InscribirAlumnoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        matricula = entrada.validated_data["matricula"].strip()
        alumno = get_object_or_404(Alumno, matricula=matricula)
        inscripcion, aviso = services.inscribir_alumno(
            alumno, actividad, por=request.user, desde_portal=False
        )
        insc_cargada = (
            InscripcionAE.objects.select_related("alumno")
            .prefetch_related("asistencias")
            .get(pk=inscripcion.pk)
        )
        return Response(
            {
                "inscripcion": InscripcionAESerializer(insc_cargada).data,
                "aviso_ae": aviso,
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="cancelar-inscripcion")
    def cancelar_inscripcion(self, request, pk=None):
        """Cancela la inscripción de un alumno en esta actividad."""
        actividad = self.get_object()
        _exigir_operar(request.user, actividad)
        entrada = CancelarInscripcionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        inscripcion = get_object_or_404(
            InscripcionAE, pk=entrada.validated_data["inscripcion"], actividad=actividad
        )
        services.cancelar_inscripcion(inscripcion, desde_portal=False)
        return Response({"ok": True})

    @action(detail=True, methods=["get", "post"])
    def asistencia(self, request, pk=None):
        """Consulta o guarda el pase de lista de una sesión."""
        actividad = self.get_object()
        if request.method == "GET":
            sid = request.query_params.get("sesion", "")
            sesion = (
                get_object_or_404(SesionAE, pk=sid, actividad=actividad)
                if sid.isdigit()
                else actividad.sesiones.first()
            )
            if not sesion:
                return Response({"sesion": None, "registros": []})
            activas = list(
                InscripcionAE.objects.filter(
                    actividad=actividad, estado=InscripcionAE.Estado.ACTIVA
                ).select_related("alumno")
            )
            por_insc = {
                a.inscripcion_id: a for a in AsistenciaAE.objects.filter(sesion=sesion)
            }
            registros = []
            for insc in activas:
                reg = por_insc.get(insc.id)
                registros.append(
                    {
                        "inscripcion": insc.id,
                        "matricula": insc.alumno.matricula,
                        "alumno_nombre": insc.alumno.nombre,
                        "carrera": insc.alumno.carrera,
                        "asistio": bool(reg and reg.asistio),
                        "horas_acreditadas": round(float(reg.horas_acreditadas), 2)
                        if reg
                        else round(float(sesion.horas_valor), 2),
                        "observacion": reg.observacion if reg else "",
                    }
                )
            return Response(
                {
                    "sesion": SesionAESerializer(sesion).data,
                    "registros": registros,
                }
            )
        _exigir_operar(request.user, actividad)
        entrada = PaseListaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        sesion = get_object_or_404(
            SesionAE, pk=entrada.validated_data["sesion"], actividad=actividad
        )
        guardadas = services.registrar_asistencias(
            sesion, entrada.validated_data["registros"], request.user
        )
        return Response({"guardadas": len(guardadas)})


class ResumenAEView(APIView):
    """Resumen ejecutivo del módulo de actividades extracurriculares."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Totales de actividades, inscripciones, candidatos y rezago."""
        periodo = request.query_params.get("periodo", "").strip() or None
        return Response(services.resumen_modulo(periodo))


class PersonasAEView(APIView):
    """Usuarios activos para asignar encargados de actividades."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Lista compacta de usuarios activos."""
        usuarios = User.objects.filter(is_active=True).order_by(
            "first_name", "username"
        )
        return Response(PersonaOpcionSerializer(usuarios, many=True).data)


class CandidatosLiberacionView(APIView):
    """Alumnos listos para liberar AE1..AE6 en el periodo."""

    permission_classes = [PuedeAprobarAE]

    def get(self, request):
        """Devuelve candidatos respetando el límite de 2 por semestre."""
        periodo = request.query_params.get("periodo", "").strip() or None
        carrera = request.query_params.get("carrera", "").strip()
        return Response(services.candidatos_liberacion(periodo, carrera))


class LiberarAEView(APIView):
    """Libera individual o masivamente niveles AE."""

    permission_classes = [PuedeLiberarAE]

    def post(self, request):
        """Ejecuta liberaciones secuenciales AE1..AE6."""
        entrada = LiberarLoteSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        creadas = services.liberar_alumnos(
            entrada.validated_data["alumnos"],
            entrada.validated_data["periodo"],
            request.user,
            cantidad=entrada.validated_data["cantidad"],
            observaciones=entrada.validated_data["observaciones"],
        )
        qs = (
            LiberacionAE.objects.filter(pk__in=[c.pk for c in creadas])
            .select_related("alumno", "liberada_por")
            .order_by("alumno_id", "nivel")
        )
        return Response(
            {"liberaciones": LiberacionAESerializer(qs, many=True).data},
            status=status.HTTP_201_CREATED,
        )


class LiberacionesHistorialView(APIView):
    """Historial de liberaciones AE emitidas."""

    permission_classes = [PuedeAprobarAE]

    def get(self, request):
        """Filtra opcionalmente por periodo, carrera o matrícula/nombre."""
        qs = LiberacionAE.objects.select_related("alumno", "liberada_por").all()
        if periodo := request.query_params.get("periodo", "").strip():
            qs = qs.filter(periodo=periodo)
        if carrera := request.query_params.get("carrera", "").strip():
            qs = qs.filter(alumno__carrera__iexact=carrera)
        if q := request.query_params.get("q", "").strip()[:60]:
            qs = qs.filter(
                Q(alumno__matricula__icontains=q) | busca_nombre("alumno__nombre", q)
            )
        return Response(LiberacionAESerializer(qs[:200], many=True).data)


class LiberacionPdfView(APIView):
    """Descarga la constancia PDF de una liberación AE."""

    permission_classes = [PuedeAprobarAE]

    def get(self, request, pk: int):
        """Entrega el PDF con ``Cache-Control: private, no-store``."""
        liberacion = get_object_or_404(
            LiberacionAE.objects.select_related("alumno", "liberada_por"), pk=pk
        )
        resp = HttpResponse(
            pdf.constancia_liberacion_pdf(liberacion), content_type="application/pdf"
        )
        nombre = f"constancia-{liberacion.folio}.pdf"
        resp["Content-Disposition"] = f'inline; filename="{nombre}"'
        resp["Cache-Control"] = "private, no-store"
        return resp


class AvanceAEView(APIView):
    """Reporte de avance por carrera, por área y por alumno."""

    permission_classes = [PuedeAprobarAE]

    def get(self, request):
        """JSON del avance extracurricular."""
        periodo = request.query_params.get("periodo", "").strip() or None
        carrera = request.query_params.get("carrera", "").strip()
        q = request.query_params.get("q", "").strip()
        return Response(services.avance_alumnos(periodo, carrera, q))


class AvanceAEExcelView(APIView):
    """Descarga del reporte de avance en Excel."""

    permission_classes = [PuedeAprobarAE]

    def get(self, request):
        """Archivo ``.xlsx`` con tres hojas."""
        periodo = request.query_params.get("periodo", "").strip() or None
        carrera = request.query_params.get("carrera", "").strip()
        q = request.query_params.get("q", "").strip()
        return excel.avance_en_excel(services.avance_alumnos(periodo, carrera, q))


class RezagoAEView(APIView):
    """Reporte de alumnos activos en rezago (>15 días o sin horas)."""

    permission_classes = [PuedeAprobarAE]

    def get(self, request):
        """JSON del rezago extracurricular."""
        periodo = request.query_params.get("periodo", "").strip() or None
        carrera = request.query_params.get("carrera", "").strip()
        return Response(services.alumnos_en_rezago(periodo, carrera))


class RezagoAEExcelView(APIView):
    """Descarga del reporte de rezago en Excel."""

    permission_classes = [PuedeAprobarAE]

    def get(self, request):
        """Archivo ``.xlsx`` con los alumnos rezagados."""
        periodo = request.query_params.get("periodo", "").strip() or None
        carrera = request.query_params.get("carrera", "").strip()
        return excel.rezago_en_excel(services.alumnos_en_rezago(periodo, carrera))


# --- Portal del alumno -------------------------------------------------------
class _PortalAEView(PortalView):
    """Exige el módulo Extracurriculares encendido además de la sesión del alumno."""

    def initial(self, request, *args, **kwargs):
        if "extracurriculares" not in encendidos():
            raise NotFound
        super().initial(request, *args, **kwargs)


class PortalInscribirseAEView(_PortalAEView):
    """El alumno se inscribe; avisa sin bloquear si ya cubrió el área."""

    def post(self, request):
        """Devuelve la página actualizada del alumno más ``aviso_ae``."""
        entrada = InscribirsePortalSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        actividad = get_object_or_404(
            ActividadAE, pk=entrada.validated_data["actividad"]
        )
        _, aviso = services.inscribir_alumno(
            request.user.alumno, actividad, por=None, desde_portal=True
        )
        resp = self.datos(request.user)
        resp.data["aviso_ae"] = aviso
        return resp


class PortalCancelarInscripcionAEView(_PortalAEView):
    """El alumno cancela una inscripción sin asistencias acreditadas."""

    def post(self, request):
        """Cancela solo si pertenece al alumno."""
        entrada = CancelarInscripcionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        inscripcion = get_object_or_404(
            InscripcionAE,
            pk=entrada.validated_data["inscripcion"],
            alumno=request.user.alumno,
        )
        services.cancelar_inscripcion(inscripcion, desde_portal=True)
        return self.datos(request.user)


class PortalConstanciaAEView(_PortalAEView):
    """El alumno descarga su constancia de liberación AE en PDF."""

    def get(self, request, pk: int):
        """Solo permite descargar liberaciones propias."""
        liberacion = get_object_or_404(
            LiberacionAE.objects.select_related("alumno", "liberada_por"),
            pk=pk,
            alumno=request.user.alumno,
        )
        resp = HttpResponse(
            pdf.constancia_liberacion_pdf(liberacion), content_type="application/pdf"
        )
        resp["Content-Disposition"] = (
            f'inline; filename="constancia-{liberacion.folio}.pdf"'
        )
        resp["Cache-Control"] = "private, no-store"
        return resp


class PortalProgramaAEView(_PortalAEView):
    """El alumno consulta el programa PDF de una actividad aprobada."""

    def get(self, request, pk: int):
        """Solo entrega el programa si la actividad está aprobada."""
        actividad = get_object_or_404(
            ActividadAE, pk=pk, estado=ActividadAE.Estado.APROBADA
        )
        if not actividad.programa_pdf:
            raise NotFound("Esta actividad no tiene programa en PDF.")
        resp = HttpResponse(
            bytes(actividad.programa_pdf), content_type="application/pdf"
        )
        resp["Content-Disposition"] = (
            f'inline; filename="programa-ae-{actividad.pk}.pdf"'
        )
        resp["Cache-Control"] = "private, no-store"
        return resp
