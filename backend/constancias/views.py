"""Vistas de la API REST."""

import logging
from datetime import date

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from acceso.modulos import modulos_de
from pagos.services import enlazar_con_su_ficha

from . import reportes, services
from .gestion import busca_nombre
from .models import (
    Alumno,
    CargaPadron,
    Carrera,
    Documento,
    Empleado,
    FotoDocumento,
    TipoDocumento,
    normalizar_codigo,
    permisos_de,
)
from .periodos import texto_vacaciones
from .permissions import PuedeCancelar, PuedeEmitirEmpleados, PuedeVerReportes
from .serializers import (
    AlumnoConsultaSerializer,
    CancelarSerializer,
    CarreraSerializer,
    DocumentoSerializer,
    EmitirSerializer,
    EmpleadoConsultaSerializer,
    EnviarCorreoSerializer,
    PagoSerializer,
    ReporteFiltroSerializer,
    TipoDocumentoSerializer,
    VerificacionSerializer,
)
from .throttles import CorreoThrottle

logger = logging.getLogger(__name__)


class PerfilView(APIView):
    """Datos del usuario autenticado."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve usuario, rol y lo que puede hacer."""
        perfil = permisos_de(request.user)
        return Response(
            {
                "username": request.user.get_username(),
                "es_admin": request.user.is_staff,
                "modulos": modulos_de(perfil),
                "permisos": {
                    "emite": perfil.emite_algo,
                    "cancela": perfil.puede_cancelar,
                    "registra_pagos": perfil.registra_pagos,
                    "ve_reportes": perfil.ve_reportes,
                    "configura": perfil.configura_tramites,
                    "lleva_alumnos": perfil.usa_tramites and perfil.lleva_alumnos,
                    "mantenimiento": perfil.mantenimiento,
                    "confirma_pagos": perfil.confirma_pagos,
                    "concilia_pagos": perfil.concilia_pagos,
                    "carga_adeudos": perfil.carga_adeudos,
                    "pone_plazo": perfil.pone_plazo,
                    "pone_precios": perfil.pone_precios,
                    "ve_cuentas": perfil.ve_cuentas,
                    "maneja_compras": perfil.maneja_compras,
                    "autoriza_compras": perfil.autoriza_compras,
                    "arma_horarios": perfil.arma_horarios,
                    "ve_docentes": perfil.ve_docentes or perfil.coordina_docentes,
                    "coordina_docentes": perfil.coordina_docentes,
                    "lleva_asistencia": perfil.lleva_asistencia,
                    "maneja_laboratorios": perfil.maneja_laboratorios,
                    "publica_comunicacion": perfil.publica_comunicacion,
                    "maneja_capacitacion": perfil.maneja_capacitacion,
                    "atiende_atencion": perfil.atiende_atencion,
                    "usa_tablero": perfil.usa_tablero,
                    "coordina_extracurriculares": perfil.coordina_extracurriculares,
                    "libera_extracurriculares": perfil.libera_extracurriculares,
                    "maneja_oficios": perfil.maneja_oficios,
                    "maneja_reservas": perfil.maneja_reservas,
                    "ve_evidencias": perfil.ve_evidencias,
                    "maneja_contabilidad": perfil.maneja_contabilidad,
                    "autoriza_contabilidad": perfil.autoriza_contabilidad,
                    "maneja_badges": perfil.maneja_badges,
                    "maneja_cursos": perfil.maneja_cursos,
                },
                "correo_configurado": settings.CORREO_ACTIVO,
                "correo_dominio": settings.CORREO_DOMINIO,
                "direccion_alumnos": settings.DIRECCION_ALUMNOS,
            }
        )


class TipoDocumentoViewSet(viewsets.ReadOnlyModelViewSet):
    """Tipos de documento activos."""

    queryset = TipoDocumento.objects.filter(activo=True).prefetch_related("campos")
    serializer_class = TipoDocumentoSerializer
    pagination_class = None

    def get_serializer_context(self):
        """Cada tipo dice si el perfil de quien pregunta lo puede emitir."""
        contexto = super().get_serializer_context()
        return {**contexto, "permisos": permisos_de(self.request.user)}


