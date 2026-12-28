"""API de pagos (prefijo ``/api/pagos/``)."""

from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, Prefetch, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from acceso import segundo_paso
from acceso.bitacora import anotar
from acceso.modulos import encendidos, modulos_de
from acceso.views import CODIGO_MALO
from compras import conciliacion as lo_que_sale
from constancias.gestion import busca_nombre
from constancias.models import Alumno, Documento, normalizar_codigo, permisos_de
from constancias.padron import TAMANO_MAXIMO
from constancias.permissions import EsAdministrador
from constancias.serializers import PeriodoSerializer
from constancias.services import pdf_de
from privacidad import services as privacidad

from . import (
    adeudos,
    auditoria,
    banco,
    conciliacion,
    entradas_y_salidas,
    pagados,
    services,
)
from .ficha import SIN_CUENTA, cuenta_de_banco, cuenta_puesta, generar_ficha
from .models import (
    Concepto,
    CuentaDeBanco,
    Deposito,
    Ficha,
    FotoTicket,
    Pago,
    ReciboOficial,
    Tercero,
    perfil_de,
)
from .serializers import (
    AlumnoSerializer,
    AnularSerializer,
    ApartarSerializer,
    AvisoAlumnoSerializer,
    AvisoPublicoSerializer,
    AvisoSerializer,
    ConceptoSerializer,
    ConciliadoSerializer,
    ConciliarManualDepositoSerializer,
    ConciliarSerializer,
    ConfirmarSerializer,
    CuentaDeBancoSerializer,
    DevolverSerializer,
    DocumentoSerializer,
    EnlaceSerializer,
    EntregarSerializer,
    FichaSerializer,
    FotoSerializer,
    GuardarReciboSerializer,
    LoteSerializer,
    NuevaFichaSerializer,
    PagoHechoSerializer,
    RechazarSerializer,
    RegistrarDepositoManualSerializer,
    RevisionSerializer,
    TerceroSerializer,
    UnoDelLoteSerializer,
    captura_de,
)
from .views_adeudos import del_archivo, en_excel


class PonePrecios(IsAuthenticated):
    """El administrador, o el secretario administrativo con su permiso."""

    message = "No tienes permiso para cambiar los conceptos ni sus precios."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).pone_precios
        )


class ConfirmaPagos(IsAuthenticated):
    """El administrador o quien tiene permiso para validar pagos."""

    message = "No tienes permiso para validar pagos."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).confirma_pagos
        )


class VeCuentas(IsAuthenticated):
    """El administrador, o el secretario administrativo con su permiso."""

    message = "No tienes permiso para ver lo que entra y sale de la cuenta."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).ve_cuentas
        )


class ConciliaPagos(IsAuthenticated):
    """El administrador o quien coteja los pagos con el banco."""

    message = "No tienes permiso para conciliar pagos."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).concilia_pagos
        )


def _quien(ficha: Ficha) -> str:
    """Quién usó el código de esa ficha, para la bitácora."""
    return f"{ficha.tipo} {ficha.pagador.matricula}".strip()


def _anotar_pago(request, pago: Pago) -> None:
    """De los que se validan juntos, uno por uno: así cada ficha se encuentra."""
    detalle = f"clave: {pago.clave}; fecha: {pago.fecha}; monto: {pago.monto}"
    quien = request.user.get_username()
    anotar(quien, "Validó un pago", pago.ficha, detalle, request)


def _pdf_del_recibo(ficha: Ficha, forma: str) -> HttpResponse:
    """El PDF del recibo oficial de su pago vigente, o 404."""
    recibo = get_object_or_404(services.recibos_de(ficha), pdf__isnull=False)
    respuesta = HttpResponse(bytes(recibo.pdf), content_type="application/pdf")
    nombre = f"recibo-{ficha.referencia}.pdf"
    respuesta["Content-Disposition"] = f'{forma}; filename="{nombre}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


