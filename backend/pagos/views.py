"""API de pagos (prefijo ``/api/pagos/``)."""

from django.db.models import Exists, OuterRef, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.gestion import busca_nombre
from constancias.models import Alumno, permisos_de
from constancias.permissions import EsAdministrador

from . import services
from .ficha import cuenta_configurada, generar_ficha
from .models import Concepto, Ficha, Pago
from .serializers import (
    AlumnoSerializer,
    AnularSerializer,
    AvisoSerializer,
    ConceptoSerializer,
    ConfirmarSerializer,
    FichaSerializer,
    NuevaFichaSerializer,
)


class ConfirmaPagos(IsAuthenticated):
    """El administrador o quien tiene permiso para confirmar pagos."""

    message = "No tienes permiso para confirmar pagos."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).confirma_pagos
        )


class ConceptoViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Lo ven todos los del módulo; los precios los mueve el administrador."""

    queryset = Concepto.objects.all()
    serializer_class = ConceptoSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Leer el catálogo no necesita permiso aparte."""
        return [IsAuthenticated() if self.action == "list" else EsAdministrador()]


class FichaViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Hacer fichas, buscarlas y confirmar que se pagaron."""

    lookup_value_regex = r"\d+"
    serializer_class = FichaSerializer

    def get_queryset(self):
        """Todas; en la lista, las que se buscan."""
        qs = Ficha.objects.select_related(
            "alumno", "concepto", "creada_por"
        ).prefetch_related("pagos__confirmado_por", "pagos__anulado_por")
        if self.action != "list":
            return qs
        params = self.request.query_params
        if texto := params.get("q", "").strip()[:60]:
            junto = texto.replace(" ", "")
            depositos = Pago.objects.filter(clave__iexact=junto)
            qs = qs.filter(
                Q(referencia__contains=junto)
                | Q(alumno__matricula__icontains=texto)
                | busca_nombre("alumno__nombre", texto)
                | Q(pk__in=depositos.values("ficha"))
            )
        pagada = Exists(Pago.objects.filter(ficha=OuterRef("pk"), anulado=None))
        ahora = timezone.now()
        return {
            "por_pagar": qs.filter(~pagada, avisada=None, vence__gt=ahora),
            "por_rastrear": qs.filter(~pagada, avisada__isnull=False),
            "vencida": qs.filter(~pagada, avisada=None, vence__lte=ahora),
            "pagada": qs.filter(pagada),
        }.get(params.get("estado"), qs)

    def _respuesta(self, pk, **extra) -> Response:
        """La ficha como quedó."""
        return Response(FichaSerializer(self.get_queryset().get(pk=pk)).data, **extra)

    def create(self, request):
        """La hace al precio del catálogo."""
        entrada = NuevaFichaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        ficha = services.crear_ficha(
            datos["matricula"], datos["concepto"], request.user
        )
        return self._respuesta(ficha.pk, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """La hoja para el alumno, mientras se pueda pagar."""
        ficha = self.get_object()
        motivo = ""
        if ficha.situacion != "por_pagar":
            motivo = "Ya no se imprime: venció, está pagada o el alumno avisó que pagó."
        elif not cuenta_configurada():
            motivo = "Faltan los datos de la cuenta de banco. Avísale al administrador."
        if motivo:
            return Response({"detail": motivo}, status=status.HTTP_409_CONFLICT)
        respuesta = HttpResponse(generar_ficha(ficha), content_type="application/pdf")
        nombre = f"ficha-{ficha.referencia}.pdf"
        respuesta["Content-Disposition"] = f'inline; filename="{nombre}"'
        return respuesta

    @action(detail=True, methods=["post"])
    def avisar(self, request, pk=None):
        """Anota que el alumno dice que ya transfirió; falta rastrearlo."""
        entrada = AvisoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.anotar_aviso(self.get_object(), **entrada.validated_data)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[ConfirmaPagos])
    def confirmar(self, request, pk=None):
        """La da por pagada; si algo no cuadra, exige el motivo."""
        entrada = ConfirmarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.confirmar_pago(
            self.get_object(), request.user, **entrada.validated_data
        )
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[ConfirmaPagos])
    def anular(self, request, pk=None):
        """Deshace una confirmación equivocada; el registro se conserva."""
        entrada = AnularSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.anular_pago(self.get_object(), request.user, **entrada.validated_data)
        return self._respuesta(pk)


class AlumnoView(APIView):
    """El alumno de una matrícula, para no hacerle la ficha a otro."""

    def get(self, request, matricula):
        """Solo su matrícula y su nombre."""
        alumno = get_object_or_404(Alumno, matricula=matricula)
        return Response(AlumnoSerializer(alumno).data)
