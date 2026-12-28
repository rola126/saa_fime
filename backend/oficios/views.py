"""API de oficios y minutas (``/api/oficios/``)."""

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.gestion import busca_nombre
from constancias.models import Puesto, permisos_de

from . import excel, pdf, services
from .models import Acuerdo, Minuta, Oficio, SerieOficio
from .serializers import (
    AcuerdoSerializer,
    AcusePdfSerializer,
    AvanceAcuerdoSerializer,
    CancelarOficioSerializer,
    MinutaDetalleSerializer,
    MinutaSerializer,
    OficioSerializer,
    PersonaOpcionSerializer,
    PuestoOpcionSerializer,
    SerieOficioSerializer,
)

User = get_user_model()


class ManejaOficios(IsAuthenticated):
    """Administrador o quien gestiona oficios, minutas y acuerdos."""

    message = "No tienes permiso para modificar oficios ni minutas."

    def has_permission(self, request, view) -> bool:
        """Verifica el permiso ``maneja_oficios``."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).maneja_oficios
        )


class SerieOficioViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Series institucionales de numeración de oficios."""

    serializer_class = SerieOficioSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Consultar va con entrar; crear y editar requiere gestionar."""
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [ManejaOficios()]

    def get_queryset(self):
        """Todas las series ordenadas."""
        return SerieOficio.objects.all().order_by("orden", "prefijo")


class OficioViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Registro, foliación anual, PDF oficial, acuses y seguimiento de oficios."""

    serializer_class = OficioSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Lectura y PDF van con entrar; cambios y Excel requieren gestionar."""
        solo_ver = self.action in ("list", "retrieve", "pdf") or (
            self.action == "acuse" and self.request.method == "GET"
        )
        return [IsAuthenticated() if solo_ver else ManejaOficios()]

    def get_queryset(self):
        """Filtra por tipo, estado, serie, año y texto sin cargar acuses."""
        qs = Oficio.objects.sin_acuse().select_related(
            "serie", "firmante", "turnado_a", "creado_por"
        )
        if self.action not in ("list", "excel"):
            return qs
        params = self.request.query_params
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if estado := params.get("estado", "").strip():
            qs = qs.filter(estado=estado)
        if (serie := params.get("serie", "").strip()) and serie.isdigit():
            qs = qs.filter(serie_id=serie)
        if (anio := params.get("anio", "").strip()) and anio.isdigit():
            qs = qs.filter(anio=anio)
        if q := params.get("q", "").strip()[:80]:
            qs = qs.filter(
                Q(folio__icontains=q)
                | Q(folio_externo__icontains=q)
                | busca_nombre("asunto", q)
                | busca_nombre("destinatario", q)
                | busca_nombre("dependencia", q)
            )
        return qs

    def create(self, request, *args, **kwargs):
        """Crea el oficio asignando folio consecutivo anual atómico."""
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        oficio = services.crear_oficio(entrada.validated_data, request.user)
        cargado = self.get_queryset().get(pk=oficio.pk)
        return Response(
            self.get_serializer(cargado).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """Entrega el PDF oficial membretado del oficio."""
        oficio = self.get_object()
        resp = HttpResponse(pdf.oficio_en_pdf(oficio), content_type="application/pdf")
        limpio = oficio.folio.replace("/", "-")
        resp["Content-Disposition"] = f'inline; filename="oficio-{limpio}.pdf"'
        resp["Cache-Control"] = "private, no-store"
        return resp

    @action(
        detail=True,
        methods=["get", "post", "delete"],
        parser_classes=[MultiPartParser],
    )
    def acuse(self, request, pk=None):
        """Descarga, sube o quita el PDF escaneado del acuse o copia firmada."""
        oficio = Oficio.objects.get(pk=self.get_object().pk)
        if request.method == "GET":
            if not oficio.acuse_pdf:
                return Response(
                    {"detail": "Este oficio no tiene acuse PDF."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            resp = HttpResponse(bytes(oficio.acuse_pdf), content_type="application/pdf")
            limpio = oficio.folio.replace("/", "-")
            resp["Content-Disposition"] = f'inline; filename="acuse-{limpio}.pdf"'
            resp["Cache-Control"] = "private, no-store"
            return resp
        if request.method == "DELETE":
            oficio.acuse_pdf = None
            oficio.acuse_nombre = ""
            oficio.save(update_fields=["acuse_pdf", "acuse_nombre"])
            return Response(status=status.HTTP_204_NO_CONTENT)
        entrada = AcusePdfSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nombre, contenido = entrada.validated_data["archivo"]
        oficio.acuse_pdf = contenido
        oficio.acuse_nombre = nombre
        oficio.save(update_fields=["acuse_pdf", "acuse_nombre"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=True, methods=["post"], url_path="marcar-enviado")
    def marcar_enviado(self, request, pk=None):
        """Marca el oficio como enviado y registra la fecha."""
        oficio = self.get_object()
        if oficio.estado == Oficio.Estado.CANCELADO:
            return Response(
                {"detail": "No se puede enviar un oficio cancelado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        oficio.estado = Oficio.Estado.ENVIADO
        oficio.fecha_envio = oficio.fecha_envio or timezone.localdate()
        oficio.save(update_fields=["estado", "fecha_envio"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=True, methods=["post"], url_path="marcar-respondido")
    def marcar_respondido(self, request, pk=None):
        """Marca el oficio como respondido."""
        oficio = self.get_object()
        if oficio.estado == Oficio.Estado.CANCELADO:
            return Response(
                {"detail": "No se puede responder un oficio cancelado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        oficio.estado = Oficio.Estado.RESPONDIDO
        oficio.save(update_fields=["estado"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """Cancela el oficio conservando su folio y exigiendo motivo."""
        oficio = self.get_object()
        if oficio.estado == Oficio.Estado.CANCELADO:
            return Response(
                {"detail": "Este oficio ya está cancelado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        entrada = CancelarOficioSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        oficio.estado = Oficio.Estado.CANCELADO
        oficio.motivo_cancelacion = entrada.validated_data["motivo"]
        oficio.save(update_fields=["estado", "motivo_cancelacion"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=False, methods=["get"])
    def excel(self, request):
        """Exporta los oficios filtrados en Excel."""
        return excel.oficios_en_excel(self.get_queryset())


class MinutaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Minutas de juntas con folio anual, acuerdos y PDF."""

    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Lectura y PDF van con entrar; gestionar requiere ``maneja_oficios``."""
        if self.action in ("list", "retrieve", "pdf"):
            return [IsAuthenticated()]
        return [ManejaOficios()]

    def get_serializer_class(self):
        """Detalle incluye lista de acuerdos."""
        if self.action == "retrieve":
            return MinutaDetalleSerializer
        return MinutaSerializer

    def get_queryset(self):
        """Anota conteo de acuerdos y aplica filtros."""
        qs = (
            Minuta.objects.select_related("creada_por", "aprobada_por")
            .annotate(
                acuerdos_total=Count("acuerdos"),
                acuerdos_pendientes=Count(
                    "acuerdos", filter=Q(acuerdos__estado__in=Acuerdo.ABIERTOS)
                ),
            )
            .order_by("-fecha", "-anio", "-consecutivo", "-id")
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related("acuerdos__responsable", "acuerdos__minuta")
        if self.action != "list":
            return qs
        params = self.request.query_params
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if estado := params.get("estado", "").strip():
            qs = qs.filter(estado=estado)
        if (anio := params.get("anio", "").strip()) and anio.isdigit():
            qs = qs.filter(anio=anio)
        if q := params.get("q", "").strip()[:80]:
            qs = qs.filter(
                Q(folio__icontains=q)
                | busca_nombre("titulo", q)
                | busca_nombre("lugar", q)
            )
        return qs

    def create(self, request, *args, **kwargs):
        """Crea la minuta con folio anual automático ``MIN-XXXX/YYYY``."""
        entrada = MinutaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        minuta = services.crear_minuta(entrada.validated_data, request.user)
        cargada = self.get_queryset().get(pk=minuta.pk)
        return Response(MinutaSerializer(cargada).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """Entrega el PDF membretado de la minuta."""
        minuta = self.get_object()
        resp = HttpResponse(pdf.minuta_en_pdf(minuta), content_type="application/pdf")
        limpio = minuta.folio.replace("/", "-")
        resp["Content-Disposition"] = f'inline; filename="minuta-{limpio}.pdf"'
        resp["Cache-Control"] = "private, no-store"
        return resp

    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        """Marca la minuta como aprobada."""
        minuta = self.get_object()
        if minuta.estado == Minuta.Estado.CANCELADA:
            return Response(
                {"detail": "No se puede aprobar una minuta cancelada."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        minuta.estado = Minuta.Estado.APROBADA
        minuta.aprobada_por = request.user
        minuta.aprobada_en = timezone.now()
        minuta.save(update_fields=["estado", "aprobada_por", "aprobada_en"])
        return Response(
            MinutaDetalleSerializer(self.get_queryset().get(pk=minuta.pk)).data
        )

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """Cancela una minuta."""
        minuta = self.get_object()
        minuta.estado = Minuta.Estado.CANCELADA
        minuta.save(update_fields=["estado"])
        return Response(
            MinutaDetalleSerializer(self.get_queryset().get(pk=minuta.pk)).data
        )


class AcuerdoViewSet(viewsets.ModelViewSet):
    """Seguimiento de acuerdos derivados de minutas."""

    serializer_class = AcuerdoSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Crear, borrar y Excel requieren gestionar; PATCH valida responsable."""
        if self.action in ("create", "destroy", "excel"):
            return [ManejaOficios()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Filtra por estado, minuta, propios o búsqueda."""
        qs = Acuerdo.objects.select_related("minuta", "responsable").all()
        if self.action not in ("list", "excel"):
            return qs
        params = self.request.query_params
        estado = params.get("estado", "abiertos").strip()
        hoy = timezone.localdate()
        if estado == "abiertos":
            qs = qs.filter(estado__in=Acuerdo.ABIERTOS)
        elif estado == "vencidos":
            qs = qs.filter(estado__in=Acuerdo.ABIERTOS, fecha_limite__lt=hoy)
        elif estado in (Acuerdo.Estado.CUMPLIDO, Acuerdo.Estado.CANCELADO):
            qs = qs.filter(estado=estado)
        if params.get("mios") == "1":
            qs = qs.filter(responsable=self.request.user)
        if (minuta := params.get("minuta", "").strip()) and minuta.isdigit():
            qs = qs.filter(minuta_id=minuta)
        if q := params.get("q", "").strip()[:80]:
            qs = qs.filter(
                busca_nombre("descripcion", q)
                | busca_nombre("responsable_nombre", q)
                | Q(minuta__folio__icontains=q)
                | busca_nombre("minuta__titulo", q)
            )
        return qs

    def partial_update(self, request, *args, **kwargs):
        """Gestores editan todo; el responsable asignado solo cambia estado y avance."""
        acuerdo = self.get_object()
        maneja = permisos_de(request.user).maneja_oficios
        if not maneja and acuerdo.responsable_id != request.user.id:
            raise PermissionDenied("Solo el responsable o gestión actualiza esto.")
        cls = AcuerdoSerializer if maneja else AvanceAcuerdoSerializer
        entrada = cls(acuerdo, data=request.data, partial=True)
        entrada.is_valid(raise_exception=True)
        estado_nuevo = entrada.validated_data.get("estado", acuerdo.estado)
        extra = {"actualizado_por": request.user}
        if estado_nuevo == Acuerdo.Estado.CUMPLIDO and not acuerdo.cumplido_en:
            extra["cumplido_en"] = timezone.now()
        elif estado_nuevo in Acuerdo.ABIERTOS:
            extra["cumplido_en"] = None
        entrada.save(**extra)
        cargado = self.get_queryset().get(pk=acuerdo.pk)
        return Response(AcuerdoSerializer(cargado).data)

    @action(detail=False, methods=["get"])
    def excel(self, request):
        """Exporta los acuerdos filtrados en Excel."""
        return excel.acuerdos_en_excel(self.get_queryset())


class ResumenOficiosView(APIView):
    """Totales de oficios, minutas y acuerdos para Inicio y las listas."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Incluye totales globales y acuerdos propios del usuario."""
        return Response(services.resumen_modulo(request.user))


class OpcionesOficiosView(APIView):
    """Catálogos ligeros (series, puestos y personas) para formularios."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Evita que usuarios sin admin consulten endpoints de gestión."""
        return Response(
            {
                "series": SerieOficioSerializer(
                    SerieOficio.objects.filter(activa=True).order_by(
                        "orden", "prefijo"
                    ),
                    many=True,
                ).data,
                "puestos": PuestoOpcionSerializer(
                    Puesto.objects.all().order_by("id"), many=True
                ).data,
                "personas": PersonaOpcionSerializer(
                    User.objects.filter(is_active=True).order_by(
                        "first_name", "username"
                    ),
                    many=True,
                ).data,
            }
        )
