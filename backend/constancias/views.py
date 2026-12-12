"""Vistas de la API REST."""

import hashlib

from django.conf import settings
from django.db.models import Q, Sum
from django.http import HttpResponse
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from . import services
from .models import Alumno, Carrera, Documento, TipoDocumento, normalizar_codigo
from .permissions import EsAdministrador
from .serializers import (
    AlumnoSerializer,
    CancelarSerializer,
    CarreraSerializer,
    DocumentoSerializer,
    EmitirSerializer,
    PagoSerializer,
    TipoDocumentoSerializer,
    VerificacionSerializer,
)
from .sin_login import SinLoginAdmin


class LoginView(TokenObtainPairView):
    """Inicio de sesión con límite de intentos contra fuerza bruta."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class PerfilView(APIView):
    """Datos del usuario autenticado."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve usuario, rol y si se está en el modo temporal sin login."""
        return Response(
            {
                "username": request.user.get_username(),
                "es_admin": request.user.is_staff,
                "sin_login": isinstance(
                    request.successful_authenticator, SinLoginAdmin
                ),
            }
        )


class TipoDocumentoViewSet(viewsets.ReadOnlyModelViewSet):
    """Tipos de documento activos."""

    queryset = TipoDocumento.objects.filter(activo=True).prefetch_related("campos")
    serializer_class = TipoDocumentoSerializer
    pagination_class = None


class CarreraViewSet(viewsets.ReadOnlyModelViewSet):
    """Catálogo de carreras activas."""

    queryset = Carrera.objects.filter(activa=True).prefetch_related("planes")
    serializer_class = CarreraSerializer
    pagination_class = None


class AlumnoViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Consulta de un alumno por matrícula (para autocompletar el formulario)."""

    queryset = Alumno.objects.all()
    serializer_class = AlumnoSerializer
    lookup_field = "matricula"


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
        """Admin ve todo; una secretaria solo lo que ella emitió."""
        qs = Documento.objects.select_related(
            "alumno", "tipo", "emitido_por"
        ).prefetch_related("tipo__campos")
        user = self.request.user
        if not user.is_staff:
            qs = qs.filter(emitido_por=user)
        params = self.request.query_params
        if texto := params.get("q", "").strip():
            qs = qs.filter(
                Q(alumno__nombre__icontains=texto)
                | Q(alumno__matricula__icontains=texto)
                | Q(folio__icontains=texto)
            )
        if estado := params.get("estado_pago"):
            qs = qs.filter(estado_pago=estado)
        return qs

    def get_serializer_class(self):
        """Elige el serializador según la acción."""
        return {
            "create": EmitirSerializer,
            "partial_update": PagoSerializer,
            "update": PagoSerializer,
        }.get(self.action, DocumentoSerializer)

    def get_permissions(self):
        """Cancelar es exclusivo del administrador."""
        if self.action == "cancelar":
            return [EsAdministrador()]
        return super().get_permissions()

    def create(self, request, *args, **kwargs):
        """Emite un documento y responde con su representación completa."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        documento = serializer.save()
        data = DocumentoSerializer(documento, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        """Actualiza solo el pago y devuelve el documento completo."""
        super().update(request, *args, **{**kwargs, "partial": True})
        return Response(DocumentoSerializer(self.get_object()).data)

    def list(self, request, *args, **kwargs):
        """Lista paginada, con el total cobrado del filtro actual."""
        response = super().list(request, *args, **kwargs)
        cobrado = self.filter_queryset(self.get_queryset()).filter(
            estado_pago=Documento.Pago.PAGADO, cancelado=False
        )
        response.data["total_cobrado"] = cobrado.aggregate(t=Sum("monto"))["t"] or 0
        return response

    @action(detail=True, methods=["post"])
    def cancelar(self, request, folio=None):
        """Cancela el documento (solo administrador)."""
        documento = self.get_object()
        entrada = CancelarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.cancelar_documento(documento, entrada.validated_data["motivo"])
        return Response(DocumentoSerializer(documento).data)

    @action(detail=True, methods=["get"])
    def pdf(self, request, folio=None):
        """Descarga el PDF tal como se emitió (siempre el mismo archivo)."""
        documento = self.get_object()
        if documento.cancelado:
            return Response(
                {"detail": "El documento está cancelado."},
                status=status.HTTP_409_CONFLICT,
            )
        respuesta = HttpResponse(
            services.pdf_de(documento), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = f'inline; filename="{documento.folio}.pdf"'
        return respuesta


def _documentos_publicos():
    """Consulta de documentos para el portal de verificación."""
    return Documento.objects.select_related("tipo").prefetch_related("tipo__campos")


class VerificarView(APIView):
    """Verificación pública por código: lo que está en el QR y al pie de la hoja."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, codigo):
        """Responde si el código corresponde a un documento emitido y vigente."""
        documento = _documentos_publicos().filter(codigo=normalizar_codigo(codigo))
        return Response(
            VerificacionSerializer(services.verificacion(documento.first())).data
        )


class VerificarPdfView(APIView):
    """El PDF original de un documento vigente, para verlo junto al resultado."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, codigo):
        """Devuelve el archivo emitido; los cancelados o alterados no se muestran."""
        documento = _documentos_publicos().filter(codigo=normalizar_codigo(codigo))
        documento = documento.first()
        if documento is None or services.estado_de(documento) != "vigente":
            return Response(
                {"detail": "No disponible."}, status=status.HTTP_404_NOT_FOUND
            )
        respuesta = HttpResponse(
            services.pdf_de(documento), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = f'inline; filename="{documento.folio}.pdf"'
        return respuesta


class VerificarArchivoView(APIView):
    """Verificación pública subiendo el PDF: solo el archivo original coincide."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    parser_classes = [MultiPartParser]

    def post(self, request):
        """Calcula la huella del archivo y busca el documento que la tiene."""
        demasiado = Response(
            {"detail": "El archivo es demasiado grande para ser un documento."},
            status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
        maximo = settings.VERIFY_MAX_BYTES
        # Se rechaza por la cabecera antes de leer el cuerpo.
        if int(request.META.get("CONTENT_LENGTH") or 0) > maximo + 4096:
            return demasiado
        archivo = request.FILES.get("archivo")
        if archivo is None:
            return Response(
                {"detail": "Falta el archivo."}, status=status.HTTP_400_BAD_REQUEST
            )
        if archivo.size > maximo:
            return demasiado
        huella = hashlib.sha256()
        for trozo in archivo.chunks():
            huella.update(trozo)
        huella = huella.hexdigest()
        documento = _documentos_publicos().filter(huella_pdf=huella).first()
        return Response(
            VerificacionSerializer(services.verificacion(documento, huella)).data
        )
