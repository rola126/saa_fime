"""API de mantenimiento (prefijo ``/api/mantenimiento/``)."""

from django.db import transaction
from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from constancias.models import permisos_de

from .models import Solicitud
from .serializers import (
    AtenderSerializer,
    SolicitudDetalleSerializer,
    SolicitudSerializer,
)


class AtiendeMantenimiento(IsAuthenticated):
    """El administrador o quien tiene permiso para atender mantenimiento."""

    message = "No tienes permiso para atender mantenimiento."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).mantenimiento
        )


class SolicitudViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Cualquiera reporta y sigue lo suyo; quien atiende ve y mueve todo."""

    lookup_value_regex = r"\d+"

    def get_serializer_class(self):
        """La lista no carga el historial."""
        if self.action == "retrieve":
            return SolicitudDetalleSerializer
        return SolicitudSerializer

    def get_queryset(self):
        """Las que puede ver; las abiertas, urgentes y más viejas primero."""
        qs = Solicitud.objects.select_related("reportada_por")
        if not permisos_de(self.request.user).mantenimiento:
            qs = qs.filter(reportada_por=self.request.user)
        if self.action != "list":
            return qs.prefetch_related("avances__usuario")
        params = self.request.query_params
        if texto := params.get("q", "").strip():
            qs = qs.filter(
                Q(titulo__icontains=texto)
                | Q(lugar__icontains=texto)
                | Q(responsable__icontains=texto)
            )
        if params.get("estado") == "abiertas":
            return qs.filter(estado__in=Solicitud.ABIERTAS).order_by(
                "-urgente", "fecha", "id"
            )
        if params.get("estado") == "cerradas":
            return qs.exclude(estado__in=Solicitud.ABIERTAS)
        return qs

    def perform_create(self, serializer):
        """Queda a nombre de quien la reporta."""
        serializer.save(reportada_por=self.request.user)

    @action(detail=True, methods=["post"], permission_classes=[AtiendeMantenimiento])
    def atender(self, request, pk=None):
        """Cambia el estado o el responsable y lo deja en el historial."""
        solicitud = self.get_object()
        entrada = AtenderSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        with transaction.atomic():
            avance = entrada.save(solicitud=solicitud, usuario=request.user)
            solicitud.estado = avance.estado
            solicitud.responsable = avance.responsable
            solicitud.save(update_fields=["estado", "responsable"])
        return Response(SolicitudDetalleSerializer(self.get_object()).data)
