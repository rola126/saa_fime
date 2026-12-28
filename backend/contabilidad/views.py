"""Vistas, permisos y exportaciones del módulo Contabilidad de la FIME."""

import contextlib
import re
from datetime import date

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from compras.models import Orden, Salida
from constancias.gestion import busca_nombre
from constancias.models import permisos_de
from pagos.models import Concepto

from .excel import contabilidad_en_excel
from .models import (
    CentroCosto,
    CierreMensual,
    ClasificacionConcepto,
    ClasificacionOrden,
    GastoDirecto,
    Rubro,
)
from .pdf import estado_financiero_pdf
from .serializers import (
    CentroCostoSerializer,
    CerrarMesSerializer,
    CierreMensualSerializer,
    ClasificarConceptoSerializer,
    ClasificarOrdenSerializer,
    ComprobantePdfSerializer,
    ConciliarManualGastoSerializer,
    ConciliarSalidaSerializer,
    GastoDirectoSerializer,
    MotivoContableSerializer,
    RubroSerializer,
)
from .services import (
    actualizar_gasto,
    anular_gasto,
    autorizar_gasto,
    cerrar_mes,
    conciliar_con_salida,
    conciliar_manual,
    crear_gasto,
    desconciliar_salida,
    reabrir_mes,
    reporte_contable,
    resumen_modulo,
)


def _maneja(usuario) -> bool:
    return bool(usuario.is_staff or permisos_de(usuario).maneja_contabilidad)


def _autoriza(usuario) -> bool:
    return bool(usuario.is_staff or permisos_de(usuario).autoriza_contabilidad)


def _numero_gd(texto: str) -> int | None:
    coincide = re.fullmatch(r"GD-?0*(\d+)", texto.upper().strip())
    return int(coincide[1]) if coincide else None


def _rango_fechas(params) -> tuple[date, date]:
    hoy = timezone.localdate()
    desde_raw = params.get("desde", "").strip()
    hasta_raw = params.get("hasta", "").strip()
    try:
        desde = date.fromisoformat(desde_raw) if desde_raw else hoy.replace(day=1)
        hasta = date.fromisoformat(hasta_raw) if hasta_raw else hoy
    except ValueError as err:
        raise serializers.ValidationError(
            {"detail": "Usa fechas con formato AAAA-MM-DD."}
        ) from err
    if hasta < desde:
        raise serializers.ValidationError(
            {"detail": "La fecha final no puede ser anterior a la inicial."}
        )
    return desde, hasta


class ManejaContabilidad(BasePermission):
    """Permite operar catálogos, gastos directos, clasificaciones y cierres."""

    message = "No tienes permiso para operar Contabilidad."

    def has_permission(self, request, view):
        """Administrador o permiso ``maneja_contabilidad``."""
        return bool(request.user.is_authenticated and _maneja(request.user))


class AutorizaContabilidad(BasePermission):
    """Permite autorizar gastos directos y reabrir meses cerrados."""

    message = "No tienes permiso para autorizar en Contabilidad."

    def has_permission(self, request, view):
        """Administrador o permiso ``autoriza_contabilidad``."""
        return bool(request.user.is_authenticated and _autoriza(request.user))


class ManejaOAutorizaContabilidad(BasePermission):
    """Permite descargas completas en Excel."""

    message = "No tienes permiso para exportar información contable."

    def has_permission(self, request, view):
        """Administrador, ``maneja_contabilidad`` o ``autoriza_contabilidad``."""
        return bool(
            request.user.is_authenticated
            and (_maneja(request.user) or _autoriza(request.user))
        )


class RubroViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Catálogo de rubros contables de ingreso y egreso."""

    serializer_class = RubroSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Solo quien opera contabilidad crea o edita rubros."""
        if self.action in ("create", "update", "partial_update"):
            return [IsAuthenticated(), ManejaContabilidad()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Filtra por tipo y activos si se solicita."""
        qs = Rubro.objects.all()
        if tipo := self.request.query_params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if self.request.query_params.get("activo") == "1":
            qs = qs.filter(activo=True)
        return qs


class CentroCostoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Catálogo de centros de costo por área o dependencia."""

    serializer_class = CentroCostoSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Solo quien opera contabilidad crea o edita centros."""
        if self.action in ("create", "update", "partial_update"):
            return [IsAuthenticated(), ManejaContabilidad()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Filtra por activos si se solicita."""
        qs = CentroCosto.objects.all()
        if self.request.query_params.get("activo") == "1":
            qs = qs.filter(activo=True)
        return qs


class GastoDirectoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Gastos directos fuera de compras (comisiones bancarias, servicios, viáticos)."""

    serializer_class = GastoDirectoSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Aplica permisos según la acción solicitada."""
        if self.action in (
            "create",
            "update",
            "partial_update",
            "conciliar_salida",
            "conciliar_manual",
            "desconciliar_salida",
        ):
            return [IsAuthenticated(), ManejaContabilidad()]
        if self.action == "aprobar":
            return [IsAuthenticated(), AutorizaContabilidad()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Evita leer bytes del PDF y aplica filtros de búsqueda."""
        qs = GastoDirecto.objects.sin_comprobante().select_related(
            "rubro",
            "centro",
            "salida",
            "creado_por",
            "autorizado_por",
            "anulado_por",
        )
        params = self.request.query_params
        if estado := params.get("estado", "").strip():
            qs = qs.filter(estado=estado)
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if (rubro := params.get("rubro", "").strip()) and rubro.isdigit():
            qs = qs.filter(rubro_id=rubro)
        if (centro := params.get("centro", "").strip()) and centro.isdigit():
            qs = qs.filter(centro_id=centro)
        if params.get("sin_conciliar") == "1":
            qs = qs.filter(estado=GastoDirecto.Estado.AUTORIZADO, salida__isnull=True)
        if desde := params.get("desde", "").strip():
            with contextlib.suppress(ValueError):
                qs = qs.filter(fecha__gte=date.fromisoformat(desde))
        if hasta := params.get("hasta", "").strip():
            with contextlib.suppress(ValueError):
                qs = qs.filter(fecha__lte=date.fromisoformat(hasta))
        if q := params.get("q", "").strip()[:80]:
            filtro = (
                busca_nombre("descripcion", q)
                | busca_nombre("beneficiario", q)
                | Q(folio_fiscal__icontains=q)
                | Q(folio_factura__icontains=q)
                | busca_nombre("rubro__nombre", q)
            )
            if (num := _numero_gd(q)) is not None:
                filtro |= Q(pk=num)
            qs = qs.filter(filtro)
        return qs

    def _refrescar(self, pk: int) -> dict:
        obj = self.get_queryset().get(pk=pk)
        return self.get_serializer(obj).data

    def create(self, request, *args, **kwargs):
        """Registra un gasto directo (comisiones o admin quedan autorizados)."""
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        gasto = crear_gasto(ser.validated_data, request.user)
        return Response(self._refrescar(gasto.pk), status=201)

    def partial_update(self, request, *args, **kwargs):
        """Edita un gasto directo mientras su mes siga abierto."""
        gasto = self.get_object()
        ser = self.get_serializer(gasto, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        actualizado = actualizar_gasto(gasto, ser.validated_data)
        return Response(self._refrescar(actualizado.pk))

    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        """Autoriza un gasto pendiente con separación de funciones."""
        gasto = autorizar_gasto(self.get_object(), request.user)
        return Response(self._refrescar(gasto.pk))

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        """Autoriza anulación (o contabilidad si sigue pendiente)."""
        gasto = self.get_object()
        if not _autoriza(request.user) and not (
            _maneja(request.user) and gasto.estado == GastoDirecto.Estado.PENDIENTE
        ):
            raise PermissionDenied("No tienes permiso para anular este gasto.")
        ser = MotivoContableSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        anulado = anular_gasto(gasto, request.user, ser.validated_data["motivo"])
        return Response(self._refrescar(anulado.pk))

    @action(detail=True, methods=["post"], url_path="conciliar-salida")
    def conciliar_salida(self, request, pk=None):
        """Liga el gasto autorizado con una salida bancaria sin conciliar."""
        ser = ConciliarSalidaSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        gasto = conciliar_con_salida(
            self.get_object(), ser.validated_data["salida"], request.user
        )
        return Response(self._refrescar(gasto.pk))

    @action(detail=True, methods=["post"], url_path="conciliar-manual")
    def conciliar_manual(self, request, pk=None):
        """Concilia manualmente un gasto autorizado sin archivo del banco."""
        ser = ConciliarManualGastoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        gasto = conciliar_manual(
            self.get_object(),
            fecha=ser.validated_data.get("fecha"),
            descripcion=ser.validated_data.get("descripcion", ""),
            usuario=request.user,
        )
        return Response(self._refrescar(gasto.pk))

    @action(detail=True, methods=["post"], url_path="desconciliar-salida")
    def desconciliar_salida(self, request, pk=None):
        """Libera la salida bancaria ligada al gasto directo."""
        gasto = desconciliar_salida(self.get_object())
        return Response(self._refrescar(gasto.pk))

    @action(
        detail=True,
        methods=["get", "post", "delete"],
        parser_classes=[MultiPartParser],
    )
    def comprobante(self, request, pk=None):
        """Descarga, sube o quita el comprobante PDF del gasto directo."""
        gasto = get_object_or_404(GastoDirecto, pk=pk)
        if request.method == "GET":
            if not gasto.comprobante_pdf:
                return Response(
                    {"detail": "Este gasto no tiene comprobante PDF."}, status=404
                )
            nombre = gasto.comprobante_nombre or f"{gasto.folio.lower()}.pdf"
            resp = HttpResponse(
                bytes(gasto.comprobante_pdf), content_type="application/pdf"
            )
            resp["Content-Disposition"] = f'inline; filename="{nombre}"'
            resp["Cache-Control"] = "private, no-store"
            return resp
        if not _maneja(request.user):
            raise PermissionDenied("No tienes permiso para modificar comprobantes.")
        if request.method == "DELETE":
            gasto.comprobante_pdf = None
            gasto.comprobante_nombre = ""
            gasto.save(update_fields=["comprobante_pdf", "comprobante_nombre"])
            return Response(self._refrescar(gasto.pk))
        ser = ComprobantePdfSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        contenido, nombre = ser.validated_data["archivo"]
        gasto.comprobante_pdf = contenido
        gasto.comprobante_nombre = nombre
        gasto.save(update_fields=["comprobante_pdf", "comprobante_nombre"])
        return Response(self._refrescar(gasto.pk))


class ResumenContabilidadView(APIView):
    """Indicadores del mes actual para Inicio y cabecera."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve ingresos, egresos, resultado, pendientes y sin clasificar."""
        return Response(resumen_modulo())


class EstadoFinancieroView(APIView):
    """Estado de ingresos, egresos por rubro y centro de costo en un periodo."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Consulta consolidada para el periodo ``desde``..``hasta``."""
        desde, hasta = _rango_fechas(request.query_params)
        return Response(reporte_contable(desde, hasta))


class EstadoFinancieroPdfView(APIView):
    """Descarga el estado financiero en PDF membretado sin caché."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Genera PDF del periodo solicitado."""
        desde, hasta = _rango_fechas(request.query_params)
        datos = reporte_contable(desde, hasta)
        contenido = estado_financiero_pdf(desde, hasta, datos)
        resp = HttpResponse(contenido, content_type="application/pdf")
        resp["Content-Disposition"] = (
            f'inline; filename="estado-financiero-{desde}-{hasta}.pdf"'
        )
        resp["Cache-Control"] = "private, no-store"
        return resp


class EstadoFinancieroExcelView(APIView):
    """Exporta libro Excel de contabilidad (solo opera o autoriza)."""

    permission_classes = [IsAuthenticated, ManejaOAutorizaContabilidad]

    def get(self, request):
        """Genera Excel de 4 hojas del periodo solicitado."""
        desde, hasta = _rango_fechas(request.query_params)
        datos = reporte_contable(desde, hasta)
        gastos = (
            GastoDirecto.objects.sin_comprobante()
            .filter(fecha__range=(desde, hasta))
            .select_related("rubro", "centro")
            .order_by("-fecha", "-id")
        )
        return contabilidad_en_excel(desde, hasta, datos, gastos)


class SalidasLibresView(APIView):
    """Salidas bancarias sin conciliar (para ligar comisiones y gastos directos)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Lista salidas libres, opcionalmente filtradas por monto exacto."""
        qs = Salida.objects.filter(conciliado=None, devuelve=None).order_by(
            "-fecha", "-id"
        )
        if monto := request.query_params.get("monto", "").strip():
            qs = qs.filter(monto=monto)
        return Response(
            [
                {
                    "id": s.pk,
                    "fecha": s.fecha.isoformat(),
                    "monto": f"{s.monto:.2f}",
                    "descripcion": s.descripcion,
                }
                for s in qs[:100]
            ]
        )


class ClasificacionView(APIView):
    """Lista conceptos de venta y órdenes autorizadas con su rubro asignado."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve conceptos, órdenes recientes y sus clasificaciones actuales."""
        conceptos = (
            Concepto.objects.filter(activo=True)
            .select_related("clasificacion_contable__rubro")
            .order_by("nombre")
        )
        ordenes = (
            Orden.objects.filter(cancelada=None, autorizada__isnull=False)
            .select_related(
                "proveedor",
                "clasificacion_contable__rubro",
                "clasificacion_contable__centro",
            )
            .prefetch_related("renglones")
            .order_by("-id")[:200]
        )
        return Response(
            {
                "conceptos": [
                    {
                        "id": c.pk,
                        "nombre": c.nombre,
                        "clave": c.clave,
                        "rubro": (
                            c.clasificacion_contable.rubro_id
                            if hasattr(c, "clasificacion_contable")
                            else None
                        ),
                        "rubro_codigo": (
                            c.clasificacion_contable.rubro.codigo
                            if hasattr(c, "clasificacion_contable")
                            else ""
                        ),
                        "rubro_nombre": (
                            c.clasificacion_contable.rubro.nombre
                            if hasattr(c, "clasificacion_contable")
                            else ""
                        ),
                    }
                    for c in conceptos
                ],
                "ordenes": [
                    {
                        "id": o.pk,
                        "folio": o.folio,
                        "proveedor": o.proveedor.nombre,
                        "total": f"{o.total:.2f}",
                        "creada": o.creada.date().isoformat(),
                        "rubro": (
                            o.clasificacion_contable.rubro_id
                            if hasattr(o, "clasificacion_contable")
                            else None
                        ),
                        "rubro_codigo": (
                            o.clasificacion_contable.rubro.codigo
                            if hasattr(o, "clasificacion_contable")
                            else ""
                        ),
                        "centro": (
                            o.clasificacion_contable.centro_id
                            if hasattr(o, "clasificacion_contable")
                            else None
                        ),
                        "centro_clave": (
                            o.clasificacion_contable.centro.clave
                            if hasattr(o, "clasificacion_contable")
                            and o.clasificacion_contable.centro
                            else ""
                        ),
                    }
                    for o in ordenes
                ],
            }
        )


class ClasificarConceptoView(APIView):
    """Asigna o cambia el rubro contable de un concepto de Pagos."""

    permission_classes = [IsAuthenticated, ManejaContabilidad]

    def post(self, request):
        """Crea o actualiza ``ClasificacionConcepto``."""
        ser = ClasificarConceptoSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        clasif, _ = ClasificacionConcepto.objects.update_or_create(
            concepto=ser.validated_data["concepto"],
            defaults={
                "rubro": ser.validated_data["rubro"],
                "actualizado_por": request.user,
            },
        )
        return Response(
            {
                "concepto": clasif.concepto_id,
                "rubro": clasif.rubro_id,
                "rubro_codigo": clasif.rubro.codigo,
                "rubro_nombre": clasif.rubro.nombre,
            }
        )


class ClasificarOrdenView(APIView):
    """Asigna o cambia el rubro y centro de costo de una orden de compra."""

    permission_classes = [IsAuthenticated, ManejaContabilidad]

    def post(self, request):
        """Crea o actualiza ``ClasificacionOrden``."""
        ser = ClasificarOrdenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        clasif, _ = ClasificacionOrden.objects.update_or_create(
            orden=ser.validated_data["orden"],
            defaults={
                "rubro": ser.validated_data["rubro"],
                "centro": ser.validated_data.get("centro"),
                "notas": ser.validated_data.get("notas", ""),
                "actualizado_por": request.user,
            },
        )
        return Response(
            {
                "orden": clasif.orden_id,
                "rubro": clasif.rubro_id,
                "rubro_codigo": clasif.rubro.codigo,
                "centro": clasif.centro_id,
                "centro_clave": clasif.centro.clave if clasif.centro else "",
            }
        )


class CierreMensualViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Historial de cierres mensuales y acciones de cerrar / reabrir."""

    queryset = CierreMensual.objects.select_related("cerrado_por", "reabierto_por")
    serializer_class = CierreMensualSerializer
    pagination_class = None

    def get_permissions(self):
        """Operar cierra; autorizar reabre."""
        if self.action == "cerrar":
            return [IsAuthenticated(), ManejaContabilidad()]
        if self.action == "reabrir":
            return [IsAuthenticated(), AutorizaContabilidad()]
        return [IsAuthenticated()]

    @action(detail=False, methods=["post"])
    def cerrar(self, request):
        """Cierra un mes guardando su instantánea numérica."""
        ser = CerrarMesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cierre = cerrar_mes(
            ser.validated_data["anio"],
            ser.validated_data["mes"],
            request.user,
            ser.validated_data["notas"],
        )
        return Response(self.get_serializer(cierre).data, status=201)

    @action(detail=True, methods=["post"])
    def reabrir(self, request, pk=None):
        """Reabre un mes cerrado con motivo obligatorio."""
        ser = MotivoContableSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cierre = reabrir_mes(
            self.get_object(), request.user, ser.validated_data["motivo"]
        )
        return Response(self.get_serializer(cierre).data)
