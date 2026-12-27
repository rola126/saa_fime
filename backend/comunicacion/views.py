"""API de calendario interno y avisos oficiales (``/api/comunicacion/``)."""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.gestion import busca_nombre
from constancias.models import permisos_de
from constancias.serializers import PeriodoSerializer

from .models import AvisoOficial, EventoCalendario, Publico
from .serializers import AvisoOficialSerializer, EventoSerializer


class PublicaComunicacion(IsAuthenticated):
    """El administrador o quien publica fechas y avisos."""

    message = "No tienes permiso para publicar en el calendario ni en avisos."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).publica_comunicacion
        )


class EventoViewSet(viewsets.ModelViewSet):
    """Fechas del calendario interno."""

    serializer_class = EventoSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Consultar va con entrar; editar requiere publicar."""
        solo_ver = self.action in ("list", "retrieve")
        return [IsAuthenticated() if solo_ver else PublicaComunicacion()]

    def get_queryset(self):
        """Filtra por categoría, público, rango de fechas o texto."""
        qs = EventoCalendario.objects.select_related("creado_por")
        if self.action != "list":
            return qs
        params = self.request.query_params
        if categoria := params.get("categoria", "").strip():
            qs = qs.filter(categoria=categoria)
        if publico := params.get("publico", "").strip():
            qs = qs.filter(publico=publico)
        periodo = PeriodoSerializer(data=params)
        periodo.is_valid(raise_exception=True)
        if desde := periodo.validated_data.get("desde"):
            qs = qs.filter(fin__gte=desde)
        if hasta := periodo.validated_data.get("hasta"):
            qs = qs.filter(inicio__lte=hasta)
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("titulo", texto) | busca_nombre("descripcion", texto)
            )
        return qs

    def perform_create(self, serializer):
        """Registra quién creó la fecha."""
        serializer.save(creado_por=self.request.user)


class AvisoViewSet(viewsets.ModelViewSet):
    """Avisos oficiales con vigencia y segmentación."""

    serializer_class = AvisoOficialSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Consultar va con entrar; publicar y borrar requiere permiso."""
        solo_ver = self.action in ("list", "retrieve")
        return [IsAuthenticated() if solo_ver else PublicaComunicacion()]

    def get_queryset(self):
        """Filtra por vigencia, prioridad, público o texto."""
        qs = AvisoOficial.objects.select_related("carrera", "creado_por")
        if self.action != "list":
            return qs
        params = self.request.query_params
        estado = params.get("estado", "vigentes")
        hoy = timezone.localdate()
        if estado == "vigentes":
            qs = qs.filter(activo=True, desde__lte=hoy, hasta__gte=hoy)
        elif estado == "programados":
            qs = qs.filter(activo=True, desde__gt=hoy)
        elif estado == "inactivos":
            qs = qs.filter(Q(activo=False) | Q(hasta__lt=hoy))
        if publico := params.get("publico", "").strip():
            qs = qs.filter(publico=publico)
        if prioridad := params.get("prioridad", "").strip():
            qs = qs.filter(prioridad=prioridad)
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("titulo", texto) | busca_nombre("cuerpo", texto)
            )
        return qs

    def perform_create(self, serializer):
        """Registra quién publicó el aviso."""
        serializer.save(creado_por=self.request.user)


class PortadaView(APIView):
    """Avisos vigentes y eventos próximos (14 días) para Inicio del personal."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Incluye avisos para todos, personal y docentes (si aplica)."""
        hoy = timezone.localdate()
        en_14 = hoy + timedelta(days=14)
        es_docente = (
            request.user.permisos.grupos.filter(nombre__iexact="Docentes").exists()
            if hasattr(request.user, "permisos")
            else False
        )
        publicos = [Publico.TODOS, Publico.PERSONAL]
        if es_docente or request.user.is_staff:
            publicos.append(Publico.DOCENTES)
        avisos = AvisoOficial.objects.filter(
            activo=True, desde__lte=hoy, hasta__gte=hoy, publico__in=publicos
        ).order_by("prioridad", "-desde", "-id")[:5]
        eventos = EventoCalendario.objects.filter(
            fin__gte=hoy, inicio__lte=en_14, publico__in=publicos
        ).order_by("inicio", "id")[:5]
        return Response(
            {
                "avisos": AvisoOficialSerializer(avisos, many=True).data,
                "eventos": EventoSerializer(eventos, many=True).data,
            }
        )
