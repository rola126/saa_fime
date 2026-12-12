"""Vistas de la API REST."""

from django.db.models import Q, Sum
from django.http import HttpResponse
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from . import firma, services
from .models import Alumno, Carrera, Documento, TipoDocumento
from .pdf import generar_pdf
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
    """Catálogo de carreras con sus planes (activos e inactivos, con su bandera)."""

    queryset = Carrera.objects.prefetch_related("planes")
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
        """Descarga el PDF firmado."""
        documento = self.get_object()
        if documento.cancelado:
            return Response(
                {"detail": "El documento está cancelado."},
                status=status.HTTP_409_CONFLICT,
            )
        respuesta = HttpResponse(generar_pdf(documento), content_type="application/pdf")
        respuesta["Content-Disposition"] = f'inline; filename="{documento.folio}.pdf"'
        return respuesta


class VerificarView(APIView):
    """Verificación pública de autenticidad por folio (sin datos sensibles)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request, folio):
        """Responde si el folio existe y su sello es válido y vigente."""
        documento = Documento.objects.filter(folio=folio).select_related("tipo").first()
        datos = {
            "folio": folio,
            "encontrado": documento is not None,
            "valido": False,
            "tipo": None,
            "nombre_parcial": None,
            "fecha": None,
        }
        if documento:
            datos.update(
                valido=firma.verificar(documento) and not documento.cancelado,
                tipo=documento.tipo.nombre,
                nombre_parcial=services.nombre_parcial(
                    documento.datos.get("nombre", "")
                ),
                fecha=documento.fecha,
            )
        return Response(VerificacionSerializer(datos).data)
