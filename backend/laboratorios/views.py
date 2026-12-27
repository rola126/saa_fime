"""API de laboratorios (prefijo ``/api/laboratorios/``)."""

from django.db.models import F, Q
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from constancias.gestion import busca_nombre
from constancias.models import permisos_de

from . import services
from .models import Material, Prestamo
from .serializers import (
    DevolverSerializer,
    MaterialSerializer,
    NuevoPrestamoSerializer,
    PrestamoSerializer,
    ResolverSerializer,
)


class ManejaLaboratorios(IsAuthenticated):
    """El administrador o quien administra material y adeudos de laboratorio."""

    message = "No tienes permiso para administrar el catálogo de laboratorios."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).maneja_laboratorios
        )


class MaterialViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Catálogo de material prestable de talleres."""

    serializer_class = MaterialSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Consultar va con entrar; crear y editar requiere administrar."""
        solo_ver = self.action in ("list", "retrieve", "resumen", "para_prestar")
        return [IsAuthenticated() if solo_ver else ManejaLaboratorios()]

    def get_queryset(self):
        """Filtra por taller, estado activo y texto."""
        qs = Material.objects.con_disponibles().select_related("equipo")
        if self.action != "list":
            return qs
        params = self.request.query_params
        if params.get("estado") != "todos":
            qs = qs.filter(activo=params.get("estado") != "inactivos")
        if taller := params.get("taller", "").strip():
            qs = qs.filter(taller=taller)
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("nombre", texto)
                | busca_nombre("taller", texto)
                | Q(codigo__icontains=texto)
            )
        return qs

    @action(detail=False, url_path="para-prestar")
    def para_prestar(self, request):
        """Todo lo que hoy se puede prestar, sin páginas, para elegirlo."""
        libres = self.get_queryset().filter(activo=True, total__gt=F("prestados"))
        return Response(self.get_serializer(libres, many=True).data)

    @action(detail=False)
    def resumen(self, request):
        """Lista de talleres y totales rápidos."""
        talleres = sorted(
            set(Material.objects.values_list("taller", flat=True)), key=str.casefold
        )
        hoy = timezone.localdate()
        abiertos = Prestamo.objects.filter(estado__in=Prestamo.ABIERTOS)
        return Response(
            {
                "talleres": talleres,
                "en_prestamo": abiertos.filter(estado=Prestamo.Estado.PRESTADO).count(),
                "vencidos": abiertos.filter(
                    estado=Prestamo.Estado.PRESTADO, fecha_limite__lt=hoy
                ).count(),
                "incidencias": abiertos.filter(
                    estado__in=(Prestamo.Estado.DANADO, Prestamo.Estado.EXTRAVIADO)
                ).count(),
            }
        )


class PrestamoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Registro de préstamos, devoluciones e incidencias."""

    http_method_names = ["get", "post", "head", "options"]
    serializer_class = PrestamoSerializer

    def get_permissions(self):
        """Resolver incidencias requiere ``maneja_laboratorios``."""
        if self.action == "resolver":
            return [ManejaLaboratorios()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Filtra por estado, taller o persona/material."""
        qs = Prestamo.objects.select_related(
            "material", "alumno", "empleado", "prestado_por", "recibido_por"
        )
        if self.action != "list":
            return qs
        params = self.request.query_params
        estado = params.get("estado", "abiertos")
        if estado == "abiertos":
            qs = qs.filter(estado__in=Prestamo.ABIERTOS).order_by("fecha_limite", "id")
        elif estado == "vencidos":
            qs = qs.filter(
                estado=Prestamo.Estado.PRESTADO, fecha_limite__lt=timezone.localdate()
            )
        elif estado == "incidencias":
            qs = qs.filter(
                estado__in=(Prestamo.Estado.DANADO, Prestamo.Estado.EXTRAVIADO)
            )
        elif estado in dict(Prestamo.Estado.choices):
            qs = qs.filter(estado=estado)
        if taller := params.get("taller", "").strip():
            qs = qs.filter(material__taller=taller)
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("material__nombre", texto)
                | busca_nombre("alumno__nombre", texto)
                | busca_nombre("empleado__nombre", texto)
                | Q(alumno__matricula__icontains=texto)
                | Q(empleado__expediente__icontains=texto)
            )
        return qs

    def create(self, request, *args, **kwargs):
        """Registra un nuevo préstamo."""
        entrada = NuevoPrestamoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        prestamo = services.prestar(**entrada.validated_data, usuario=request.user)
        completo = self.get_queryset().get(pk=prestamo.pk)
        return Response(
            PrestamoSerializer(completo).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        """Marca un préstamo como devuelto, dañado o extraviado."""
        entrada = DevolverSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        prestamo = services.devolver(
            self.get_object(), request.user, **entrada.validated_data
        )
        return Response(
            PrestamoSerializer(self.get_queryset().get(pk=prestamo.pk)).data
        )

    @action(detail=True, methods=["post"])
    def resolver(self, request, pk=None):
        """Da por resuelta una incidencia de daño o extravío."""
        entrada = ResolverSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        prestamo = services.resolver(
            self.get_object(), request.user, nota=entrada.validated_data["nota"]
        )
        return Response(
            PrestamoSerializer(self.get_queryset().get(pk=prestamo.pk)).data
        )
