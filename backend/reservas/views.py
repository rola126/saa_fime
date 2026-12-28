"""Vistas y permisos de la API de Reservas de espacios y recursos."""

import re
from datetime import date, datetime

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.gestion import busca_nombre
from constancias.models import permisos_de
from horarios.models import Salon
from mantenimiento.models import Equipo

from .excel import reservas_en_excel
from .models import Recurso, Reserva
from .pdf import reserva_en_pdf
from .serializers import (
    DevolverReservaSerializer,
    EquipoOpcionSerializer,
    MotivoReservaSerializer,
    RecursoSerializer,
    ReservaSerializer,
    SalonOpcionSerializer,
    UsuarioOpcionSerializer,
)
from .services import (
    actualizar_reserva,
    aprobar_reserva,
    crear_reserva,
    disponibilidad_del_dia,
    resumen_modulo,
)

User = get_user_model()


def _es_gestor(usuario) -> bool:
    return bool(usuario.is_staff or permisos_de(usuario).maneja_reservas)


def _numero_res(texto: str) -> int | None:
    coincide = re.fullmatch(r"RES-?0*(\d+)", texto.upper().strip())
    return int(coincide[1]) if coincide else None


def _leer_fecha(valor: str | None, campo: str) -> date | None:
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError as err:
        raise serializers.ValidationError({campo: ["Usa formato AAAA-MM-DD."]}) from err


class ManejaReservas(BasePermission):
    """Permite gestionar catálogo, autorizaciones, entregas y exportaciones."""

    message = "No tienes permiso para administrar reservas."

    def has_permission(self, request, view):
        """Solo administradores o cuentas con ``maneja_reservas``."""
        return bool(request.user.is_authenticated and _es_gestor(request.user))


class RecursoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Catálogo de espacios y equipos reservables."""

    serializer_class = RecursoSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Todos consultan; solo gestores crean o editan recursos."""
        if self.action in ("create", "update", "partial_update"):
            return [IsAuthenticated(), ManejaReservas()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Filtra por tipo, estado activo y búsqueda textual."""
        qs = Recurso.objects.select_related("salon", "equipo", "responsable")
        params = self.request.query_params
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        activo = params.get("activo", "").strip()
        if activo == "1":
            qs = qs.filter(activo=True)
        elif activo == "0":
            qs = qs.filter(activo=False)
        if q := params.get("q", "").strip()[:80]:
            qs = qs.filter(busca_nombre("nombre", q) | busca_nombre("ubicacion", q))
        return qs

    def _cargar_en_uso(self, recursos: list[Recurso]) -> None:
        if not recursos:
            return
        ids = [r.pk for r in recursos]
        en_uso = (
            Reserva.objects.filter(recurso_id__in=ids, estado=Reserva.Estado.EN_USO)
            .select_related("solicitante")
            .order_by("fecha", "hora_inicio", "id")
        )
        mapa: dict[int, Reserva] = {}
        for reserva in en_uso:
            mapa.setdefault(reserva.recurso_id, reserva)
        for recurso in recursos:
            recurso._en_uso_actual = mapa.get(recurso.pk)  # noqa: SLF001

    def list(self, request, *args, **kwargs):
        """Lista recursos indicando quién los tiene en uso actualmente."""
        recursos = list(self.filter_queryset(self.get_queryset()))
        self._cargar_en_uso(recursos)
        return Response(self.get_serializer(recursos, many=True).data)

    def retrieve(self, request, *args, **kwargs):
        """Detalle de un recurso incluyendo si está en uso."""
        recurso = self.get_object()
        self._cargar_en_uso([recurso])
        return Response(self.get_serializer(recurso).data)


class ReservaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Solicitudes de apartado de espacios y préstamo de recursos."""

    serializer_class = ReservaSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Las acciones administrativas requieren ``ManejaReservas``."""
        solo_gestor = ("aprobar", "rechazar", "entregar", "devolver", "excel")
        if self.action in solo_gestor:
            return [IsAuthenticated(), ManejaReservas()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Filtra reservas por recurso, tipo, estado, fechas, propias o texto."""
        qs = Reserva.objects.select_related(
            "recurso",
            "solicitante",
            "autorizada_por",
            "entregada_por",
            "devuelta_a",
        )
        params = self.request.query_params
        if (recurso := params.get("recurso", "").strip()) and recurso.isdigit():
            qs = qs.filter(recurso_id=recurso)
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(recurso__tipo=tipo)
        if params.get("mias") == "1":
            qs = qs.filter(solicitante=self.request.user)
        if estado := params.get("estado", "").strip():
            if estado == "abiertas":
                qs = qs.filter(estado__in=Reserva.OCUPAN)
            elif estado == "retrasadas":
                ahora = timezone.localtime().replace(tzinfo=None)
                ids = [
                    r.pk
                    for r in qs.filter(estado=Reserva.Estado.EN_USO)
                    if datetime.combine(r.fecha, r.hora_fin) < ahora
                ]
                qs = qs.filter(pk__in=ids)
            else:
                qs = qs.filter(estado=estado)
        if desde := _leer_fecha(params.get("desde", "").strip(), "desde"):
            qs = qs.filter(fecha__gte=desde)
        if hasta := _leer_fecha(params.get("hasta", "").strip(), "hasta"):
            qs = qs.filter(fecha__lte=hasta)
        if q := params.get("q", "").strip()[:80]:
            filtro = (
                busca_nombre("motivo", q)
                | busca_nombre("recurso__nombre", q)
                | busca_nombre("solicitante_nombre", q)
                | busca_nombre("area", q)
                | Q(solicitante__username__icontains=q)
            )
            if (num := _numero_res(q)) is not None:
                filtro |= Q(pk=num)
            qs = qs.filter(filtro)
        return qs

    def create(self, request, *args, **kwargs):
        """Crea una reserva validando disponibilidad, clases y capacidad."""
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        reserva = crear_reserva(
            ser.validated_data, request.user, _es_gestor(request.user)
        )
        salida = self.get_serializer(reserva).data
        return Response(salida, status=201)

    def partial_update(self, request, *args, **kwargs):
        """Gestores editan pendiente/aprobada; solicitante solo la suya pendiente."""
        reserva = self.get_object()
        gestor = _es_gestor(request.user)
        editables = (Reserva.Estado.PENDIENTE, Reserva.Estado.APROBADA)
        if gestor:
            if reserva.estado not in editables:
                raise serializers.ValidationError(
                    {
                        "non_field_errors": [
                            "Solo se editan reservas pendientes o aprobadas."
                        ]
                    }
                )
        elif (
            reserva.solicitante_id != request.user.pk
            or reserva.estado != Reserva.Estado.PENDIENTE
        ):
            raise PermissionDenied(
                "Solo puedes editar tus propias reservas mientras sigan pendientes."
            )
        ser = self.get_serializer(reserva, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        actualizada = actualizar_reserva(reserva, ser.validated_data)
        return Response(self.get_serializer(actualizada).data)

    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        """Autoriza una reserva pendiente volviendo a validar empalmes."""
        reserva = aprobar_reserva(self.get_object(), request.user)
        return Response(self.get_serializer(reserva).data)

    @action(detail=True, methods=["post"])
    def rechazar(self, request, pk=None):
        """Rechaza una reserva pendiente con motivo obligatorio."""
        reserva = self.get_object()
        if reserva.estado != Reserva.Estado.PENDIENTE:
            raise serializers.ValidationError(
                {"non_field_errors": ["Solo se pueden rechazar reservas pendientes."]}
            )
        ser = MotivoReservaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        reserva.estado = Reserva.Estado.RECHAZADA
        reserva.motivo_rechazo = ser.validated_data["motivo"]
        reserva.autorizada_por = request.user
        reserva.autorizada_en = timezone.now()
        reserva.save(
            update_fields=[
                "estado",
                "motivo_rechazo",
                "autorizada_por",
                "autorizada_en",
            ]
        )
        return Response(self.get_serializer(reserva).data)

    @action(detail=True, methods=["post"])
    def entregar(self, request, pk=None):
        """Marca una reserva aprobada como entregada o en uso."""
        reserva = self.get_object()
        if reserva.estado != Reserva.Estado.APROBADA:
            raise serializers.ValidationError(
                {
                    "non_field_errors": [
                        "Solo se pueden entregar reservas previamente aprobadas."
                    ]
                }
            )
        reserva.estado = Reserva.Estado.EN_USO
        reserva.entregada_por = request.user
        reserva.entregada_en = timezone.now()
        reserva.save(update_fields=["estado", "entregada_por", "entregada_en"])
        return Response(self.get_serializer(reserva).data)

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        """Registra la devolución o finalización de una reserva."""
        reserva = self.get_object()
        if reserva.estado not in (Reserva.Estado.EN_USO, Reserva.Estado.APROBADA):
            raise serializers.ValidationError(
                {"non_field_errors": ["Solo se cierran reservas aprobadas o en uso."]}
            )
        ser = DevolverReservaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        reserva.estado = Reserva.Estado.DEVUELTA
        reserva.devuelta_a = request.user
        reserva.devuelta_en = timezone.now()
        reserva.nota_devolucion = ser.validated_data["nota_devolucion"]
        reserva.save(
            update_fields=["estado", "devuelta_a", "devuelta_en", "nota_devolucion"]
        )
        return Response(self.get_serializer(reserva).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """Cancela una reserva con motivo (gestor o solicitante en abiertas)."""
        reserva = self.get_object()
        gestor = _es_gestor(request.user)
        if gestor:
            permitidos = Reserva.OCUPAN
        elif reserva.solicitante_id == request.user.pk:
            permitidos = (Reserva.Estado.PENDIENTE, Reserva.Estado.APROBADA)
        else:
            raise PermissionDenied("Solo puedes cancelar tus propias reservas.")
        if reserva.estado not in permitidos:
            raise serializers.ValidationError(
                {"non_field_errors": ["Esta reserva ya no se puede cancelar."]}
            )
        ser = MotivoReservaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        reserva.estado = Reserva.Estado.CANCELADA
        reserva.motivo_rechazo = ser.validated_data["motivo"]
        reserva.save(update_fields=["estado", "motivo_rechazo"])
        return Response(self.get_serializer(reserva).data)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """Descarga el comprobante membretado de la reserva."""
        reserva = self.get_object()
        contenido = reserva_en_pdf(reserva)
        respuesta = HttpResponse(contenido, content_type="application/pdf")
        respuesta["Content-Disposition"] = (
            f'inline; filename="reserva-{reserva.folio.lower()}.pdf"'
        )
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta

    @action(detail=False, methods=["get"])
    def excel(self, request):
        """Exporta a Excel las reservas filtradas."""
        return reservas_en_excel(self.filter_queryset(self.get_queryset()))


class DisponibilidadView(APIView):
    """Consulta bloques ocupados (clases y reservas) de un recurso y fecha."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve la ocupación del día solicitado."""
        recurso_id = request.query_params.get("recurso", "").strip()
        fecha_raw = request.query_params.get("fecha", "").strip()
        excluir_raw = request.query_params.get("excluir", "").strip()
        if not recurso_id.isdigit():
            raise serializers.ValidationError({"recurso": ["Elige un recurso."]})
        fecha = _leer_fecha(fecha_raw, "fecha")
        if fecha is None:
            raise serializers.ValidationError({"fecha": ["Elige una fecha."]})
        recurso = get_object_or_404(Recurso, pk=int(recurso_id))
        excluir = int(excluir_raw) if excluir_raw.isdigit() else None
        return Response(disponibilidad_del_dia(recurso, fecha, excluir_id=excluir))


class ResumenReservasView(APIView):
    """Indicadores rápidos para Reservas e Inicio."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve conteos de pendientes, hoy, en uso, retrasadas y propias."""
        return Response(resumen_modulo(request.user))


class OpcionesReservasView(APIView):
    """Catálogos auxiliares para vincular salones, equipos y responsables."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve salones activos, equipos vigentes y usuarios activos."""
        salones = Salon.objects.filter(activo=True).order_by("tipo", "nombre")
        equipos = Equipo.objects.filter(baja__isnull=True).order_by("lugar", "nombre")
        usuarios = User.objects.filter(is_active=True).order_by("username")
        return Response(
            {
                "salones": SalonOpcionSerializer(salones, many=True).data,
                "equipos": EquipoOpcionSerializer(equipos, many=True).data,
                "usuarios": UsuarioOpcionSerializer(usuarios, many=True).data,
            }
        )