class CarreraViewSet(viewsets.ReadOnlyModelViewSet):
    """Catálogo de carreras con sus planes (activos e inactivos, con su bandera)."""

    queryset = Carrera.objects.prefetch_related("planes")
    serializer_class = CarreraSerializer
    pagination_class = None


class AlumnoViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Consulta de un alumno por matrícula (para autocompletar el formulario)."""

    queryset = Alumno.objects.all()
    serializer_class = AlumnoConsultaSerializer
    lookup_field = "matricula"


class EmpleadoConsultaViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Consulta de un empleado por expediente (para autocompletar el formulario)."""

    permission_classes = [PuedeEmitirEmpleados]
    queryset = Empleado.objects.all()
    serializer_class = EmpleadoConsultaSerializer
    lookup_field = "expediente"
    lookup_value_regex = "[^/]+"


class PadronEstadoView(APIView):
    """Si ya se cargó el padrón de estudiantes y de cuándo es (para el formulario)."""

    def get(self, request):
        """Estado del padrón: ``cargado`` solo es verdad después de la primera carga."""
        carga = CargaPadron.objects.first()
        return Response(
            {
                "cargado": carga is not None,
                "ciclo": carga.ciclo if carga else "",
                "fecha": carga.fecha_del_padron if carga else "",
            }
        )


class VacacionesView(APIView):
    """Lo que dirá el documento sobre vacaciones según su fecha (para el formulario)."""

    def get(self, request):
        """``texto`` vacío: no hay un periodo validado y el documento sale sin él."""
        try:
            dia = date.fromisoformat(request.query_params.get("fecha", ""))
        except ValueError:
            dia = timezone.localdate()
        return Response({"texto": texto_vacaciones(dia)})


class DocumentoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Emisión, consulta y control de pago de documentos."""

    lookup_field = "folio"
    lookup_value_regex = r"[\w-]+"
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        """Según el perfil: todos los documentos o solo los que emitió."""
        qs = Documento.objects.select_related(
            "alumno", "empleado", "tipo", "emitido_por"
        ).prefetch_related("tipo__campos")
        user = self.request.user
        qs = permisos_de(user).filtrar(qs, user)
        params = self.request.query_params
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("alumno__nombre", texto)
                | Q(alumno__matricula__icontains=texto)
                | busca_nombre("empleado__nombre", texto)
                | Q(empleado__expediente__icontains=texto)
                | Q(folio__icontains=texto)
                | Q(recibo__icontains=texto)
                # En la hoja va con guiones: ABCD-EFGH-JKMN.
                | Q(codigo__istartswith=texto.replace("-", ""))
            )
        if estado := params.get("estado_pago"):
            qs = qs.filter(estado_pago=estado)
            if estado == Documento.Pago.PENDIENTE:  # lo cancelado ya no se cobra
                qs = qs.filter(cancelado=False)
        if (tipo := params.get("tipo", "")).isdecimal():
            qs = qs.filter(tipo_id=int(tipo))
        return qs

    def get_object(self):
        """El documento por su folio; los que no llevan folio, por su código."""
        clave = self.kwargs[self.lookup_field]
        documento = get_object_or_404(
            self.get_queryset(), Q(folio=clave) | Q(codigo=clave)
        )
        self.check_object_permissions(self.request, documento)
        return documento

    def get_serializer_class(self):
        """Elige el serializador según la acción."""
        return {
            "create": EmitirSerializer,
            "vista_previa": EmitirSerializer,
            "partial_update": PagoSerializer,
            "update": PagoSerializer,
        }.get(self.action, DocumentoSerializer)

    def get_permissions(self):
        """Cancelar lo decide el perfil."""
        if self.action == "cancelar":
            return [IsAuthenticated(), PuedeCancelar()]
        return super().get_permissions()

    def create(self, request, *args, **kwargs):
        """Emite un documento y responde con su representación completa."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        documento = serializer.save()
        data = DocumentoSerializer(documento, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="vista-previa")
    def vista_previa(self, request):
        """La hoja que saldría con esos datos: ni se guarda nada ni se gasta folio."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            hoja = services.muestra_de(serializer.save())
            transaction.set_rollback(True)
        respuesta = HttpResponse(hoja, content_type="application/pdf")
        respuesta["Cache-Control"] = "no-store"
        return respuesta

    def update(self, request, *args, **kwargs):
        """Actualiza solo el pago y devuelve el documento completo."""
        super().update(request, *args, **{**kwargs, "partial": True})
        return Response(DocumentoSerializer(self.get_object()).data)

    def perform_update(self, serializer):
        """El pago lo registra quien emitió el documento, o caja."""
        usuario = self.request.user
        if (
            serializer.instance.emitido_por_id != usuario.pk
            and not permisos_de(usuario).registra_pagos
        ):
            msg = "El pago lo registra quien emitió el documento o caja."
            raise PermissionDenied(msg)
        enlazar_con_su_ficha(serializer.save())

    @action(detail=True, methods=["post"])
    def cancelar(self, request, folio=None):
        """Cancela el documento (según el perfil) y anota quién fue."""
        documento = self.get_object()
        entrada = CancelarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        motivo = entrada.validated_data["motivo"]
        services.cancelar_documento(documento, motivo, request.user)
        return Response(DocumentoSerializer(documento).data)

    @action(detail=True, methods=["get"])
    def captura(self, request, folio=None):
        """Los datos con que se emitió, para hacer otro sin volver a capturarlos.

        Lleva la fotografía: solo es para quien puede emitir ese documento.
        """
        documento = self.get_object()
        if not permisos_de(request.user).puede_emitir(documento.tipo):
            msg = "Tu perfil no permite emitir este documento."
            raise PermissionDenied(msg)
        return Response(services.captura_de(documento))

    @staticmethod
    def _entrega_bloqueada(documento: Documento) -> Response | None:
        """Respuesta de rechazo si el documento no puede entregarse, o ``None``.

        Vale para toda salida del PDF (descarga y correo): un documento cancelado o
        «No pagado» no sale del sistema.
        """
        if documento.cancelado:
            return Response(
                {"detail": "El documento está cancelado."},
                status=status.HTTP_409_CONFLICT,
            )
        if not documento.pdf_disponible:
            return Response(
                {
                    "detail": "El documento no está pagado: el PDF se podrá entregar "
                    "cuando se registre el pago."
                },
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )
        return None

    @action(detail=True, methods=["get"])
    def pdf(self, request, folio=None):
        """Descarga el PDF tal como se emitió (siempre el mismo archivo).

        No se entrega si el documento está cancelado ni mientras esté «No pagado».
        """
        documento = self.get_object()
        if bloqueo := self._entrega_bloqueada(documento):
            return bloqueo
        respuesta = HttpResponse(
            services.pdf_de(documento), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = f'inline; filename="{documento.archivo_pdf}"'
        return respuesta

    @action(
        detail=True,
        methods=["post"],
        url_path="correo",
        throttle_classes=[UserRateThrottle, CorreoThrottle],
    )
    def correo(self, request, folio=None):
        """Manda el PDF por correo, con las mismas reglas que la descarga."""
        documento = self.get_object()
        if not settings.CORREO_ACTIVO:
            return Response(
                {"detail": "El envío por correo no está configurado en el servidor."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        entrada = EnviarCorreoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        if bloqueo := self._entrega_bloqueada(documento):
            return bloqueo
        destinatario = entrada.validated_data["correo"]
        try:
            services.enviar_por_correo(documento, destinatario)
        except services.CorreoNoEnviadoError:
            logger.exception("No se pudo enviar el documento %s por correo", folio)
            return Response(
                {
                    "detail": "No se pudo enviar el correo. Revisa la dirección o "
                    "avisa al administrador."
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        logger.info("Documento %s enviado por correo (usuario %s)", folio, request.user)
        return Response({"detail": f"Se envió el documento a {destinatario}."})


class _ReporteView(APIView):
    """Base de los reportes: según el perfil y con filtros validados."""

    permission_classes = [PuedeVerReportes]

    @staticmethod
    def _documentos(request, filtros):
        """Los del periodo y tipo pedidos, entre los que el usuario puede ver."""
        docs = reportes.filtrar(
            filtros.get("desde"), filtros.get("hasta"), filtros.get("tipo")
        )
        return permisos_de(request.user).filtrar(docs, request.user)

    @staticmethod
    def _filtros(request) -> dict:
        """Periodo y tipo pedidos en la URL, ya validados."""
        entrada = ReporteFiltroSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        return entrada.validated_data


class ReporteResumenView(_ReporteView):
    """Conteos de lo emitido en un periodo (sin montos)."""

    def get(self, request):
        """Resumen por pago, tipo, quien emitió y carrera."""
        filtros = self._filtros(request)
        docs = self._documentos(request, filtros)
        desde, hasta, tipo = (filtros.get(k) for k in ("desde", "hasta", "tipo"))
        return Response(
            {
                "desde": desde.isoformat() if desde else None,
                "hasta": hasta.isoformat() if hasta else None,
                "tipo": tipo.pk if tipo else None,
                **reportes.resumen(docs, desde, hasta),
            }
        )


class ReporteExcelView(_ReporteView):
    """Descarga en Excel de lo emitido en un periodo, con su resumen."""

    def get(self, request):
        """Libro .xlsx con la hoja «Resumen» y la hoja «Documentos»."""
        filtros = self._filtros(request)
        desde, hasta, tipo = (filtros.get(k) for k in ("desde", "hasta", "tipo"))
        contenido = reportes.libro_excel(
            self._documentos(request, filtros),
            desde,
            hasta,
            tipo.nombre if tipo else "",
        )
        nombre = "documentos"
        if desde or hasta:
            nombre += f"_{desde or 'inicio'}_{hasta or 'hoy'}"
        logger.info("Reporte en Excel descargado por %s", request.user)
        respuesta = HttpResponse(
            contenido,
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}.xlsx"'
        respuesta["Cache-Control"] = "no-store"
        return respuesta


def _documentos_publicos():
    """Consulta de documentos para el portal de verificación."""
    return Documento.objects.select_related("tipo").prefetch_related("tipo__campos")


class VerificarView(APIView):
    """Verificación pública por código: lo que está en el QR y al pie de la hoja."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, codigo):
        """Responde si el código corresponde a un documento u oficio vigente."""
        from oficios.services import verificar_oficio

        limpio = normalizar_codigo(codigo)
        # Lo que salió sin recuadro de validación no se consulta en el portal.
        documento = _documentos_publicos().filter(codigo=limpio, con_validacion=True)
        encontrado = documento.first()
        if encontrado is None and (resp_oficio := verificar_oficio(limpio)):
            return Response(resp_oficio)
        return Response(VerificacionSerializer(services.verificacion(encontrado)).data)


class VerificarFotoView(APIView):
    """Fotografía del documento, para quien verifica el código en el portal.

    Es la única imagen que se muestra: sirve para comparar a quien presenta el
    documento con quien se le expidió. Solo se entrega si el documento sigue
    vigente e intacto; en cualquier otro caso responde como si no existiera.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, codigo):
        """Devuelve el JPEG de la foto de un documento vigente."""
        documento = (
            _documentos_publicos()
            .filter(codigo=normalizar_codigo(codigo))
            .exclude(huella_foto="")
            .first()
        )
        if documento is None or services.estado_de(documento) != "vigente":
            raise Http404
        foto = FotoDocumento.objects.filter(documento=documento).first()
        if foto is None:
            raise Http404
        respuesta = HttpResponse(bytes(foto.imagen), content_type="image/jpeg")
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta
