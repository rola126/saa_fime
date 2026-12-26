"""API de compras (prefijo ``/api/compras/``)."""

from django.db.models import Q
from django.http import HttpResponse
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from constancias.gestion import busca_nombre
from constancias.models import permisos_de
from pagos.models import Concepto, Tercero
from pagos.views import ConceptoViewSet

from . import services
from .hoja import generar_orden
from .models import Orden
from .serializers import (
    AutorizarSerializer,
    CancelarSerializer,
    NuevaOrdenSerializer,
    OrdenSerializer,
    ProveedorSerializer,
    RecibirSerializer,
)


class AutorizaCompras(IsAuthenticated):
    """El administrador o quien tiene permiso para autorizar compras."""

    message = "No tienes permiso para autorizar compras."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).autoriza_compras
        )


class ProductoViewSet(ConceptoViewSet):
    """Todo el catálogo: lo que se vende y lo que se compra."""

    queryset = Concepto.objects.all()


class ProveedorViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """A quién se le compra, y sus datos."""

    lookup_value_regex = r"\d+"
    serializer_class = ProveedorSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        """Los que coinciden con ``q``."""
        texto = self.request.query_params.get("q", "").strip()[:60]
        proveedores = Tercero.objects.filter(es_proveedor=True)
        return proveedores.filter(busca_nombre("nombre", texto))

    def perform_update(self, serializer):
        """Salen en la hoja: ya autorizada, no los cambia cualquiera."""
        autorizada = serializer.instance.ordenes.exclude(autorizada=None).exists()
        if autorizada and not permisos_de(self.request.user).autoriza_compras:
            msg = "Ya tiene órdenes autorizadas: sus datos los cambia quien autoriza."
            raise PermissionDenied(msg)
        serializer.save()


class OrdenViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Cualquiera del módulo la hace y la recibe; autorizarla lleva su permiso."""

    lookup_value_regex = r"\d+"
    serializer_class = OrdenSerializer

    def get_queryset(self):
        """Todas; en la lista, las que se buscan."""
        qs = Orden.objects.select_related(
            "proveedor", "creada_por", "autorizada_por", "recibida_por", "cancelada_por"
        ).prefetch_related("renglones")
        if self.action != "list":
            return qs
        params = self.request.query_params
        if situacion := Orden.SITUACIONES.get(params.get("estado")):
            qs = qs.filter(situacion)
        if texto := params.get("q", "").strip()[:60]:
            busca = busca_nombre("proveedor__nombre", texto) | Q(
                pk__in=Orden.objects.filter(busca_nombre("renglones__nombre", texto))
            )
            numero = texto.upper().removeprefix("OC-")
            if numero.isascii() and numero.isdigit():
                busca |= Q(pk=numero)
            qs = qs.filter(busca)
        return qs

    def _respuesta(self, pk, codigo=status.HTTP_200_OK) -> Response:
        """Como quedó."""
        orden = self.get_queryset().get(pk=pk)
        return Response(self.get_serializer(orden).data, status=codigo)

    def _entrada(self, clase) -> dict:
        entrada = clase(data=self.request.data)
        entrada.is_valid(raise_exception=True)
        return entrada.validated_data

    def create(self, request):
        """Queda por autorizar."""
        orden = services.guardar(request.user, **self._entrada(NuevaOrdenSerializer))
        return self._respuesta(orden.pk, status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        """La cambia completa, mientras no esté autorizada."""
        datos = self._entrada(NuevaOrdenSerializer)
        services.guardar(request.user, orden=self.get_object(), **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[AutorizaCompras])
    def autorizar(self, request, pk=None):
        """Desde aquí ya se le puede mandar al proveedor."""
        datos = self._entrada(AutorizarSerializer)
        services.autorizar(self.get_object(), request.user, datos["cambiada"])
        return self._respuesta(pk)

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        """Llegó lo que se pidió."""
        datos = self._entrada(RecibirSerializer)
        services.recibir(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """Lo ya autorizado solo lo cancela quien autoriza."""
        orden = self.get_object()
        if orden.autorizada and not permisos_de(request.user).autoriza_compras:
            raise PermissionDenied(AutorizaCompras.message)
        services.cancelar(orden, request.user, **self._entrada(CancelarSerializer))
        return self._respuesta(pk)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """La hoja para el proveedor; antes de autorizarla no vale."""
        orden = self.get_object()
        if orden.situacion not in ("autorizada", "recibida"):
            msg = "Solo se imprime una orden autorizada."
            return Response({"detail": msg}, status=status.HTTP_409_CONFLICT)
        respuesta = HttpResponse(generar_orden(orden), content_type="application/pdf")
        respuesta["Content-Disposition"] = f'inline; filename="{orden.folio}.pdf"'
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta
