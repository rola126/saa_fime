"""API de compras (prefijo ``/api/compras/``)."""

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from constancias.gestion import busca_nombre
from constancias.models import permisos_de
from constancias.permissions import EsAdministrador
from constancias.serializers import PeriodoSerializer
from pagos.conciliacion import en
from pagos.models import Concepto, Tercero
from pagos.views import ConceptoViewSet, ConciliaPagos

from . import conciliacion, services
from .hoja import generar_orden
from .models import (
    Complemento,
    Egreso,
    Factura,
    Foto,
    Orden,
    Renglon,
    Requerido,
    Requisicion,
    Salida,
)
from .serializers import (
    AnularSerializer,
    AutorizarSerializer,
    CancelarSerializer,
    ComplementarSerializer,
    CompradoSerializer,
    ConciliarManualSalidaSerializer,
    ConciliarSerializer,
    FacturarSerializer,
    NuevaOrdenSerializer,
    OrdenSerializer,
    PagarSerializer,
    PedirSerializer,
    ProveedorSerializer,
    RecibirLoPedidoSerializer,
    RecibirSerializer,
    RegistrarSalidaManualSerializer,
    RequisicionSerializer,
    SalidaSerializer,
    VerificarSerializer,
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


def _maneja(usuario) -> bool:
    """Ve las órdenes y lo que piden todos: quien compra o quien autoriza."""
    permisos = permisos_de(usuario)
    return permisos.maneja_compras or permisos.autoriza_compras


class ManejaCompras(IsAuthenticated):
    """Las órdenes y los proveedores no son de quien solo pide."""

    message = "No tienes permiso para manejar las compras."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return super().has_permission(request, view) and _maneja(request.user)


class PagaCompras(IsAuthenticated):
    """Quien autoriza no paga, si no tiene también el permiso de comprar."""

    message = "No tienes permiso para registrar pagos a proveedores."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).maneja_compras
        )


def _archivo(contenido: bytes, nombre: str) -> HttpResponse:
    """Se abre en el navegador y no queda guardado en el camino."""
    es_pdf = contenido.startswith(b"%PDF-")
    tipo, extension = ("application/pdf", "pdf") if es_pdf else ("image/jpeg", "jpg")
    respuesta = HttpResponse(contenido, content_type=tipo)
    respuesta["Content-Disposition"] = f'inline; filename="{nombre}.{extension}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


def _xml(contenido, nombre: str) -> HttpResponse:
    """Siempre se baja: abierto en el navegador, uno ajeno podría traer programas."""
    respuesta = HttpResponse(bytes(contenido), content_type="application/xml")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}.xml"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


class _AccionesDeCompra(viewsets.GenericViewSet):
    """Lo que comparten las solicitudes y las órdenes: leer lo mandado y contestar."""

    lookup_value_regex = r"\d+"

    def _respuesta(self, pk, codigo=status.HTTP_200_OK) -> Response:
        """Como quedó."""
        fila = self.get_queryset().get(pk=pk)
        return Response(self.get_serializer(fila).data, status=codigo)

    def _entrada(self, clase) -> dict:
        entrada = clase(data=self.request.data)
        entrada.is_valid(raise_exception=True)
        return entrada.validated_data


def _ultimas_compras(por: str, **de) -> Response:
    """La última vez que se compró, una por cada ``por``."""
    comprado = Renglon.objects.filter(orden__cancelada=None, **de)
    ultimas = comprado.order_by(por, "-id").distinct(por)
    datos = ultimas.select_related("orden__proveedor")
    return Response(CompradoSerializer(datos, many=True).data)


class ProductoViewSet(ConceptoViewSet):
    """Todo el catálogo: lo que se vende y lo que se compra."""

    queryset = Concepto.objects.all()
    quien_cambia = EsAdministrador  # poner precios no da el resto del catálogo

    @action(detail=True, methods=["get"])
    def proveedores(self, request, pk=None):
        """A quién se le ha comprado, con qué número de ellos y a cuánto."""
        return _ultimas_compras("orden__proveedor_id", producto=self.get_object())


class ProveedorViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """A quién se le compra, y sus datos."""

    permission_classes = [ManejaCompras]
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

    @action(detail=True, methods=["get"])
    def productos(self, request, pk=None):
        """Lo que ya se le ha comprado, con su número y su último costo."""
        return _ultimas_compras("producto_id", orden__proveedor=self.get_object())


class RequisicionViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, _AccionesDeCompra
):
    """Cualquiera del módulo pide y sigue lo suyo; quien compra ve lo de todos."""

    serializer_class = RequisicionSerializer

    def get_queryset(self):
        """Las que puede ver; en la lista, las que se buscan."""
        qs = Requisicion.objects.select_related("creada_por").prefetch_related(
            "renglones__descarto",
            "renglones__comprados__recibidos",
            "renglones__comprados__orden__proveedor",
            "renglones__comprados__orden__recepciones",
        )
        if not _maneja(self.request.user):
            qs = qs.filter(creada_por=self.request.user)
        if self.action != "list":
            return qs
        params = self.request.query_params
        qs = qs.en(params.get("estado", ""))
        if texto := params.get("q", "").strip()[:60]:
            renglones = Requerido.objects.filter(busca_nombre("nombre", texto))
            busca = busca_nombre("motivo", texto) | Q(
                pk__in=renglones.values("requisicion")
            )
            busca |= Q(creada_por__username__icontains=texto)
            numero = texto.upper().removeprefix("SC-")
            if numero.isascii() and numero.isdigit():
                busca |= Q(pk=numero)
            qs = qs.filter(busca)
        return qs

    def create(self, request):
        """Queda a nombre de quien la pide."""
        datos = self._entrada(RequisicionSerializer)
        requisicion = services.solicitar(request.user, **datos)
        return self._respuesta(requisicion.pk, status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def descartar(self, request, pk=None):
        """Lo que falta ya no se compra: lo dice quien lo pidió o quien compra."""
        datos = self._entrada(CancelarSerializer)
        services.descartar(self.get_object(), request.user, datos["motivo"])
        return self._respuesta(pk)

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        """Quien lo pidió confirma lo que llegó, sin tener que ver la orden."""
        ordenes = Orden.objects.filter(
            renglones__requerido__requisicion=self.get_object()
        ).distinct()
        datos = self._entrada(RecibirLoPedidoSerializer)
        orden = get_object_or_404(ordenes, pk=datos.pop("orden"))
        services.recibir(orden, request.user, **datos)
        return self._respuesta(pk)


class OrdenViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, _AccionesDeCompra):
    """Es de quien compra; autorizarla lleva su propio permiso."""

    permission_classes = [ManejaCompras]
    serializer_class = OrdenSerializer

    def get_queryset(self):
        """Todas; en la lista, las que se buscan."""
        qs = Orden.objects.select_related(
            "proveedor",
            "creada_por",
            "cambiada_por",
            "autorizada_por",
            "pedida_por",
            "cancelada_por",
        ).prefetch_related(
            "renglones__recibidos",
            "renglones__requerido__requisicion__creada_por",
            "recepciones__recibio",
            "recepciones__recibidos__renglon",
            "recepciones__fotos",
            "facturas__guardada_por",
            "facturas__verificada_por",
            "facturas__anulado_por",
            "facturas__pagos__pagado_por",
            "facturas__pagos__anulado_por",
            "facturas__pagos__salida",
            "pagos__pagado_por",
            "pagos__anulado_por",
            "pagos__salida",
        )
        if self.action != "list":
            return qs
        params = self.request.query_params
        qs = qs.en(params.get("estado", ""))
        if texto := params.get("q", "").strip()[:60]:
            renglones = Renglon.objects.filter(
                busca_nombre("nombre", texto)
                | Q(numero__icontains=texto)
                | Q(numero_proveedor__icontains=texto)
            )
            busca = busca_nombre("proveedor__nombre", texto) | Q(
                pk__in=renglones.values("orden")
            )
            busca |= Q(pedido_proveedor__icontains=texto)
            facturas = Factura.objects.filter(folio__icontains=texto)
            busca |= Q(pk__in=facturas.values("orden"))
            numero = texto.upper().removeprefix("OC-")
            if numero.isascii() and numero.isdigit():
                busca |= Q(pk=numero)
            qs = qs.filter(busca)
        return qs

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
    def pedir(self, request, pk=None):
        """Ya se le mandó al proveedor."""
        datos = self._entrada(PedirSerializer)
        services.pedir(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        """Confirma una entrega, completa o en partes."""
        datos = self._entrada(RecibirSerializer)
        services.recibir(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[AutorizaCompras])
    def deshacer(self, request, pk=None):
        """Quita la última entrega, si se anotó mal."""
        services.deshacer(self.get_object())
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
        if not orden.autorizada or orden.cancelada:
            msg = "Solo se imprime una orden autorizada."
            return Response({"detail": msg}, status=status.HTTP_409_CONFLICT)
        return _archivo(generar_orden(orden), orden.folio)

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser])
    def facturar(self, request, pk=None):
        """Guarda la factura que mandó el proveedor."""
        datos = self._entrada(FacturarSerializer)
        services.facturar(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[PagaCompras],
        parser_classes=[MultiPartParser],
    )
    def verificar(self, request, pk=None):
        """Guarda el comprobante de vigencia de una de sus facturas."""
        datos = self._entrada(VerificarSerializer)
        services.verificar(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[PagaCompras],
        parser_classes=[MultiPartParser],
    )
    def pagar(self, request, pk=None):
        """Anota un pago, con su comprobante; su factura puede llegar después."""
        datos = self._entrada(PagarSerializer)
        services.pagar(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[PagaCompras],
        parser_classes=[MultiPartParser],
    )
    def complementar(self, request, pk=None):
        """Guarda el complemento de pago que mandó el proveedor."""
        datos = self._entrada(ComplementarSerializer)
        services.complementar(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[PagaCompras])
    def anular_factura(self, request, pk=None):
        """La factura no iba ahí; queda anulada con su motivo."""
        datos = self._entrada(AnularSerializer)
        services.anular_factura(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[PagaCompras])
    def anular_pago(self, request, pk=None):
        """El pago se anotó mal; queda anulado con su motivo."""
        datos = self._entrada(AnularSerializer)
        services.anular_pago(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["get"], url_path=r"fotos/(?P<foto>\d+)")
    def foto(self, request, pk=None, foto=None):
        """De que el servicio se hizo, o de cómo llegó."""
        encontrada = get_object_or_404(Foto, pk=foto, recepcion__orden=pk)
        return _archivo(bytes(encontrada.archivo), f"foto-{foto}")

    @action(detail=True, methods=["get"], url_path=r"facturas/(?P<factura>\d+)")
    def factura(self, request, pk=None, factura=None):
        """El archivo de una factura."""
        encontrada = get_object_or_404(Factura, pk=factura, orden=pk)
        return _archivo(bytes(encontrada.archivo), f"factura-{factura}")

    @action(detail=True, methods=["get"], url_path=r"facturas/(?P<factura>\d+)/xml")
    def xml(self, request, pk=None, factura=None):
        """El XML de una factura."""
        con_xml = Factura.objects.exclude(xml=None)
        encontrada = get_object_or_404(con_xml, pk=factura, orden=pk)
        return _xml(encontrada.xml, f"factura-{factura}")

    @action(
        detail=True, methods=["get"], url_path=r"facturas/(?P<factura>\d+)/vigencia"
    )
    def vigencia(self, request, pk=None, factura=None):
        """Su comprobante de vigencia."""
        verificadas = Factura.objects.exclude(vigencia=None)
        encontrada = get_object_or_404(verificadas, pk=factura, orden=pk)
        return _archivo(bytes(encontrada.vigencia), f"vigencia-{factura}")

    @action(detail=True, methods=["get"], url_path=r"pagos/(?P<pago>\d+)")
    def comprobante(self, request, pk=None, pago=None):
        """El comprobante de un pago."""
        encontrado = get_object_or_404(Egreso, pk=pago, orden=pk)
        return _archivo(bytes(encontrado.archivo), f"pago-{pago}")

    def _complemento(self, orden, pago) -> Complemento:
        pagos = Egreso.objects.filter(pk=pago, orden=orden)
        return get_object_or_404(Complemento, pagos__in=pagos)

    @action(detail=True, methods=["get"], url_path=r"pagos/(?P<pago>\d+)/complemento")
    def complemento(self, request, pk=None, pago=None):
        """El complemento de ese pago."""
        archivo = self._complemento(pk, pago).archivo
        return _archivo(bytes(archivo), f"complemento-{pago}")

    @action(
        detail=True, methods=["get"], url_path=r"pagos/(?P<pago>\d+)/complemento/xml"
    )
    def complemento_xml(self, request, pk=None, pago=None):
        """Su XML."""
        return _xml(self._complemento(pk, pago).xml, f"complemento-{pago}")


class SalidaViewSet(mixins.ListModelMixin, _AccionesDeCompra):
    """Lo que salió de la cuenta y el pago al que corresponde; es de quien concilia."""

    permission_classes = [ConciliaPagos]
    serializer_class = SalidaSerializer

    def _periodo(self) -> dict:
        entrada = PeriodoSerializer(data=self.request.query_params)
        entrada.is_valid(raise_exception=True)
        return entrada.validated_data

    def get_queryset(self):
        """Todas; en la lista, las conciliadas de ese periodo."""
        qs = Salida.objects.select_related(
            "conciliado_por", "devuelve", "gasto_directo"
        )
        qs = qs.prefetch_related("pagos__orden__proveedor", "pagos__factura")
        if self.action != "list":
            return qs
        return qs.filter(en(**self._periodo())).exclude(conciliado=None)

    def create(self, request):
        """Registra manualmente una salida del banco para conciliarla después."""
        datos = self._entrada(RegistrarSalidaManualSerializer)
        salida = conciliacion.registrar_manual(request.user, **datos)
        return self._respuesta(salida.pk, status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        """Elimina una salida capturada a mano si todavía no está conciliada."""
        conciliacion.eliminar_manual(self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False)
    def estado(self, request):
        """Cómo va un periodo: qué pagos no tienen factura y cuáles no han salido."""
        return Response(conciliacion.estado(**self._periodo()))

    @action(detail=False, methods=["post"], url_path="conciliar-manual")
    def conciliar_manual(self, request):
        """Concilia directamente un pago registrado en Compras sin subir archivo."""
        datos = self._entrada(ConciliarManualSalidaSerializer)
        salida = conciliacion.conciliar_manual(
            datos["pago"],
            request.user,
            fecha=datos.get("fecha"),
            descripcion=datos.get("descripcion", ""),
        )
        return self._respuesta(salida.pk, status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def conciliar(self, request, pk=None):
        """Con el pago que se registró en Compras."""
        datos = self._entrada(ConciliarSerializer)
        conciliacion.conciliar(self.get_object(), request.user, **datos)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"])
    def deshacer(self, request, pk=None):
        """No era ese; el pago sigue registrado en su orden."""
        salida = self.get_object()
        if conciliacion.deshacer(salida):
            return Response({"id": salida.pk, "eliminado": True})
        return self._respuesta(pk)