def _hoja(ficha: Ficha, request) -> HttpResponse:
    """La ficha en PDF, mientras se pueda pagar."""
    motivo = ""
    if ficha.situacion != "por_pagar":
        motivo = "Ya no se paga con ella: venció, está pagada o ya se avisó su pago."
    elif not cuenta_de_banco():
        motivo = SIN_CUENTA
    if motivo:
        return Response({"detail": motivo}, status=status.HTTP_409_CONFLICT)
    respuesta = HttpResponse(
        generar_ficha(
            ficha, request.build_absolute_uri(f"{settings.DIRECCION_ALUMNOS}/avisar")
        ),
        content_type="application/pdf",
    )
    nombre = f"ficha-{ficha.referencia}.pdf"
    respuesta["Content-Disposition"] = f'inline; filename="{nombre}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


class CuentaDeBancoView(APIView):
    """A qué cuenta pagan los alumnos: la ve y la cambia solo el administrador."""

    permission_classes = [EsAdministrador]

    def get(self, request):
        """La que vale hoy, si ya sirve para imprimir fichas, y quién la puso."""
        ultima = CuentaDeBanco.objects.select_related("puesta_por").first()
        return Response(
            {
                **cuenta_puesta(),
                "lista": cuenta_de_banco() is not None,
                "puesta": ultima and ultima.puesta,
                "puesta_por": ultima and ultima.puesta_por.get_username(),
            }
        )

    def post(self, request):
        """La cambia, con el código de su app: una sesión abierta no basta."""
        entrada = CuentaDeBancoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos, quien = entrada.validated_data, request.user.get_username()
        try:
            es_su_codigo = segundo_paso.comprobar(request.user, datos.pop("codigo"))
        except segundo_paso.DemasiadosCodigosError as error:
            raise Throttled(segundo_paso.VENTANA) from error
        if not es_su_codigo:
            accion = "Código equivocado al cambiar la cuenta de banco"
            anotar(quien, accion, request=request)
            raise ValidationError({"codigo": CODIGO_MALO})
        antes = CuentaDeBanco(**cuenta_puesta())
        nueva = CuentaDeBanco.objects.create(**datos, puesta_por=request.user)
        anotar(
            quien,
            "Cambió la cuenta de banco",
            detalle=f"Ahora: {nueva}. Antes: {antes if antes.clabe else 'ninguna'}",
            request=request,
        )
        return self.get(request)


class ConceptoViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Lo ven todos los del módulo; los precios los mueve quien tiene permiso."""

    queryset = Concepto.objects.exclude(clave=None)  # lo que solo se compra no va aquí
    serializer_class = ConceptoSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]
    quien_cambia = PonePrecios

    def get_permissions(self):
        """Leer el catálogo no necesita permiso aparte."""
        return [IsAuthenticated() if self.action == "list" else self.quien_cambia()]


class FichaViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Hacer fichas, buscarlas y validar que se pagaron."""

    lookup_value_regex = r"\d+"
    serializer_class = FichaSerializer

    def get_queryset(self):
        """Todas; en la lista, las que se buscan."""
        qs = Ficha.objects.select_related(
            "alumno", "tercero", "creada_por", "entregada_por", "documento__tipo"
        ).prefetch_related(
            "renglones__concepto",
            "pagos__confirmado_por",
            "pagos__anulado_por",
            "pagos__deposito__subido_por",
            "pagos__deposito__conciliado_por",
            # solo cuáles hay: los bytes se piden aparte
            Prefetch("fotos", FotoTicket.objects.defer("imagen")),
            Prefetch(
                "pagos__recibo",
                ReciboOficial.objects.defer("pdf")
                .annotate(con_pdf=Q(pdf__isnull=False))
                .select_related("guardado_por"),
            ),
        )
        if self.action != "list":
            return qs
        params = self.request.query_params
        if codigo := params.get("documento"):
            qs = qs.filter(documento__codigo=codigo)
        if tipo := params.get("tipo"):
            qs = qs.filter(tipo=tipo)
        if texto := params.get("q", "").strip()[:60]:
            junto = texto.replace(" ", "")
            depositos = Pago.objects.filter(clave__iexact=junto)
            recibos = ReciboOficial.objects.filter(folio__iexact=texto)
            qs = qs.filter(
                Q(referencia__contains=junto)
                | Q(alumno__matricula__icontains=texto)
                | busca_nombre("alumno__nombre", texto)
                | busca_nombre("tercero__nombre", texto)
                | Q(pk__in=depositos.values("ficha"))
                | Q(folio_ticket__iexact=junto)
                | Q(pk__in=recibos.values("pago__ficha"))
            )
        if params.get("estado") == "por_entregar":
            return qs.por_entregar()
        pagada = Exists(Pago.objects.filter(ficha=OuterRef("pk"), anulado=None))
        conciliada = Exists(Deposito.objects.filter(pago__ficha=OuterRef("pk")))
        con_recibo = Exists(
            ReciboOficial.objects.filter(pago__ficha=OuterRef("pk"), pago__anulado=None)
        )
        ahora = timezone.now()
        return {
            "por_pagar": qs.filter(~pagada, avisada=None, vence__gt=ahora),
            "por_aclarar": qs.filter(~pagada, avisada=None, vence__gt=ahora).exclude(
                objecion=""
            ),
            # Quien avisó primero, primero se atiende.
            "por_rastrear": qs.filter(~pagada, avisada__isnull=False).order_by(
                "avisada"
            ),
            "vencida": qs.filter(~pagada, avisada=None, vence__lte=ahora),
            "validada": qs.filter(pagada, ~conciliada),
            "conciliada": qs.filter(conciliada),
            "sin_recibo": qs.filter(pagada, ~con_recibo),
        }.get(params.get("estado"), qs)

    def _respuesta(self, pk, **extra) -> Response:
        """La ficha como quedó."""
        return Response(FichaSerializer(self.get_queryset().get(pk=pk)).data, **extra)

    @transaction.atomic
    def create(self, request):
        """La hace al precio del catálogo; con documento, ya enlazada o no se hace."""
        entrada = NuevaFichaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        codigo = datos.pop("documento", None)
        # Lo que ya se le hizo sí lo puede pagar.
        if "alumno" in datos and not codigo:
            adeudos.exigir_cuotas(datos["alumno"])
        ficha = services.crear_ficha(usuario=request.user, **datos)
        if codigo:
            posibles = services.documentos_para(ficha, request.user)
            elegido = posibles.filter(codigo=codigo).first()
            if elegido is None:
                msg = "Ese documento ya está pagado, cancelado o en otra ficha."
                raise ValidationError({"detail": msg})
            services.enlazar_documento(ficha, elegido)
        return self._respuesta(ficha.pk, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """La hoja para entregársela impresa."""
        return _hoja(self.get_object(), request)

    @action(detail=True, methods=["post"])
    def avisar(self, request, pk=None):
        """Anota que el alumno dice que ya transfirió; falta rastrearlo."""
        entrada = AvisoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.anotar_aviso(self.get_object(), **entrada.validated_data)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"])
    def fotos(self, request, pk=None):
        """Sube una cara del ticket."""
        entrada = FotoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.agregar_foto(self.get_object(), entrada.validated_data["foto"])
        return self._respuesta(pk, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get", "delete"], url_path=r"fotos/(?P<foto>\d+)")
    def foto(self, request, pk=None, foto=None):
        """La imagen de un ticket, o quitarla si se subió por error."""
        encontrada = get_object_or_404(FotoTicket, pk=foto, ficha=pk)
        if request.method == "DELETE":
            services.quitar_foto(encontrada)
            return self._respuesta(pk)
        respuesta = HttpResponse(bytes(encontrada.imagen), content_type="image/jpeg")
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta

    @action(detail=True, methods=["get", "post"])
    def documento(self, request, pk=None):
        """Cuáles se pueden entregar con esta ficha, o elegir uno."""
        ficha = self.get_object()
        posibles = services.documentos_para(ficha, request.user)
        if request.method == "GET":
            return Response(DocumentoSerializer(posibles, many=True).data)
        entrada = EnlaceSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        codigo = entrada.validated_data["documento"]
        elegido = get_object_or_404(posibles, codigo=codigo) if codigo else None
        services.enlazar_documento(ficha, elegido)
        return self._respuesta(pk)

    @action(detail=True, methods=["get"])
    def captura(self, request, pk=None):
        """Para abrir «Nuevo documento» con lo que ya pagó y falta hacerle."""
        ficha = self.get_object()
        if not ficha.alumno or not ficha.por_entregar:
            msg = "Con esta ficha ya no falta hacer ningún documento."
            return Response({"detail": msg}, status=status.HTTP_409_CONFLICT)
        return Response(captura_de(ficha))

    @action(detail=True, methods=["post"])
    def entregar(self, request, pk=None):
        """Anota que ya se le dio lo que pagó, si no se hizo en Trámites."""
        entrada = EntregarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.anotar_entrega(
            self.get_object(), request.user, **entrada.validated_data
        )
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[ConfirmaPagos])
    def confirmar(self, request, pk=None):
        """Valida que se pagó; si algo no cuadra, exige el motivo."""
        entrada = ConfirmarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        pago = services.confirmar_pago(
            self.get_object(), request.user, **entrada.validated_data
        )
        conciliacion.ligar(pago)
        return self._respuesta(pk)

    @action(detail=False, methods=["post"], permission_classes=[ConfirmaPagos])
    def varios(self, request):
        """Valida los que la persona ya comparó; el que no cuadra se queda igual."""
        lote = LoteSerializer(data=request.data)
        lote.is_valid(raise_exception=True)
        validadas, errores = [], {}
        for datos in lote.validated_data["pagos"]:
            uno = UnoDelLoteSerializer(data=datos)
            try:
                uno.is_valid(raise_exception=True)
                ficha = uno.validated_data.pop("ficha")
                pago = services.confirmar_pago(
                    ficha,
                    request.user,
                    monto=ficha.monto,
                    motivo="",
                    **uno.validated_data,
                )
            except ValidationError as error:
                errores[str(datos.get("ficha"))] = error.detail
                continue
            conciliacion.ligar(pago)
            _anotar_pago(request, pago)
            validadas.append(ficha.pk)
        return Response({"validadas": validadas, "errores": errores})

    @action(detail=False, permission_classes=[ConfirmaPagos])
    def machote(self, request):
        """El Excel de los que deben, para ponerles la fecha y el folio de su pago."""
        return en_excel(pagados.los_que_deben(), "machote_pagos.xlsx")

    @action(
        detail=False,
        methods=["post"],
        permission_classes=[ConfirmaPagos],
        parser_classes=[MultiPartParser],
    )
    def importar(self, request):
        """Valida a los que ya pagaron por fuera; si algo está mal, a ninguno."""
        pagos, ya_estaban = del_archivo(request, pagados.importar)
        for pago in pagos:
            _anotar_pago(request, pago)
        return Response({"nuevos": len(pagos), "ya_estaban": ya_estaban})

    @action(detail=True, methods=["post"], permission_classes=[ConfirmaPagos])
    def rechazar(self, request, pk=None):
        """No acepta el aviso del alumno y le dice por qué."""
        entrada = RechazarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.rechazar_aviso(self.get_object(), **entrada.validated_data)
        return self._respuesta(pk)

    @action(detail=True, methods=["post"], permission_classes=[ConfirmaPagos])
    def anular(self, request, pk=None):
        """Deshace una validación equivocada; el registro se conserva."""
        entrada = AnularSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.anular_pago(self.get_object(), request.user, **entrada.validated_data)
        return self._respuesta(pk)

    @action(
        detail=True,
        methods=["post", "delete"],
        permission_classes=[ConfirmaPagos],
        parser_classes=[MultiPartParser],
    )
    def recibo(self, request, pk=None):
        """Guarda el recibo oficial del pago, o lo quita si era de otro."""
        ficha = self.get_object()
        if request.method == "DELETE":
            services.recibos_de(ficha).delete()
        else:
            entrada = GuardarReciboSerializer(data=request.data)
            entrada.is_valid(raise_exception=True)
            services.guardar_recibo(ficha, request.user, **entrada.validated_data)
        return self._respuesta(pk)

    @action(detail=True, methods=["get"], url_path="recibo/pdf")
    def recibo_pdf(self, request, pk=None):
        """El PDF del recibo oficial."""
        return _pdf_del_recibo(self.get_object(), "inline")


class AlumnoView(APIView):
    """El alumno de una matrícula, para no hacerle la ficha a otro."""

    def get(self, request, matricula):
        """Su matrícula, su nombre y cómo se le cobra según el padrón."""
        alumno = get_object_or_404(Alumno, matricula=matricula)
        return Response({**AlumnoSerializer(alumno).data, "tipo": perfil_de(alumno)})


class TercerosView(APIView):
    """Los clientes ya registrados, para no repetirlos."""

    def get(self, request):
        """Las primeras que coinciden con ``q``."""
        texto = request.query_params.get("q", "").strip()[:60]
        encontrados = Tercero.objects.filter(busca_nombre("nombre", texto))[:10]
        return Response(TerceroSerializer(encontrados, many=True).data)


class HistorialView(APIView):
    """Todo lo que ha pagado un alumno o un tercero, sin lo anulado."""

    def get(self, request, matricula=None, tercero=None):
        """Lo validado con ficha y, aparte, lo marcado a mano en Trámites."""
        if tercero:
            alumno = Alumno(nombre=get_object_or_404(Tercero, pk=tercero).nombre)
            pagos = Pago.objects.filter(ficha__tercero=tercero, anulado=None)
        else:
            alumno = get_object_or_404(Alumno, matricula=matricula)
            pagos = Pago.objects.filter(ficha__alumno=alumno, anulado=None)
        total = pagos.aggregate(
            validado=Sum("monto", default=0),
            conciliado=Sum("monto", filter=Q(deposito__isnull=False), default=0),
        )
        permisos = permisos_de(request.user)
        a_mano = Documento.objects.none()
        # Con las mismas reglas que allá.
        if alumno.pk and "tramites" in modulos_de(permisos):
            a_mano = permisos.filtrar(
                Documento.objects.filter(
                    alumno=alumno, cancelado=False, estado_pago=Documento.Pago.PAGADO
                ),
                request.user,
            ).exclude(ficha__in=pagos.values("ficha"))
        return Response(
            {
                "alumno": AlumnoSerializer(alumno).data,
                "total": f"{total['validado']:.2f}",
                "conciliado": f"{total['conciliado']:.2f}",
                "pagos": PagoHechoSerializer(
                    pagos.select_related("ficha", "recibo")
                    .prefetch_related("ficha__renglones__concepto")
                    .defer("recibo__pdf")
                    .annotate(conciliado=Q(deposito__isnull=False))
                    .order_by("-fecha", "-id"),
                    many=True,
                ).data,
                "a_mano": DocumentoSerializer(
                    a_mano.select_related("tipo").order_by("-fecha"), many=True
                ).data,
            }
        )


class EntradasYSalidasView(APIView):
    """Qué entró y qué salió de la cuenta, y qué no cuadra. Solo se consulta."""

    permission_classes = [VeCuentas]

    def get(self, request):
        """Lo del periodo; lo que no cuadra, de cualquier fecha."""
        entrada = PeriodoSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        compras = "compras" in encendidos()
        datos = entradas_y_salidas.estado(**entrada.validated_data, compras=compras)
        return Response(datos)


class CorteView(APIView):
    """Cuánto se cobró en un periodo; es de quien valida o concilia los pagos."""

    permission_classes = [ConfirmaPagos | ConciliaPagos]

    def get(self, request):
        """Por concepto, y por mes con sus días."""
        entrada = PeriodoSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        return Response(services.corte(**entrada.validated_data))


class AuditoriaZipView(APIView):
    """Descarga el paquete ZIP de evidencias e índice Excel de un periodo."""

    permission_classes = [ConfirmaPagos | ConciliaPagos | VeCuentas]

    def get(self, request):
        """Incluye egresos si Compras está encendido y el usuario los puede ver."""
        entrada = PeriodoSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        hoy = timezone.localdate()
        desde = entrada.validated_data.get("desde") or hoy.replace(day=1)
        hasta = entrada.validated_data.get("hasta") or hoy
        permisos = permisos_de(request.user)
        incluir_compras = "compras" in encendidos() and (
            request.user.is_staff
            or permisos.concilia_pagos
            or permisos.ve_cuentas
            or permisos.maneja_compras
            or permisos.autoriza_compras
        )
        url_aviso = request.build_absolute_uri(f"{settings.DIRECCION_ALUMNOS}/avisar")
        contenido = auditoria.generar_carpeta(
            desde, hasta, incluir_compras=incluir_compras, url_aviso=url_aviso
        )
        respuesta = HttpResponse(contenido, content_type="application/zip")
        nombre = f"auditoria-{desde}-{hasta}.zip"
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta


class ConciliacionView(APIView):
    """Qué pagos ya están en la cuenta del banco, y cuáles solo se validaron."""

    permission_classes = [ConciliaPagos]
    parser_classes = [MultiPartParser]

    def get(self, request):
        """Cómo va un periodo: qué falta por conciliar y de quién podría ser."""
        entrada = PeriodoSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        return Response(conciliacion.estado(**entrada.validated_data))

    def post(self, request):
        """Sube los movimientos que se bajaron del banco."""
        subido = request.FILES.get("archivo")
        if subido is None or subido.size > TAMANO_MAXIMO:
            msg = "Elige el archivo del banco (máximo 5 MB)."
            raise ValidationError({"archivo": [msg]})
        try:
            entraron, salieron, sin_fecha = banco.leer(subido.read())
        except banco.ArchivoInvalidoError as error:
            raise ValidationError({"archivo": [str(error)]}) from error
        de = (subido.name, request.user)
        with transaction.atomic():
            depositos = conciliacion.cargar(entraron, *de)
            salidas = lo_que_sale.cargar(salieron, *de)
        dias = [m.fecha for m in entraron + salieron]
        return Response(
            {
                "nuevos": depositos,
                "salidas": salidas,
                "repetidos": len(dias) - depositos - salidas,
                "desde": min(dias),
                "hasta": max(dias),
                "sin_fecha": sin_fecha[:10],
            }
        )


class DepositoViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Los depósitos ya conciliados; y conciliar uno, o deshacerlo."""

    permission_classes = [ConciliaPagos]
    serializer_class = ConciliadoSerializer
    lookup_value_regex = r"\d+"

    def get_queryset(self):
        """Todos; en la lista, los conciliados de ese periodo."""
        qs = Deposito.objects.select_related(
            "pago__ficha__alumno", "pago__ficha__tercero", "conciliado_por"
        )
        if self.action != "list":
            return qs
        entrada = PeriodoSerializer(data=self.request.query_params)
        entrada.is_valid(raise_exception=True)
        return qs.filter(conciliacion.en(**entrada.validated_data)).exclude(
            conciliado=None
        )

    def create(self, request):
        """Registra manualmente un depósito del banco para conciliarlo después."""
        entrada = RegistrarDepositoManualSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        deposito = conciliacion.registrar_manual(request.user, **entrada.validated_data)
        return Response(
            self.get_serializer(deposito).data, status=status.HTTP_201_CREATED
        )

    def destroy(self, request, pk=None):
        """Elimina un depósito capturado a mano si todavía no está conciliado."""
        conciliacion.eliminar_manual(self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"], url_path="conciliar-manual")
    def conciliar_manual(self, request):
        """Concilia directamente un pago ya validado sin archivo previo del banco."""
        entrada = ConciliarManualDepositoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        deposito = conciliacion.conciliar_manual(
            entrada.validated_data["ficha"],
            request.user,
            fecha=entrada.validated_data.get("fecha"),
            descripcion=entrada.validated_data.get("descripcion", ""),
        )
        return Response(
            self.get_serializer(deposito).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def conciliar(self, request, pk=None):
        """Con la ficha que paga o, si no tiene ficha, con lo que fue."""
        entrada = ConciliarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        conciliacion.conciliar(
            self.get_object(), request.user, **entrada.validated_data
        )
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def apartar(self, request, pk=None):
        """Ya se buscó y no se sabe de quién es, o hay que devolverlo."""
        entrada = ApartarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        conciliacion.apartar(self.get_object(), **entrada.validated_data)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        """Ya se regresó: con la salida del banco que lo comprueba."""
        entrada = DevolverSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        conciliacion.devolver(self.get_object(), request.user, **entrada.validated_data)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def deshacer(self, request, pk=None):
        """Se concilió con quien no era; la validación de su ficha no cambia."""
        deposito = self.get_object()
        if conciliacion.deshacer(deposito):
            return Response({"id": deposito.pk, "eliminado": True})
        return Response(self.get_serializer(self.get_object()).data)


class AvisoView(APIView):
    """Sin cuenta: con el código de su ficha, el alumno avisa que pagó y ve cómo va.

    El código no se puede adivinar y aquí nada se da por pagado.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def _ficha(self, codigo) -> Ficha:
        """La de ese código, si el módulo está encendido."""
        fichas = (
            Ficha.objects.all() if "pagos" in encendidos() else Ficha.objects.none()
        )
        return get_object_or_404(fichas, codigo=normalizar_codigo(codigo))

    def get(self, request, codigo):
        """Qué paga y en qué va."""
        return Response(AvisoPublicoSerializer(self._ficha(codigo)).data)

    def post(self, request, codigo):
        """Avisa que fue por SPEI, o manda su ticket."""
        ficha = self._ficha(codigo)
        entrada = AvisoAlumnoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        services.avisar_alumno(ficha, **datos)
        privacidad.enterar(ficha=ficha)
        # Sin sesión, la bitácora no lo anota sola.
        anotar(
            _quien(ficha),
            "Avisó que ya pagó",
            ficha.referencia,
            f"{'con ticket' if 'fotos' in datos else 'por SPEI'} {datos['folio']}",
            request,
        )
        return self.get(request, codigo)


class AvisoRevisionView(AvisoView):
    """Con el mismo enlace, quien paga revisa lo que otra persona le cargó."""

    http_method_names = ["post"]

    def post(self, request, codigo):
        """Está bien, o qué está mal."""
        ficha = self._ficha(codigo)
        entrada = RevisionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        objecion = entrada.validated_data["objecion"]
        services.revisar_ficha(ficha, objecion)
        privacidad.enterar(ficha=ficha)
        accion = "Dijo que su ficha está mal" if objecion else "Validó su ficha"
        anotar(_quien(ficha), accion, ficha.referencia, objecion, request)
        return self.get(request, codigo)


class AvisoFichaView(AvisoView):
    """Con el mismo enlace, descarga su ficha para pagar."""

    http_method_names = ["get"]

    def get(self, request, codigo):
        """La misma hoja que se entrega impresa."""
        return _hoja(self._ficha(codigo), request)


class AvisoDocumentoView(AvisoView):
    """Con el mismo código, el alumno descarga su documento ya pagado."""

    http_method_names = ["get"]

    def get(self, request, codigo):
        """El PDF que se emitió, siempre el mismo."""
        ficha = self._ficha(codigo)
        documento = ficha.descargable
        if documento is None:
            msg = "Tu documento todavía no está listo."
            return Response({"detail": msg}, status=status.HTTP_409_CONFLICT)
        anotar(
            _quien(ficha),
            "Descargó su documento",
            documento,
            request=request,
        )
        respuesta = HttpResponse(pdf_de(documento), content_type="application/pdf")
        nombre = documento.archivo_pdf
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta


class AvisoReciboView(AvisoView):
    """Con el mismo código, el alumno descarga su recibo oficial."""

    http_method_names = ["get"]

    def get(self, request, codigo):
        """El PDF que se hizo en el sistema de la Universidad."""
        ficha = self._ficha(codigo)
        respuesta = _pdf_del_recibo(ficha, "attachment")
        anotar(
            _quien(ficha),
            "Descargó su recibo oficial",
            ficha.referencia,
            request=request,
        )
        return respuesta
