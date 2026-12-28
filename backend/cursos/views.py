"""Vistas del módulo Cursos y diplomados (personal, público y aula LMS)."""

import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Prefetch, Q
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from acceso.modulos import encendidos
from badges.models import Insignia
from constancias.gestion import busca_nombre
from constancias.models import Alumno, normalizar_codigo, permisos_de
from constancias.seguridad import ObjetoJSONParser
from pagos.models import Concepto

from . import acceso, services
from .excel import exportar_inscripciones_excel
from .models import (
    MAX_MATERIALES_POR_LECCION,
    AsistenciaSesion,
    AvanceLeccion,
    AvisoCurso,
    Curso,
    EntregaCurso,
    Evaluacion,
    InscripcionCurso,
    IntentoEvaluacion,
    Leccion,
    MaterialLeccion,
    MensajeCurso,
    ModuloCurso,
    Pregunta,
    SesionCurso,
)
from .pdf import constancia_curso_pdf
from .permissions import PuedeManejarCursos, PuedeUsarCursos, puede_editar_curso
from .serializers import (
    AsistenciaSerializer,
    AvisoCursoSerializer,
    CambiarContrasenaSerializer,
    CrearMensajeAulaSerializer,
    CursoDetalleAdminSerializer,
    CursoPublicoSerializer,
    CursoResumenSerializer,
    DuplicarCursoSerializer,
    EntrarExternoSerializer,
    EntregaAdminSerializer,
    EvaluacionAdminSerializer,
    InscribirCursoAdminSerializer,
    InscribirCursoAulaSerializer,
    InscribirMasivoSerializer,
    InscripcionAdminSerializer,
    IntentarEvaluacionSerializer,
    LeccionAdminSerializer,
    MaterialLeccionSerializer,
    MensajeCursoSerializer,
    ModuloAdminSerializer,
    PasarListaSesionSerializer,
    PreguntaAdminSerializer,
    PreguntaAlumnoSerializer,
    RecuperarCodigoSerializer,
    RegistroExternoSerializer,
    RestablecerContrasenaSerializer,
    RevisarEntregaSerializer,
    SesionCursoSerializer,
)


def _base_url(request) -> str:
    """URL pública base para códigos QR y enlaces de verificación."""
    if settings.DIRECCION_ALUMNOS:
        return settings.DIRECCION_ALUMNOS.rstrip("/")
    return request.build_absolute_uri("/").rstrip("/")


def _respuesta_pdf(datos: bytes, nombre: str, *, inline: bool = False) -> HttpResponse:
    """Respuesta HTTP segura para archivos PDF."""
    disposicion = "inline" if inline else "attachment"
    resp = HttpResponse(datos, content_type="application/pdf")
    resp["Content-Disposition"] = f'{disposicion}; filename="{nombre}"'
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def _respuesta_material(
    material: MaterialLeccion, *, inline: bool = False
) -> HttpResponse:
    """Respuesta HTTP segura para materiales de lección (inline solo PDF/imagen)."""
    permite_inline = material.tipo in (
        MaterialLeccion.TipoMaterial.PDF,
        MaterialLeccion.TipoMaterial.IMAGEN,
    )
    disposicion = "inline" if (inline and permite_inline) else "attachment"
    resp = HttpResponse(bytes(material.contenido), content_type=material.mime)
    resp["Content-Disposition"] = f'{disposicion}; filename="{material.nombre_archivo}"'
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def _exigir_cursos_encendido() -> None:
    if "cursos" not in encendidos():
        raise NotFound("El módulo Cursos y diplomados está apagado.")


def _qs_cursos_detalle():
    materiales_qs = MaterialLeccion.objects.sin_contenido().order_by("orden", "id")
    lecciones_qs = (
        Leccion.objects.sin_pdf()
        .prefetch_related(Prefetch("materiales", queryset=materiales_qs))
        .order_by("orden", "id")
    )
    modulos_qs = ModuloCurso.objects.prefetch_related(
        Prefetch("lecciones", queryset=lecciones_qs)
    ).order_by("orden", "id")
    evals_qs = Evaluacion.objects.prefetch_related("preguntas").order_by("orden", "id")
    return Curso.objects.select_related(
        "concepto", "concepto_externo", "insignia", "instructor_usuario"
    ).prefetch_related(
        Prefetch("modulos", queryset=modulos_qs),
        Prefetch("evaluaciones", queryset=evals_qs),
    )


def _qs_inscripciones():
    return (
        InscripcionCurso.objects.select_related(
            "curso",
            "curso__concepto",
            "curso__concepto_externo",
            "curso__insignia",
            "alumno",
            "cuenta_externa",
            "ficha",
            "credencial_badge",
        )
        .prefetch_related("ficha__pagos")
        .order_by("-inscrita_en", "-id")
    )


# --- Personal ---------------------------------------------------------------
class ResumenCursosView(APIView):
    """Indicadores del módulo para la portada y tableros."""

    permission_classes = [PuedeUsarCursos]

    def get(self, request):
        """Devuelve contadores de cursos, inscritos y entregas por revisar."""
        return Response(services.resumen_modulo())


class OpcionesCursosView(APIView):
    """Catálogos auxiliares para formularios de creación de cursos."""

    permission_classes = [PuedeUsarCursos]

    def get(self, request):
        """Lista conceptos de pago activos, insignias activas e instructores."""
        conceptos = list(
            Concepto.objects.filter(activo=True, precio__gt=0)
            .order_by("nombre")
            .values("id", "clave", "nombre", "precio")
        )
        insignias = (
            list(
                Insignia.objects.filter(activa=True)
                .order_by("nombre")
                .values("id", "clave", "nombre", "tipo")
            )
            if "badges" in encendidos()
            else []
        )
        usuarios = list(
            get_user_model()
            .objects.filter(is_active=True)
            .order_by("first_name", "last_name", "username")
            .values("id", "username", "first_name", "last_name")
        )
        return Response(
            {
                "conceptos": [{**c, "precio": f"{c['precio']:.2f}"} for c in conceptos],
                "insignias": insignias,
                "instructores": [
                    {
                        "id": u["id"],
                        "nombre": (
                            f"{u['first_name']} {u['last_name']}".strip()
                            or u["username"]
                        ),
                    }
                    for u in usuarios
                ],
            }
        )


class CursoViewSet(viewsets.ModelViewSet):
    """CRUD del catálogo de cursos, talleres y diplomados."""

    pagination_class = None

    def get_queryset(self):
        """Devuelve cursos con módulos, lecciones y evaluaciones pre-cargadas."""
        qs = _qs_cursos_detalle()
        tipo = self.request.query_params.get("tipo", "").strip()
        publicado = self.request.query_params.get("publicado", "").strip()
        q = self.request.query_params.get("q", "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        if publicado in ("true", "1"):
            qs = qs.filter(publicado=True)
        elif publicado in ("false", "0"):
            qs = qs.filter(publicado=False)
        if q:
            qs = qs.filter(
                busca_nombre("titulo", q)
                | Q(clave__icontains=q)
                | busca_nombre("instructor_nombre", q)
            )
        return qs

    def get_serializer_class(self):
        """Detalle completo en retrieve y acciones de estructura."""
        if self.action in ("retrieve", "create", "update", "partial_update"):
            return CursoDetalleAdminSerializer
        return CursoResumenSerializer

    def get_permissions(self):
        """Lectura y gestión del contenido del curso asignado con ``usa_cursos``."""
        if self.action in (
            "list",
            "retrieve",
            "modulos",
            "evaluaciones",
            "estadisticas",
            "avisos",
            "mensajes",
            "sesiones",
        ):
            return [PuedeUsarCursos()]
        return [PuedeManejarCursos()]

    def perform_create(self, serializer):
        """Registra al usuario creador."""
        serializer.save(creado_por=self.request.user)

    @action(detail=True, methods=["get"], url_path="estadisticas")
    def estadisticas(self, request, pk=None):
        """Devuelve indicadores de desempeño e inscripción de este curso."""
        curso = self.get_object()
        return Response(services.estadisticas_curso(curso))

    @action(detail=True, methods=["get", "post"], url_path="avisos")
    def avisos(self, request, pk=None):
        """Lista o publica avisos internos para participantes del curso."""
        curso = self.get_object()
        if request.method == "GET":
            qs = AvisoCurso.objects.filter(curso=curso).select_related("creado_por")
            return Response(AvisoCursoSerializer(qs, many=True).data)
        if not puede_editar_curso(request.user, curso):
            raise PermissionDenied("No puedes publicar avisos en este curso.")
        ser = AvisoCursoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        aviso = ser.save(curso=curso, creado_por=request.user)
        return Response(
            AvisoCursoSerializer(aviso).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["get", "post"], url_path="mensajes")
    def mensajes(self, request, pk=None):
        """Lista dudas del curso o publica una respuesta como instructor."""
        curso = self.get_object()
        if request.method == "GET":
            qs = MensajeCurso.objects.filter(curso=curso).select_related(
                "leccion", "autor_usuario", "autor_alumno", "autor_externo"
            )
            leccion_id = request.query_params.get("leccion", "").strip()
            if leccion_id.isdigit():
                qs = qs.filter(leccion_id=int(leccion_id))
            return Response(
                MensajeCursoSerializer(qs, many=True, context={"request": request}).data
            )
        if not puede_editar_curso(request.user, curso):
            raise PermissionDenied("No puedes responder mensajes en este curso.")
        ser = MensajeCursoSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        leccion = ser.validated_data.get("leccion")
        if leccion is not None and leccion.modulo.curso_id != curso.id:
            raise ValidationError({"leccion": "La lección no pertenece a este curso."})
        msg = ser.save(curso=curso, autor_usuario=request.user)
        return Response(
            MensajeCursoSerializer(msg, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get", "post"], url_path="sesiones")
    def sesiones(self, request, pk=None):
        """Lista o programa sesiones del curso para pase de lista."""
        curso = self.get_object()
        if request.method == "GET":
            qs = SesionCurso.objects.filter(curso=curso).prefetch_related("asistencias")
            return Response(SesionCursoSerializer(qs, many=True).data)
        if not puede_editar_curso(request.user, curso):
            raise PermissionDenied("No puedes programar sesiones en este curso.")
        ser = SesionCursoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        sesion = ser.save(curso=curso)
        return Response(
            SesionCursoSerializer(sesion).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"], url_path="publicar")
    def publicar(self, request, pk=None):
        """Publica u oculta un curso en el catálogo abierto."""
        curso = self.get_object()
        valor = request.data.get("publicado")
        curso.publicado = bool(valor) if valor is not None else not curso.publicado
        curso.save(update_fields=["publicado"])
        return Response(
            CursoDetalleAdminSerializer(curso, context={"request": request}).data
        )

    @action(detail=True, methods=["post"], url_path="duplicar")
    def duplicar(self, request, pk=None):
        """Clona un curso como borrador con módulos, lecciones (y PDFs) y exámenes."""
        curso = self.get_object()
        ser = DuplicarCursoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        nuevo = services.duplicar_curso(
            curso,
            usuario=request.user,
            clave=ser.validated_data.get("clave", "").strip(),
            titulo=ser.validated_data.get("titulo", "").strip(),
        )
        nuevo = _qs_cursos_detalle().get(pk=nuevo.pk)
        return Response(
            CursoDetalleAdminSerializer(nuevo, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="liberar-vencidas")
    def liberar_vencidas(self, request, pk=None):
        """Libera inscripciones de este curso cuya ficha venció sin aviso."""
        curso = self.get_object()
        liberadas = services.liberar_vencidas(curso=curso)
        return Response({"liberadas": liberadas})

    @action(detail=True, methods=["post"], url_path="modulos")
    def modulos(self, request, pk=None):
        """Agrega un módulo al curso."""
        curso = self.get_object()
        if not puede_editar_curso(request.user, curso):
            raise PermissionDenied("No puedes editar este curso.")
        ser = ModuloAdminSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        modulo = ser.save(curso=curso)
        return Response(
            ModuloAdminSerializer(modulo).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"], url_path="evaluaciones")
    def evaluaciones(self, request, pk=None):
        """Agrega una evaluación autocalificable al curso."""
        curso = self.get_object()
        if not puede_editar_curso(request.user, curso):
            raise PermissionDenied("No puedes editar este curso.")
        ser = EvaluacionAdminSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        modulo = ser.validated_data.get("modulo")
        if modulo is not None and modulo.curso_id != curso.id:
            raise ValidationError({"modulo": "El módulo no pertenece a este curso."})
        evaluacion = ser.save(curso=curso)
        return Response(
            EvaluacionAdminSerializer(evaluacion).data, status=status.HTTP_201_CREATED
        )


class ModuloCursoViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Edición y borrado de módulos y alta de lecciones."""

    serializer_class = ModuloAdminSerializer
    permission_classes = [PuedeUsarCursos]

    def get_queryset(self):
        """Módulos con lecciones y materiales sin bytes binarios."""
        materiales = MaterialLeccion.objects.sin_contenido().order_by("orden", "id")
        lecciones = (
            Leccion.objects.sin_pdf()
            .prefetch_related(Prefetch("materiales", queryset=materiales))
            .order_by("orden", "id")
        )
        return ModuloCurso.objects.select_related("curso").prefetch_related(
            Prefetch("lecciones", queryset=lecciones)
        )

    def perform_update(self, serializer):
        """Solo administrador, ``maneja_cursos`` o instructor del curso."""
        if not puede_editar_curso(self.request.user, serializer.instance.curso):
            raise PermissionDenied("No puedes editar este módulo.")
        serializer.save()

    def perform_destroy(self, instance):
        """Solo administrador, ``maneja_cursos`` o instructor del curso."""
        if not puede_editar_curso(self.request.user, instance.curso):
            raise PermissionDenied("No puedes eliminar este módulo.")
        instance.delete()

    @action(detail=True, methods=["post"], url_path="lecciones")
    def lecciones(self, request, pk=None):
        """Agrega una lección dentro del módulo."""
        modulo = self.get_object()
        if not puede_editar_curso(request.user, modulo.curso):
            raise PermissionDenied("No puedes editar este módulo.")
        ser = LeccionAdminSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        leccion = ser.save(modulo=modulo)
        return Response(
            LeccionAdminSerializer(leccion).data, status=status.HTTP_201_CREATED
        )


class LeccionViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Edición, borrado y gestión de PDF/materiales de una lección."""

    serializer_class = LeccionAdminSerializer
    permission_classes = [PuedeUsarCursos]

    def get_queryset(self):
        """Omite binarios en operaciones de metadatos."""
        materiales = MaterialLeccion.objects.sin_contenido().order_by("orden", "id")
        return (
            Leccion.objects.sin_pdf()
            .select_related("modulo", "modulo__curso")
            .prefetch_related(Prefetch("materiales", queryset=materiales))
        )

    def perform_update(self, serializer):
        """Valida permiso por curso antes de actualizar."""
        if not puede_editar_curso(self.request.user, serializer.instance.modulo.curso):
            raise PermissionDenied("No puedes editar esta lección.")
        serializer.save()

    def perform_destroy(self, instance):
        """Valida permiso por curso antes de borrar."""
        if not puede_editar_curso(self.request.user, instance.modulo.curso):
            raise PermissionDenied("No puedes eliminar esta lección.")
        instance.delete()

    @action(
        detail=True,
        methods=["get", "post", "delete"],
        url_path="pdf",
        parser_classes=[MultiPartParser, ObjetoJSONParser],
    )
    def pdf(self, request, pk=None):
        """Descarga, visualiza (``?ver=1``), sube o elimina el PDF legacy."""
        leccion = get_object_or_404(
            Leccion.objects.select_related("modulo", "modulo__curso"), pk=pk
        )
        if request.method == "GET":
            if not leccion.archivo_pdf:
                raise NotFound("Esta lección no tiene PDF adjunto.")
            return _respuesta_pdf(
                bytes(leccion.archivo_pdf),
                leccion.archivo_nombre or "leccion.pdf",
                inline=(request.query_params.get("ver") == "1"),
            )
        if not puede_editar_curso(request.user, leccion.modulo.curso):
            raise PermissionDenied("No puedes editar esta lección.")
        if request.method == "DELETE":
            leccion.archivo_pdf = None
            leccion.archivo_nombre = ""
            leccion.save(update_fields=["archivo_pdf", "archivo_nombre"])
            return Response(status=status.HTTP_204_NO_CONTENT)
        datos, nombre = services.validar_pdf_subido(request.FILES.get("archivo"))
        leccion.archivo_pdf = datos
        leccion.archivo_nombre = nombre
        leccion.save(update_fields=["archivo_pdf", "archivo_nombre"])
        return Response(LeccionAdminSerializer(leccion).data)

    @action(
        detail=True,
        methods=["post"],
        url_path="materiales",
        parser_classes=[MultiPartParser],
    )
    def materiales(self, request, pk=None):
        """Sube un nuevo material de apoyo (PDF, imagen, Office, ZIP, texto)."""
        leccion = get_object_or_404(
            Leccion.objects.sin_pdf().select_related("modulo", "modulo__curso"), pk=pk
        )
        if not puede_editar_curso(request.user, leccion.modulo.curso):
            raise PermissionDenied("No puedes editar esta lección.")
        cantidad = leccion.materiales.count()
        if cantidad >= MAX_MATERIALES_POR_LECCION:
            raise ValidationError(
                {
                    "archivo": (
                        f"Máximo {MAX_MATERIALES_POR_LECCION} archivos por lección."
                    )
                }
            )
        info = services.validar_material_subido(request.FILES.get("archivo"))
        titulo = str(request.data.get("titulo", "")).strip()[:180]
        if not titulo:
            titulo = info["nombre_archivo"].rsplit(".", 1)[0].replace("_", " ")[:180]
        orden_raw = str(request.data.get("orden", "")).strip()
        orden = int(orden_raw) if orden_raw.isdigit() else cantidad + 1
        mat = MaterialLeccion.objects.create(
            leccion=leccion,
            titulo=titulo,
            orden=max(1, orden),
            **info,
        )
        return Response(
            MaterialLeccionSerializer(mat).data, status=status.HTTP_201_CREATED
        )


class MaterialLeccionViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Descarga, edición de título/orden y borrado de un material de lección."""

    serializer_class = MaterialLeccionSerializer
    permission_classes = [PuedeUsarCursos]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        """Incluye jerarquía de curso para comprobar permisos."""
        return MaterialLeccion.objects.select_related(
            "leccion", "leccion__modulo", "leccion__modulo__curso"
        )

    def retrieve(self, request, *args, **kwargs):
        """Entrega el archivo (inline solo para PDF/imagen con ``?ver=1``)."""
        mat = self.get_object()
        return _respuesta_material(mat, inline=(request.query_params.get("ver") == "1"))

    def perform_update(self, serializer):
        """Valida permiso por curso antes de renombrar o reordenar."""
        curso = serializer.instance.leccion.modulo.curso
        if not puede_editar_curso(self.request.user, curso):
            raise PermissionDenied("No puedes editar este material.")
        serializer.save()

    def perform_destroy(self, instance):
        """Valida permiso por curso antes de borrar."""
        if not puede_editar_curso(self.request.user, instance.leccion.modulo.curso):
            raise PermissionDenied("No puedes eliminar este material.")
        instance.delete()


class EvaluacionViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Edición, borrado y alta de preguntas en una evaluación."""

    serializer_class = EvaluacionAdminSerializer
    permission_classes = [PuedeUsarCursos]
    queryset = Evaluacion.objects.select_related("curso").prefetch_related("preguntas")

    def perform_update(self, serializer):
        """Valida permiso por curso antes de editar."""
        if not puede_editar_curso(self.request.user, serializer.instance.curso):
            raise PermissionDenied("No puedes editar esta evaluación.")
        serializer.save()

    def perform_destroy(self, instance):
        """Valida permiso por curso antes de eliminar."""
        if not puede_editar_curso(self.request.user, instance.curso):
            raise PermissionDenied("No puedes eliminar esta evaluación.")
        instance.delete()

    @action(detail=True, methods=["post"], url_path="preguntas")
    def preguntas(self, request, pk=None):
        """Agrega una pregunta de opción múltiple."""
        evaluacion = self.get_object()
        if not puede_editar_curso(request.user, evaluacion.curso):
            raise PermissionDenied("No puedes editar esta evaluación.")
        ser = PreguntaAdminSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        pregunta = ser.save(evaluacion=evaluacion)
        return Response(
            PreguntaAdminSerializer(pregunta).data, status=status.HTTP_201_CREATED
        )


class PreguntaViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Edición y borrado de preguntas."""

    serializer_class = PreguntaAdminSerializer
    permission_classes = [PuedeUsarCursos]
    queryset = Pregunta.objects.select_related("evaluacion", "evaluacion__curso")

    def perform_update(self, serializer):
        """Valida permiso por curso antes de editar."""
        if not puede_editar_curso(
            self.request.user, serializer.instance.evaluacion.curso
        ):
            raise PermissionDenied("No puedes editar esta pregunta.")
        serializer.save()

    def perform_destroy(self, instance):
        """Valida permiso por curso antes de eliminar."""
        if not puede_editar_curso(self.request.user, instance.evaluacion.curso):
            raise PermissionDenied("No puedes eliminar esta pregunta.")
        instance.delete()


class AvisoCursoViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Edición y borrado de avisos internos del curso."""

    serializer_class = AvisoCursoSerializer
    permission_classes = [PuedeUsarCursos]
    queryset = AvisoCurso.objects.select_related("curso", "creado_por")

    def perform_update(self, serializer):
        """Solo administrador, ``maneja_cursos`` o instructor del curso."""
        if not puede_editar_curso(self.request.user, serializer.instance.curso):
            raise PermissionDenied("No puedes editar este aviso.")
        serializer.save()

    def perform_destroy(self, instance):
        """Solo administrador, ``maneja_cursos`` o instructor del curso."""
        if not puede_editar_curso(self.request.user, instance.curso):
            raise PermissionDenied("No puedes eliminar este aviso.")
        instance.delete()


class MensajeCursoViewSet(
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Moderación y borrado de mensajes del foro por personal autorizado."""

    serializer_class = MensajeCursoSerializer
    permission_classes = [PuedeUsarCursos]
    queryset = MensajeCurso.objects.select_related("curso")

    def perform_destroy(self, instance):
        """Solo administrador, ``maneja_cursos`` o instructor del curso."""
        if not puede_editar_curso(self.request.user, instance.curso):
            raise PermissionDenied("No puedes eliminar este mensaje.")
        instance.delete()


class SesionCursoViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Edición, borrado y pase de lista de sesiones programadas."""

    serializer_class = SesionCursoSerializer
    permission_classes = [PuedeUsarCursos]
    queryset = SesionCurso.objects.select_related("curso").prefetch_related(
        "asistencias"
    )

    def perform_update(self, serializer):
        """Solo administrador, ``maneja_cursos`` o instructor del curso."""
        if not puede_editar_curso(self.request.user, serializer.instance.curso):
            raise PermissionDenied("No puedes editar esta sesión.")
        serializer.save()

    def perform_destroy(self, instance):
        """Elimina la sesión y recalcula asistencia del curso."""
        if not puede_editar_curso(self.request.user, instance.curso):
            raise PermissionDenied("No puedes eliminar esta sesión.")
        curso = instance.curso
        instance.delete()
        services.recalcular_asistencia_curso(
            curso, usuario=self.request.user, base_url=_base_url(self.request)
        )

    @action(detail=True, methods=["get", "post"], url_path="lista")
    def lista(self, request, pk=None):
        """Consulta participantes activos o guarda pase de lista sin paginar a 25."""
        sesion = self.get_object()
        if request.method == "GET":
            presentes_ids = set(
                AsistenciaSesion.objects.filter(
                    sesion=sesion, presente=True
                ).values_list("inscripcion_id", flat=True)
            )
            inscripciones = (
                InscripcionCurso.objects.filter(
                    curso=sesion.curso,
                    estado__in=(
                        InscripcionCurso.EstadoInscripcion.ACTIVA,
                        InscripcionCurso.EstadoInscripcion.COMPLETADA,
                    ),
                )
                .select_related("alumno", "cuenta_externa")
                .order_by("id")
            )
            return Response(
                {
                    "sesion": sesion.id,
                    "participantes": [
                        {
                            "id": ins.id,
                            "folio": ins.folio,
                            "participante_nombre": ins.participante_nombre,
                            "asistencia_pct": ins.asistencia_pct,
                            "presente": ins.id in presentes_ids,
                        }
                        for ins in inscripciones
                    ],
                }
            )
        if not puede_editar_curso(request.user, sesion.curso):
            raise PermissionDenied("No puedes pasar lista en este curso.")
        ser = PasarListaSesionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        resumen = services.registrar_asistencia_sesion(
            sesion,
            presentes_ids=ser.validated_data["presentes"],
            usuario=request.user,
            base_url=_base_url(request),
        )
        return Response(resumen)


def _filtrar_inscripciones(qs, params):
    """Filtros compartidos entre el listado de inscripciones y la descarga Excel."""
    curso = params.get("curso", "").strip()
    estado = params.get("estado", "").strip()
    tipo = params.get("tipo", "").strip()
    con_entrega = params.get("entrega", "").strip()
    q = params.get("q", "").strip()
    if curso.isdigit():
        qs = qs.filter(curso_id=int(curso))
    if estado:
        qs = qs.filter(estado=estado)
    if tipo == "alumno":
        qs = qs.filter(alumno__isnull=False)
    elif tipo == "externo":
        qs = qs.filter(cuenta_externa__isnull=False)
    if con_entrega == "por_revisar":
        qs = qs.filter(entrega__estado=EntregaCurso.EstadoEntrega.ENVIADA)
    elif con_entrega == "con_entrega":
        qs = qs.filter(entrega__isnull=False)
    if q:
        limpio = normalizar_codigo(q)
        filtro = (
            busca_nombre("alumno__nombre", q)
            | busca_nombre("cuenta_externa__nombre", q)
            | busca_nombre("curso__titulo", q)
            | Q(alumno__matricula__icontains=q)
            | Q(codigo__icontains=limpio if limpio else q)
        )
        qs = qs.filter(filtro)
    return qs


class InscripcionCursoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Gestión de inscritos, asistencias, entregas, constancias y Excel."""

    serializer_class = InscripcionAdminSerializer

    def get_permissions(self):
        """Consulta y revisión de sus cursos con ``usa_cursos``; resto global."""
        if self.action in (
            "list",
            "retrieve",
            "excel",
            "constancia_pdf",
            "entrega_pdf",
            "asistencia",
            "revisar_entrega",
            "completar",
        ):
            return [PuedeUsarCursos()]
        return [PuedeManejarCursos()]

    def get_queryset(self):
        """Permite filtrar por curso, estado, origen y búsqueda libre."""
        return _filtrar_inscripciones(_qs_inscripciones(), self.request.query_params)

    def list(self, request, *args, **kwargs):
        """Sincroniza pagos pendientes de la página antes de responder."""
        qs = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(qs)
        items = list(page if page is not None else qs)
        for ins in items:
            services.sincronizar_pago(ins)
        ser = self.get_serializer(items, many=True)
        if page is not None:
            return self.get_paginated_response(ser.data)
        return Response(ser.data)

    def create(self, request):
        """Inscribe manualmente a un alumno por matrícula."""
        if not (request.user.is_staff or permisos_de(request.user).maneja_cursos):
            raise PermissionDenied("No tienes permiso para inscribir alumnos.")
        ser = InscribirCursoAdminSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        alumno = get_object_or_404(
            Alumno, matricula=ser.validated_data["matricula"].strip()
        )
        ins = services.inscribir(
            curso=ser.validated_data["curso"],
            alumno=alumno,
            usuario=request.user,
            permitir_no_publicado=True,
        )
        return Response(
            InscripcionAdminSerializer(ins, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="inscribir-masivo")
    def inscribir_masivo(self, request):
        """Inscribe en lote a múltiples alumnos por lista de matrículas."""
        ser = InscribirMasivoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        matriculas = re.split(r"[\s,;]+", ser.validated_data["matriculas"])
        resumen = services.inscribir_masivo(
            curso=ser.validated_data["curso"],
            matriculas=matriculas,
            usuario=request.user,
        )
        return Response(resumen)

    @action(detail=False, methods=["post"], url_path="liberar-vencidas")
    def liberar_vencidas(self, request):
        """Libera todas las inscripciones con ficha vencida y sin aviso."""
        curso_id = request.data.get("curso")
        curso = (
            get_object_or_404(Curso, pk=int(curso_id))
            if str(curso_id or "").isdigit()
            else None
        )
        liberadas = services.liberar_vencidas(curso=curso)
        return Response({"liberadas": liberadas})

    @action(detail=True, methods=["post"], url_path="codigo-externo")
    def codigo_externo(self, request, pk=None):
        """Genera un código de 8 dígitos vigente 24 h para un externo."""
        ins = self.get_object()
        if ins.cuenta_externa_id is None:
            raise ValidationError(
                "Esta inscripción pertenece a un alumno; su acceso se gestiona en "
                "Solicitudes."
            )
        codigo, vence = acceso.generar_codigo_recuperacion(
            ins.cuenta_externa, vigencia=acceso.VIGENCIA_VENTANILLA
        )
        return Response(
            {
                "codigo": codigo,
                "correo": ins.cuenta_externa.correo,
                "vence": vence,
            }
        )

    @action(detail=True, methods=["post"], url_path="asistencia")
    def asistencia(self, request, pk=None):
        """Actualiza asistencia % y evalúa si completa el curso."""
        ins = self.get_object()
        if not puede_editar_curso(request.user, ins.curso):
            raise PermissionDenied("No puedes registrar asistencia en este curso.")
        ser = AsistenciaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ins.asistencia_pct = ser.validated_data["asistencia_pct"]
        ins.save(update_fields=["asistencia_pct"])
        ins, _ = services.evaluar_cierre(
            ins, usuario_emisor=request.user, base_url=_base_url(request)
        )
        return Response(
            InscripcionAdminSerializer(ins, context={"request": request}).data
        )

    @action(detail=True, methods=["post"], url_path="revisar-entrega")
    def revisar_entrega(self, request, pk=None):
        """Aprueba o devuelve con observaciones la entrega de proyecto."""
        ins = self.get_object()
        if not puede_editar_curso(request.user, ins.curso):
            raise PermissionDenied("No puedes revisar entregas de este curso.")
        entrega = EntregaCurso.objects.filter(inscripcion=ins).first()
        if entrega is None:
            raise NotFound("Esta inscripción no tiene entrega de proyecto.")
        ser = RevisarEntregaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        _, ins = services.revisar_entrega(
            entrega,
            estado=ser.validated_data["estado"],
            retroalimentacion=ser.validated_data.get("retroalimentacion", ""),
            usuario=request.user,
            base_url=_base_url(request),
        )
        return Response(
            InscripcionAdminSerializer(ins, context={"request": request}).data
        )

    @action(detail=True, methods=["get"], url_path="entrega-pdf")
    def entrega_pdf(self, request, pk=None):
        """Descarga el PDF de la entrega de proyecto."""
        ins = self.get_object()
        entrega = EntregaCurso.objects.filter(inscripcion=ins).first()
        if entrega is None or not entrega.archivo_pdf:
            raise NotFound("No hay PDF adjunto en esta entrega.")
        return _respuesta_pdf(
            bytes(entrega.archivo_pdf), entrega.archivo_nombre or "entrega.pdf"
        )

    @action(detail=True, methods=["post"], url_path="completar")
    def completar(self, request, pk=None):
        """Concluye manualmente una inscripción con pago cubierto."""
        ins = self.get_object()
        if not puede_editar_curso(request.user, ins.curso):
            raise PermissionDenied("No puedes concluir inscripciones de este curso.")
        ins, _ = services.evaluar_cierre(
            ins,
            usuario_emisor=request.user,
            base_url=_base_url(request),
            forzar=True,
        )
        return Response(
            InscripcionAdminSerializer(ins, context={"request": request}).data
        )

    @action(detail=True, methods=["post"], url_path="emitir-badge")
    def emitir_badge(self, request, pk=None):
        """Emite manualmente la insignia Open Badges 3.0 vinculada al curso."""
        ins = self.get_object()
        cred = services.emitir_badge_inscripcion(
            ins, usuario_emisor=request.user, base_url=_base_url(request)
        )
        if cred is None:
            raise ValidationError(
                "Verifica que el curso tenga una insignia activa y que Badges esté "
                "encendido."
            )
        return Response(
            InscripcionAdminSerializer(ins, context={"request": request}).data
        )

    @action(detail=True, methods=["post"], url_path="cancelar")
    def cancelar(self, request, pk=None):
        """Cancela una inscripción conservando historial."""
        ins = self.get_object()
        motivo = str(request.data.get("motivo", "")).strip()
        ins = services.cancelar_inscripcion(ins, motivo)
        return Response(
            InscripcionAdminSerializer(ins, context={"request": request}).data
        )


class InscripcionConstanciaPdfView(APIView):
    """Descarga administrativa de constancia PDF de una inscripción completada."""

    permission_classes = [PuedeUsarCursos]

    def get(self, request, pk: int):
        """Genera el PDF membretado con QR."""
        ins = get_object_or_404(_qs_inscripciones(), pk=pk)
        if ins.estado != InscripcionCurso.EstadoInscripcion.COMPLETADA:
            raise ValidationError(
                "La constancia solo está disponible cuando el curso está completado."
            )
        url = f"{_base_url(request)}/constancia-curso/{ins.codigo}"
        datos = constancia_curso_pdf(ins, url)
        return _respuesta_pdf(datos, f"{ins.folio}.pdf")


class InscripcionExcelView(APIView):
    """Descarga en Excel de las inscripciones filtradas."""

    permission_classes = [PuedeUsarCursos]

    def get(self, request):
        """Exporta el listado filtrado a ``.xlsx``."""
        qs = _filtrar_inscripciones(_qs_inscripciones(), request.query_params)
        return exportar_inscripciones_excel(qs)


# --- Público ----------------------------------------------------------------
class CatalogoPublicoView(APIView):
    """Catálogo público de cursos publicados (emite cookie CSRF)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Lista únicamente cursos activos y publicados."""
        _exigir_cursos_encendido()
        get_token(request)
        lecciones = Leccion.objects.sin_pdf().order_by("orden", "id")
        modulos = ModuloCurso.objects.prefetch_related(
            Prefetch("lecciones", queryset=lecciones)
        ).order_by("orden", "id")
        qs = (
            Curso.objects.filter(activo=True, publicado=True)
            .select_related("concepto", "concepto_externo", "insignia")
            .prefetch_related(Prefetch("modulos", queryset=modulos))
            .order_by("-creado", "titulo")
        )
        tipo = request.query_params.get("tipo", "").strip()
        modalidad = request.query_params.get("modalidad", "").strip()
        q = request.query_params.get("q", "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        if modalidad:
            qs = qs.filter(modalidad=modalidad)
        if q:
            qs = qs.filter(
                busca_nombre("titulo", q)
                | busca_nombre("descripcion", q)
                | busca_nombre("instructor_nombre", q)
            )
        return Response(CursoPublicoSerializer(qs, many=True).data)


class CursoPublicoDetalleView(APIView):
    """Ficha pública detallada de un curso publicado."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, clave: str):
        """Devuelve la información pública y el temario sin contenido privado."""
        _exigir_cursos_encendido()
        get_token(request)
        lecciones = Leccion.objects.sin_pdf().order_by("orden", "id")
        modulos = ModuloCurso.objects.prefetch_related(
            Prefetch("lecciones", queryset=lecciones)
        ).order_by("orden", "id")
        curso = get_object_or_404(
            Curso.objects.filter(activo=True, publicado=True)
            .select_related("concepto", "concepto_externo", "insignia")
            .prefetch_related(Prefetch("modulos", queryset=modulos)),
            clave=clave,
        )
        return Response(CursoPublicoSerializer(curso).data)


class RegistroExternoView(APIView):
    """Registro público para participantes externos."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "cursos_registro"

    def post(self, request):
        """Crea la cuenta externa e inicia su sesión del aula."""
        _exigir_cursos_encendido()
        ser = RegistroExternoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cuenta = acceso.registrar_externo(
            nombre=ser.validated_data["nombre"],
            correo=ser.validated_data["correo"],
            telefono=ser.validated_data.get("telefono", ""),
            contrasena=ser.validated_data["contrasena"],
        )
        acceso.iniciar_sesion_externa(request, cuenta)
        get_token(request)
        return Response(
            {
                "tipo": "externo",
                "nombre": cuenta.nombre,
                "correo": cuenta.correo,
            },
            status=status.HTTP_201_CREATED,
        )


class EntrarExternoView(APIView):
    """Inicio de sesión para cuentas externas."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "cursos_entrar"

    def post(self, request):
        """Autentica correo y contraseña de una cuenta externa."""
        _exigir_cursos_encendido()
        ser = EntrarExternoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cuenta = acceso.autenticar_externo(
            ser.validated_data["correo"], ser.validated_data["contrasena"]
        )
        if cuenta is None:
            return Response(
                {"detail": "Correo o contraseña incorrectos."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        acceso.iniciar_sesion_externa(request, cuenta)
        get_token(request)
        return Response(
            {
                "tipo": "externo",
                "nombre": cuenta.nombre,
                "correo": cuenta.correo,
            }
        )


class RecuperarCodigoExternoView(APIView):
    """Envía un código temporal de 8 dígitos al correo si existe la cuenta."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "cursos_recuperar"

    def post(self, request):
        """Respuesta neutra para no revelar si un correo está registrado."""
        _exigir_cursos_encendido()
        ser = RecuperarCodigoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        acceso.mandar_codigo_recuperacion(ser.validated_data["correo"])
        return Response(
            {
                "ok": True,
                "correo_activo": settings.CORREO_ACTIVO,
                "mensaje": (
                    "Si el correo está registrado y el envío está activo, "
                    "recibirás un código de 8 dígitos."
                    if settings.CORREO_ACTIVO
                    else "El correo automático no está activo; solicita tu código "
                    "de 8 dígitos en la coordinación."
                ),
            }
        )


class RestablecerExternoView(APIView):
    """Restablece la contraseña externa con código temporal e inicia sesión."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "cursos_entrar"

    def post(self, request):
        """Verifica código, actualiza contraseña, rota sello e inicia sesión."""
        _exigir_cursos_encendido()
        ser = RestablecerContrasenaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cuenta = acceso.restablecer_contrasena_externa(
            correo=ser.validated_data["correo"],
            codigo=ser.validated_data["codigo"],
            nueva_contrasena=ser.validated_data["contrasena"],
        )
        acceso.iniciar_sesion_externa(request, cuenta)
        get_token(request)
        return Response(
            {
                "tipo": "externo",
                "nombre": cuenta.nombre,
                "correo": cuenta.correo,
            }
        )


class VerificarConstanciaPublicaView(APIView):
    """Verificación pública por código QR (sigue viva aunque se apague el módulo)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, codigo: str):
        """Comprueba la autenticidad de una constancia de curso."""
        limpio = normalizar_codigo(codigo)
        if not limpio:
            return Response(
                {"valida": False, "motivo": "Código no válido."},
                status=status.HTTP_404_NOT_FOUND,
            )
        ins = (
            InscripcionCurso.objects.select_related(
                "curso", "alumno", "cuenta_externa", "credencial_badge"
            )
            .filter(codigo=limpio)
            .first()
        )
        if ins is None or ins.estado != InscripcionCurso.EstadoInscripcion.COMPLETADA:
            return Response(
                {
                    "valida": False,
                    "motivo": (
                        "No se encontró una constancia completada con ese código."
                    ),
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "valida": True,
                "folio": ins.folio,
                "codigo_formateado": ins.codigo_formateado,
                "participante": ins.participante_nombre,
                "curso_titulo": ins.curso.titulo,
                "curso_tipo": ins.curso.get_tipo_display(),
                "modalidad": ins.curso.get_modalidad_display(),
                "duracion_horas": ins.curso.duracion_horas,
                "instructor_nombre": ins.curso.instructor_nombre,
                "completada_en": ins.completada_en,
                "calificacion_final": (
                    float(ins.calificacion_final)
                    if ins.calificacion_final is not None
                    else None
                ),
                "badge_codigo": (
                    ins.credencial_badge.codigo if ins.credencial_badge_id else None
                ),
            }
        )


# --- Aula LMS (alumnos y externos) ------------------------------------------
class _AulaBaseView(APIView):
    authentication_classes = [acceso.SesionDeEstudianteCurso]
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        """Cierra el aula cuando el módulo está apagado."""
        _exigir_cursos_encendido()
        super().initial(request, *args, **kwargs)

    def _inscripcion_de(self, request, **filtros) -> InscripcionCurso:
        alumno, externa = acceso.participante_de(request.user)
        qs = _qs_inscripciones()
        if alumno is not None:
            qs = qs.filter(alumno=alumno)
        else:
            qs = qs.filter(cuenta_externa=externa)
        return get_object_or_404(qs, **filtros)


class AulaYoView(_AulaBaseView):
    """Perfil del participante y listado de sus cursos inscritos."""

    def get(self, request):
        """Devuelve identidad actual (alumno o externo) y sus inscripciones."""
        get_token(request)
        alumno, externa = acceso.participante_de(request.user)
        if alumno is not None:
            perfil = {
                "tipo": "alumno",
                "nombre": alumno.nombre,
                "correo": alumno.correo,
                "matricula": alumno.matricula,
            }
            qs = _qs_inscripciones().filter(alumno=alumno)
        else:
            perfil = {
                "tipo": "externo",
                "nombre": externa.nombre,
                "correo": externa.correo,
                "matricula": "",
            }
            qs = _qs_inscripciones().filter(cuenta_externa=externa)

        items = []
        for ins in qs.exclude(estado=InscripcionCurso.EstadoInscripcion.CANCELADA):
            services.sincronizar_pago(ins)
            prog = services.calcular_progreso(ins)
            items.append(
                {
                    "id": ins.id,
                    "folio": ins.folio,
                    "curso_clave": ins.curso.clave,
                    "curso_titulo": ins.curso.titulo,
                    "curso_tipo": ins.curso.get_tipo_display(),
                    "modalidad": ins.curso.get_modalidad_display(),
                    "estado": ins.estado,
                    "pago_cubierto": ins.pago_cubierto,
                    "ficha_referencia": ins.ficha.referencia if ins.ficha_id else None,
                    "ficha_codigo": ins.ficha.codigo if ins.ficha_id else None,
                    "ficha_vencida": ins.ficha_vencida,
                    "ficha_vence": ins.ficha.vence if ins.ficha_id else None,
                    "porcentaje": prog["porcentaje_lecciones"],
                    "codigo_constancia": (
                        ins.codigo
                        if ins.estado == InscripcionCurso.EstadoInscripcion.COMPLETADA
                        else None
                    ),
                    "badge_codigo": (
                        ins.credencial_badge.codigo if ins.credencial_badge_id else None
                    ),
                }
            )
        return Response({"perfil": perfil, "inscripciones": items})


class AulaSalirView(_AulaBaseView):
    """Cierra la sesión del aula."""

    def post(self, request):
        """Elimina la sesión actual."""
        acceso.cerrar_sesion_aula(request)
        return Response({"ok": True})


class AulaCambiarContrasenaView(_AulaBaseView):
    """Permite a un participante externo autenticado cambiar su contraseña."""

    def post(self, request):
        """Valida contraseña actual, cambia a la nueva y rota ``sello``."""
        _, externa = acceso.participante_de(request.user)
        if externa is None:
            raise ValidationError(
                "Los alumnos cambian su contraseña desde el portal /alumnos."
            )
        ser = CambiarContrasenaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        acceso.cambiar_contrasena_externa(
            externa,
            actual=ser.validated_data["contrasena_actual"],
            nueva=ser.validated_data["contrasena_nueva"],
            request=request,
        )
        return Response({"ok": True})


class AulaRegenerarFichaView(_AulaBaseView):
    """Genera una nueva ficha en Pagos cuando la anterior venció sin aviso."""

    def post(self, request, pk: int):
        """Reemplaza la ficha vencida del participante autenticado."""
        ins = self._inscripcion_de(request, pk=pk)
        ins = services.regenerar_ficha(ins)
        return Response(
            {
                "id": ins.id,
                "folio": ins.folio,
                "estado": ins.estado,
                "pago_cubierto": ins.pago_cubierto,
                "ficha_referencia": ins.ficha.referencia if ins.ficha_id else None,
                "ficha_codigo": ins.ficha.codigo if ins.ficha_id else None,
                "ficha_monto": f"{ins.ficha.monto:.2f}" if ins.ficha_id else None,
                "ficha_vencida": ins.ficha_vencida,
                "ficha_vence": ins.ficha.vence if ins.ficha_id else None,
            }
        )


class AulaInscribirseView(_AulaBaseView):
    """Inscribe al participante autenticado en un curso publicado."""

    def post(self, request):
        """Valida cupo y genera ficha en Pagos si el curso tiene costo."""
        ser = InscribirCursoAulaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        curso = get_object_or_404(
            Curso, clave=ser.validated_data["curso_clave"], activo=True, publicado=True
        )
        alumno, externa = acceso.participante_de(request.user)
        ins = services.inscribir(
            curso=curso, alumno=alumno, cuenta_externa=externa, usuario=None
        )
        return Response(
            {
                "id": ins.id,
                "folio": ins.folio,
                "curso_clave": curso.clave,
                "estado": ins.estado,
                "pago_cubierto": ins.pago_cubierto,
                "ficha_referencia": ins.ficha.referencia if ins.ficha_id else None,
                "ficha_codigo": ins.ficha.codigo if ins.ficha_id else None,
                "ficha_monto": f"{ins.ficha.monto:.2f}" if ins.ficha_id else None,
                "ficha_vencida": ins.ficha_vencida,
                "ficha_vence": ins.ficha.vence if ins.ficha_id else None,
            },
            status=status.HTTP_201_CREATED,
        )


class AulaCursoDetalleView(_AulaBaseView):
    """Contenido completo del aula LMS para un participante inscrito."""

    def get(self, request, clave: str):
        """Desbloquea módulos, lecciones, exámenes y entregas si el pago está listo."""
        ins = self._inscripcion_de(request, curso__clave=clave)
        if ins.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
            raise NotFound("Tu inscripción en este curso está cancelada.")
        services.sincronizar_pago(ins)
        curso = ins.curso
        progreso = services.calcular_progreso(ins)

        respuesta = {
            "inscripcion": {
                "id": ins.id,
                "folio": ins.folio,
                "estado": ins.estado,
                "pago_cubierto": ins.pago_cubierto,
                "ficha_referencia": ins.ficha.referencia if ins.ficha_id else None,
                "ficha_codigo": ins.ficha.codigo if ins.ficha_id else None,
                "ficha_monto": f"{ins.ficha.monto:.2f}" if ins.ficha_id else None,
                "ficha_vencida": ins.ficha_vencida,
                "ficha_vence": ins.ficha.vence if ins.ficha_id else None,
                "asistencia_pct": ins.asistencia_pct,
                "calificacion_final": (
                    float(ins.calificacion_final)
                    if ins.calificacion_final is not None
                    else None
                ),
                "codigo_constancia": (
                    ins.codigo
                    if ins.estado == InscripcionCurso.EstadoInscripcion.COMPLETADA
                    else None
                ),
                "badge_codigo": (
                    ins.credencial_badge.codigo if ins.credencial_badge_id else None
                ),
                "completada_en": ins.completada_en,
            },
            "curso": {
                "id": curso.id,
                "clave": curso.clave,
                "titulo": curso.titulo,
                "tipo_texto": curso.get_tipo_display(),
                "modalidad_texto": curso.get_modalidad_display(),
                "descripcion": curso.descripcion,
                "objetivos": curso.objetivos,
                "instructor_nombre": curso.instructor_nombre,
                "duracion_horas": curso.duracion_horas,
                "requiere_proyecto": curso.requiere_proyecto,
                "instrucciones_proyecto": curso.instrucciones_proyecto,
                "requiere_asistencia": curso.requiere_asistencia,
                "asistencia_minima_pct": curso.asistencia_minima_pct,
                "insignia_nombre": curso.insignia.nombre if curso.insignia_id else "",
            },
            "progreso": progreso,
            "modulos": [],
            "evaluaciones": [],
            "avisos": [],
            "mensajes": [],
            "sesiones": [],
            "entrega": None,
        }

        if not ins.pago_cubierto:
            return Response(respuesta)

        hechas = set(progreso["lecciones_completadas_ids"])
        materiales_qs = MaterialLeccion.objects.sin_contenido().order_by("orden", "id")
        lecciones_qs = (
            Leccion.objects.sin_pdf()
            .prefetch_related(Prefetch("materiales", queryset=materiales_qs))
            .order_by("orden", "id")
        )
        modulos = (
            ModuloCurso.objects.filter(curso=curso)
            .prefetch_related(Prefetch("lecciones", queryset=lecciones_qs))
            .order_by("orden", "id")
        )
        respuesta["modulos"] = [
            {
                "id": m.id,
                "titulo": m.titulo,
                "descripcion": m.descripcion,
                "orden": m.orden,
                "lecciones": [
                    {
                        "id": lec.id,
                        "titulo": lec.titulo,
                        "contenido": lec.contenido,
                        "video_url": lec.video_url,
                        "enlace_url": lec.enlace_url,
                        "con_pdf": lec.con_pdf,
                        "archivo_nombre": lec.archivo_nombre,
                        "materiales": MaterialLeccionSerializer(
                            lec.materiales.all(), many=True
                        ).data,
                        "duracion_min": lec.duracion_min,
                        "obligatoria": lec.obligatoria,
                        "completada": lec.id in hechas,
                    }
                    for lec in m.lecciones.all()
                ],
            }
            for m in modulos
        ]

        evaluaciones = (
            Evaluacion.objects.filter(curso=curso, activa=True)
            .prefetch_related("preguntas")
            .order_by("orden", "id")
        )
        eval_items = []
        for ev in evaluaciones:
            intentos = list(
                IntentoEvaluacion.objects.filter(
                    inscripcion=ins, evaluacion=ev
                ).order_by("-enviado_en", "-id")
            )
            mejor = max((float(i.calificacion) for i in intentos), default=None)
            aprobada = any(i.aprobado for i in intentos)
            restantes = max(0, ev.intentos_maximos - len(intentos))
            revelar = aprobada or restantes == 0
            ultimo_detalle = (
                services.detalle_ultimo_intento(
                    ev, intentos[0], revelar_explicacion=revelar
                )
                if intentos
                else []
            )
            eval_items.append(
                {
                    "id": ev.id,
                    "modulo": ev.modulo_id,
                    "titulo": ev.titulo,
                    "instrucciones": ev.instrucciones,
                    "calificacion_minima": ev.calificacion_minima,
                    "intentos_maximos": ev.intentos_maximos,
                    "intentos_usados": len(intentos),
                    "intentos_restantes": restantes,
                    "mejor_calificacion": mejor,
                    "aprobada": aprobada,
                    "intentos": [
                        {
                            "id": i.id,
                            "aciertos": i.aciertos,
                            "total": i.total,
                            "calificacion": float(i.calificacion),
                            "aprobado": i.aprobado,
                            "enviado_en": i.enviado_en,
                        }
                        for i in intentos
                    ],
                    "ultimo_detalle": ultimo_detalle,
                    "preguntas": PreguntaAlumnoSerializer(
                        ev.preguntas.all(), many=True
                    ).data,
                }
            )
        respuesta["evaluaciones"] = eval_items

        avisos = AvisoCurso.objects.filter(curso=curso).select_related("creado_por")[
            :20
        ]
        respuesta["avisos"] = AvisoCursoSerializer(avisos, many=True).data

        alumno, externa = acceso.participante_de(request.user)
        mensajes = MensajeCurso.objects.filter(curso=curso).select_related(
            "leccion", "autor_usuario", "autor_alumno", "autor_externo"
        )[:100]
        respuesta["mensajes"] = MensajeCursoSerializer(
            mensajes,
            many=True,
            context={"alumno": alumno, "externa": externa},
        ).data

        asist_map = {
            a.sesion_id: a.presente
            for a in AsistenciaSesion.objects.filter(inscripcion=ins)
        }
        sesiones = SesionCurso.objects.filter(curso=curso)
        respuesta["sesiones"] = [
            {
                "id": s.id,
                "titulo": s.titulo,
                "fecha": s.fecha,
                "hora_inicio": s.hora_inicio,
                "hora_fin": s.hora_fin,
                "lugar_o_enlace": s.lugar_o_enlace,
                "orden": s.orden,
                "presente": asist_map.get(s.id),
            }
            for s in sesiones
        ]

        entrega = EntregaCurso.objects.sin_pdf().filter(inscripcion=ins).first()
        if entrega is not None:
            respuesta["entrega"] = EntregaAdminSerializer(entrega).data

        return Response(respuesta)


class AulaLeccionPdfView(_AulaBaseView):
    """Descarga o vista en línea (``?ver=1``) del PDF legacy de una lección."""

    def get(self, request, pk: int):
        """Comprueba inscripción y pago antes de entregar el PDF."""
        leccion = get_object_or_404(
            Leccion.objects.select_related("modulo", "modulo__curso"), pk=pk
        )
        ins = self._inscripcion_de(request, curso=leccion.modulo.curso)
        if ins.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
            raise NotFound("Tu inscripción en este curso está cancelada.")
        services.sincronizar_pago(ins)
        if not ins.pago_cubierto:
            raise PermissionDenied("Cubre primero el pago del curso.")
        if not leccion.archivo_pdf:
            raise NotFound("Esta lección no tiene archivo PDF.")
        return _respuesta_pdf(
            bytes(leccion.archivo_pdf),
            leccion.archivo_nombre or "leccion.pdf",
            inline=(request.query_params.get("ver") == "1"),
        )


class AulaMaterialLeccionView(_AulaBaseView):
    """Entrega segura de un material adjunto de lección al estudiante inscrito."""

    def get(self, request, pk: int):
        """Comprueba inscripción y pago antes de entregar el archivo."""
        mat = get_object_or_404(
            MaterialLeccion.objects.select_related(
                "leccion", "leccion__modulo", "leccion__modulo__curso"
            ),
            pk=pk,
        )
        ins = self._inscripcion_de(request, curso=mat.leccion.modulo.curso)
        if ins.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
            raise NotFound("Tu inscripción en este curso está cancelada.")
        services.sincronizar_pago(ins)
        if not ins.pago_cubierto:
            raise PermissionDenied("Cubre primero el pago del curso.")
        return _respuesta_material(mat, inline=(request.query_params.get("ver") == "1"))


class AulaCompletarLeccionView(_AulaBaseView):
    """Marca o desmarca una lección como completada."""

    def post(self, request, pk: int):
        """Actualiza avance y evalúa cierre automático del curso."""
        leccion = get_object_or_404(
            Leccion.objects.sin_pdf().select_related("modulo", "modulo__curso"), pk=pk
        )
        ins = self._inscripcion_de(request, curso=leccion.modulo.curso)
        services.sincronizar_pago(ins)
        if not ins.pago_cubierto:
            raise PermissionDenied("Cubre primero el pago del curso.")
        if ins.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
            raise ValidationError("Esta inscripción está cancelada.")
        completada = request.data.get("completada", True)
        if completada:
            AvanceLeccion.objects.get_or_create(inscripcion=ins, leccion=leccion)
        else:
            AvanceLeccion.objects.filter(inscripcion=ins, leccion=leccion).delete()
        ins, progreso = services.evaluar_cierre(ins, base_url=_base_url(request))
        return Response(
            {
                "estado_inscripcion": ins.estado,
                "codigo_constancia": (
                    ins.codigo
                    if ins.estado == InscripcionCurso.EstadoInscripcion.COMPLETADA
                    else None
                ),
                "badge_codigo": (
                    ins.credencial_badge.codigo if ins.credencial_badge_id else None
                ),
                "progreso": progreso,
            }
        )


class AulaIntentarEvaluacionView(_AulaBaseView):
    """Envío de respuestas de un examen para calificación en servidor."""

    def post(self, request, pk: int):
        """Califica y regresa puntaje, estado y detalle de aciertos."""
        evaluacion = get_object_or_404(
            Evaluacion.objects.select_related("curso"), pk=pk, activa=True
        )
        ins = self._inscripcion_de(request, curso=evaluacion.curso)
        ser = IntentarEvaluacionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        resultado = services.calificar_intento(
            ins,
            evaluacion,
            ser.validated_data["respuestas"],
            base_url=_base_url(request),
        )
        return Response(resultado)


class AulaEntregaView(_AulaBaseView):
    """Envío de proyecto final (PDF y/o URL externa)."""

    parser_classes = [MultiPartParser, ObjetoJSONParser]

    def post(self, request, pk: int):
        """Guarda o reemplaza la entrega de proyecto."""
        curso = get_object_or_404(Curso, pk=pk)
        ins = self._inscripcion_de(request, curso=curso)
        archivo_pdf = None
        archivo_nombre = ""
        if "archivo" in request.FILES:
            archivo_pdf, archivo_nombre = services.validar_pdf_subido(
                request.FILES["archivo"]
            )
        entrega = services.guardar_entrega(
            ins,
            url_entrega=str(request.data.get("url_entrega", "")),
            archivo_pdf=archivo_pdf,
            archivo_nombre=archivo_nombre,
            nota=str(request.data.get("nota", "")),
        )
        return Response(EntregaAdminSerializer(entrega).data)


class AulaConstanciaPdfView(_AulaBaseView):
    """Descarga de constancia PDF por parte del propio participante."""

    def get(self, request, pk: int):
        """Solo permite descargar si la inscripción pertenece al participante."""
        ins = self._inscripcion_de(request, pk=pk)
        if ins.estado != InscripcionCurso.EstadoInscripcion.COMPLETADA:
            raise ValidationError(
                "Completa todos los requisitos para descargar tu constancia."
            )
        url = f"{_base_url(request)}/constancia-curso/{ins.codigo}"
        return _respuesta_pdf(constancia_curso_pdf(ins, url), f"{ins.folio}.pdf")


class AulaMensajesCursoView(_AulaBaseView):
    """Publicación de dudas en el foro del curso o en una lección."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "cursos_mensaje"

    def post(self, request, clave: str):
        """Permite preguntar solo a participantes inscritos con pago cubierto."""
        ins = self._inscripcion_de(request, curso__clave=clave)
        if ins.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
            raise NotFound("Tu inscripción en este curso está cancelada.")
        services.sincronizar_pago(ins)
        if not ins.pago_cubierto:
            raise PermissionDenied("Cubre primero el pago del curso.")
        ser = CrearMensajeAulaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        leccion = None
        leccion_id = ser.validated_data.get("leccion")
        if leccion_id is not None:
            leccion = get_object_or_404(
                Leccion.objects.sin_pdf().select_related("modulo"),
                pk=leccion_id,
                modulo__curso=ins.curso,
            )
        alumno, externa = acceso.participante_de(request.user)
        msg = MensajeCurso.objects.create(
            curso=ins.curso,
            leccion=leccion,
            autor_alumno=alumno,
            autor_externo=externa,
            texto=ser.validated_data["texto"],
        )
        return Response(
            MensajeCursoSerializer(
                msg, context={"alumno": alumno, "externa": externa}
            ).data,
            status=status.HTTP_201_CREATED,
        )


class AulaMensajeBorrarView(_AulaBaseView):
    """Permite al participante eliminar únicamente sus propios mensajes."""

    def delete(self, request, pk: int):
        """Rechaza borrar mensajes ajenos o respuestas de instructores."""
        alumno, externa = acceso.participante_de(request.user)
        filtro = {"pk": pk}
        if alumno is not None:
            filtro["autor_alumno"] = alumno
        else:
            filtro["autor_externo"] = externa
        msg = get_object_or_404(MensajeCurso, **filtro)
        msg.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
