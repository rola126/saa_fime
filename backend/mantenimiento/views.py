"""API de mantenimiento (prefijo ``/api/mantenimiento/``)."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from constancias import empleados, padron
from constancias.gestion import busca_nombre
from constancias.models import permisos_de

from . import excel, hojas, insumos, rutinas
from .models import Avance, Equipo, FotoFalla, Insumo, Movimiento, Rutina, Solicitud
from .serializers import (
    AtenderSerializer,
    BajaSerializer,
    ContarSerializer,
    EquipoDetalleSerializer,
    EquipoSerializer,
    HacerSerializer,
    InsumoDetalleSerializer,
    InsumoSerializer,
    MoverSerializer,
    RutinaDetalleSerializer,
    RutinaSerializer,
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


class _DeMantenimiento(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Lo que ve cada quien depende de si atiende o solo reporta."""

    def get_serializer_context(self) -> dict:
        """Si es de quienes atienden."""
        atiende = permisos_de(self.request.user).mantenimiento
        return {**super().get_serializer_context(), "atiende": atiende}


class SolicitudViewSet(_DeMantenimiento):
    """Cualquiera reporta y sigue lo suyo; quien atiende ve y mueve todo."""

    lookup_value_regex = r"\d+"

    def get_serializer_class(self):
        """La lista no carga el historial."""
        if self.action in ("retrieve", "atender"):
            return SolicitudDetalleSerializer
        return SolicitudSerializer

    def get_queryset(self):
        """Las que puede ver; las abiertas, urgentes y más viejas primero."""
        qs = Solicitud.objects.select_related(
            "reportada_por", "reportada_por_alumno", "equipo"
        ).prefetch_related("fotos")
        if not permisos_de(self.request.user).mantenimiento:
            qs = qs.filter(reportada_por=self.request.user)
        if self.action != "list":
            return qs.prefetch_related("avances__usuario")
        params = self.request.query_params
        if texto := params.get("q", "").strip():
            qs = qs.filter(
                Q(titulo__icontains=texto)
                | Q(equipo__nombre__icontains=texto)
                | Q(lugar__icontains=texto)
                | Q(responsable__icontains=texto)
            )
        limpieza = Q(categoria=Solicitud.Categoria.LIMPIEZA)
        if tipo := {"limpieza": limpieza, "fallas": ~limpieza}.get(params.get("tipo")):
            qs = qs.filter(tipo)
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
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, url_path=r"fotos/(?P<foto_id>\d+)")
    def foto(self, request, pk=None, foto_id=None):
        """Entrega una fotografía adjunta a una falla visible para quien pregunta."""
        solicitud = self.get_object()
        registro = get_object_or_404(FotoFalla, pk=foto_id, solicitud=solicitud)
        respuesta = HttpResponse(bytes(registro.imagen), content_type="image/jpeg")
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta


class EquipoViewSet(mixins.UpdateModelMixin, _DeMantenimiento):
    """Quien entra lo consulta para reportar una falla; quien atiende lo lleva."""

    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Consultar y bajar QR no necesita permiso aparte."""
        leer = self.action in ("list", "retrieve", "qr")
        return [IsAuthenticated() if leer else AtiendeMantenimiento()]

    def get_serializer_class(self):
        """La lista no carga las fallas de cada uno."""
        if self.action in ("list", "create"):
            return EquipoSerializer
        return EquipoDetalleSerializer

    def get_queryset(self):
        """Todo; en la lista, lo que se busca."""
        qs = Equipo.objects.con_fallas()
        if self.action != "list":
            return qs
        params = self.request.query_params
        estado = params.get("estado", "")
        qs = qs.filter(baja__isnull=estado != "baja")
        if estado in ("por_reparar", "sirve"):
            qs = qs.filter(por_reparar=estado == "por_reparar")
        if lugar := params.get("lugar", ""):
            qs = qs.filter(lugar=lugar)
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("nombre", texto)
                | busca_nombre("materias", texto)
                | busca_nombre("lugar", texto)
                | Q(numero__icontains=texto)
                | Q(marca__icontains=texto)
            )
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        """Si no sirve, de una vez queda reportado lo que tiene."""
        falla = serializer.validated_data.pop("falla", "")
        equipo = serializer.save()
        if falla:
            Solicitud.objects.create(
                titulo=falla,
                lugar=equipo.lugar,
                equipo=equipo,
                categoria=Solicitud.Categoria.LABORATORIO,
                reportada_por=self.request.user,
            )

    def perform_update(self, serializer):
        """Lo que falla se reporta aparte: aquí solo cambian sus datos."""
        serializer.validated_data.pop("falla", None)
        equipo = serializer.save()
        equipo.rutinas.update(lugar=equipo.lugar)

    @action(detail=False)
    def resumen(self, request):
        """Por taller: cuánto equipo hay, cuánto falta reparar y lo gastado."""
        talleres: dict[str, dict] = {}
        for e in Equipo.objects.con_fallas().filter(baja=None):
            suyo = talleres.setdefault(
                e.lugar, {"lugar": e.lugar, "total": 0, "por_reparar": 0, "gastado": 0}
            )
            suyo["total"] += 1
            suyo["por_reparar"] += e.por_reparar
            suyo["gastado"] += e.gastado or 0
        return Response(
            [{**t, "gastado": f"{t['gastado']:.2f}"} for t in talleres.values()]
        )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def baja(self, request, pk=None):
        """Ya no se usa; sus fallas abiertas se descartan con ese motivo."""
        entrada = BajaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        motivo = entrada.validated_data["motivo"]
        equipo = self.get_object()
        Equipo.objects.filter(pk=equipo.pk, baja=None).update(
            baja=timezone.now(), motivo_baja=motivo
        )
        descartada = Solicitud.Estado.DESCARTADA
        abiertas = equipo.fallas.select_for_update().filter(
            estado__in=Solicitud.ABIERTAS
        )
        for falla in abiertas:
            Avance.objects.create(
                solicitud=falla,
                estado=descartada,
                responsable=falla.responsable,
                nota=f"El equipo se dio de baja: {motivo}",
                usuario=request.user,
            )
        abiertas.update(estado=descartada)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def alta(self, request, pk=None):
        """Fue un error, o se vuelve a usar."""
        Equipo.objects.filter(pk=pk).update(baja=None, motivo_baja="")
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=False, methods=["get"])
    def machote(self, request):
        """Descarga el Excel vacío para cargar equipos."""
        respuesta = HttpResponse(
            excel.machote_equipos(),
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = 'attachment; filename="machote_equipos.xlsx"'
        return respuesta

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def importar(self, request):
        """Carga equipos desde un Excel."""
        subido = request.FILES.get("archivo")
        if subido is None or subido.size > padron.TAMANO_MAXIMO:
            msg = "Elige el machote lleno (máximo 5 MB)."
            raise serializers.ValidationError({"archivo": [msg]})
        try:
            return Response(excel.cargar_equipos(subido.read()))
        except empleados.MachoteInvalidoError as error:
            raise serializers.ValidationError({"archivo": error.errores}) from error

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        """Descarga el cartel imprimible con QR para reportar fallas del equipo."""
        equipo = self.get_object()
        url_portal = request.build_absolute_uri(f"{settings.DIRECCION_ALUMNOS}/alumnos")
        respuesta = HttpResponse(
            hojas.generar_qr_equipo(equipo, url_portal), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = (
            f'inline; filename="qr-equipo-{equipo.pk}.pdf"'
        )
        return respuesta


class RutinaViewSet(mixins.UpdateModelMixin, _DeMantenimiento):
    """Quien atiende las programa y las ve todas; los demás, las que les tocan."""

    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Hacer la suya o bajar su hoja no necesita permiso aparte."""
        suyo = self.action in ("list", "retrieve", "hacer", "hoja")
        return [IsAuthenticated() if suyo else AtiendeMantenimiento()]

    @action(detail=True, methods=["get"])
    def hoja(self, request, pk=None):
        """Descarga la hoja imprimible de revisión preventiva (TPM)."""
        rutina = self.get_object()
        respuesta = HttpResponse(
            hojas.generar_hoja_rutina(rutina), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = f'inline; filename="rutina-{rutina.pk}.pdf"'
        return respuesta

    def get_serializer_class(self):
        """La lista no carga el historial."""
        if self.action in ("list", "create"):
            return RutinaSerializer
        return RutinaDetalleSerializer

    def get_queryset(self):
        """Las que puede ver; primero lo más atrasado."""
        qs = Rutina.objects.select_related("equipo", "quien")
        if not permisos_de(self.request.user).mantenimiento:
            qs = qs.filter(quien=self.request.user)
        if self.action != "list":
            return qs
        params = self.request.query_params
        vigentes = Rutina.objects.vigentes()
        estado = params.get("estado", "")
        if estado == "pausadas":
            qs = qs.exclude(pk__in=vigentes)
        else:
            qs = qs.filter(pk__in=vigentes)
        if estado == "tocan":
            qs = qs.filter(toca__lte=timezone.localdate())
        if lugar := params.get("lugar", ""):
            qs = qs.filter(lugar=lugar)
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("titulo", texto)
                | busca_nombre("lugar", texto)
                | busca_nombre("equipo__nombre", texto)
                | busca_nombre("quien__first_name", texto)
                | busca_nombre("quien__last_name", texto)
                | Q(quien__username__icontains=texto)
            )
        return qs

    @action(detail=True, methods=["post"])
    def hacer(self, request, pk=None):
        """Quedó hecha: se programa la siguiente y se reporta lo que salió mal."""
        rutina = self.get_object()
        entrada = HacerSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nuevas = rutinas.hacer(rutina, request.user, **entrada.validated_data)
        datos = self.get_serializer(self.get_object()).data
        return Response({**datos, "reportadas": [f.folio for f in nuevas]})

    @action(detail=False)
    def resumen(self, request):
        """Por lugar: cuántas hay, cuántas van atrasadas y cuántas se hacen a tiempo."""
        return Response(rutinas.resumen())

    @action(detail=False, permission_classes=[IsAuthenticated])
    def receso(self, request):
        """Indica si hoy es día inhábil o vacaciones según el calendario interno."""
        from constancias.periodos import es_inhabil

        return Response({"inhabil": es_inhabil(timezone.localdate())})

    @action(detail=False)
    def personas(self, request):
        """A quiénes se les puede encargar: los que entran al módulo."""
        personas = [
            {"id": u.pk, "nombre": u.get_full_name() or u.get_username()}
            for u in get_user_model().objects.filter(is_active=True)
            if permisos_de(u).usa_mantenimiento
        ]
        return Response(sorted(personas, key=lambda p: p["nombre"].casefold()))


class InsumoViewSet(mixins.UpdateModelMixin, _DeMantenimiento):
    """Lo que hay en los almacenes; es de quien atiende mantenimiento."""

    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_classes = [AtiendeMantenimiento]

    def get_serializer_class(self):
        """La lista no carga los movimientos."""
        if self.action in ("list", "create"):
            return InsumoSerializer
        return InsumoDetalleSerializer

    def get_queryset(self):
        """Todos; en la lista, lo que se busca."""
        qs = Insumo.objects.con_existencias()
        if self.action != "list":
            return qs
        params = self.request.query_params
        if params.get("estado") == "por_pedir":
            qs = Insumo.objects.por_pedir()
        else:
            qs = qs.filter(activo=params.get("estado") != "sin_uso")
        if tipo := params.get("tipo", ""):
            qs = qs.filter(tipo=tipo)
        if almacen := params.get("almacen", ""):
            qs = self._del_almacen(qs, almacen)
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                busca_nombre("producto__nombre", texto)
                | Q(producto__numero__icontains=texto)
            )
        return qs

    @staticmethod
    def _del_almacen(qs, almacen):
        """Los que entran ahí, y los que alguna vez se llevaron."""
        otros = Movimiento.objects.filter(almacen=almacen).values("insumo")
        return qs.filter(Q(almacen=almacen) | Q(pk__in=otros))

    @transaction.atomic
    def perform_create(self, serializer):
        """Contesta ya con lo que hay."""
        serializer.instance = self.get_queryset().get(pk=serializer.save().pk)

    @action(detail=True, methods=["post"])
    def mover(self, request, pk=None):
        """Entró, salió, se cambió de almacén o se contó."""
        entrada = MoverSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        insumos.mover(self.get_object(), request.user, **entrada.validated_data)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=False, methods=["get", "post"])
    def inventario(self, request):
        """Lo que hay en un almacén según el sistema, y lo que se contó de verdad."""
        if request.method == "POST":
            entrada = ContarSerializer(data=request.data)
            entrada.is_valid(raise_exception=True)
            n = insumos.contar(request.user, **entrada.validated_data)
            almacen = entrada.validated_data["almacen"]
            return Response({"contados": n, "nombre": almacen})
        almacen = request.query_params.get("almacen", "")
        suyos = self._del_almacen(Insumo.objects.filter(activo=True), almacen)
        aqui = Sum("movimientos__cantidad", filter=Q(movimientos__almacen=almacen))
        lista = (
            suyos.annotate(aqui=aqui)
            .order_by("producto__nombre", "pk")
            .values_list("pk", "producto__nombre", "unidad", "aqui")
        )
        campos = ("id", "nombre", "unidad", "hay")
        return Response(
            [dict(zip(campos, [*i[:3], str(i[3] or 0)], strict=True)) for i in lista]
        )

    @action(detail=False)
    def resumen(self, request):
        """Los almacenes que hay y todo lo que conviene pedir."""
        almacenes = Insumo.objects.values_list("almacen", flat=True)
        otros = Movimiento.objects.values_list("almacen", flat=True)
        pedir = InsumoSerializer(
            Insumo.objects.por_pedir(), many=True, context=self.get_serializer_context()
        )
        return Response(
            {
                "almacenes": sorted({*almacenes, *otros}, key=str.casefold),
                "por_pedir": pedir.data,
            }
        )

    @action(detail=False, methods=["get"])
    def machote(self, request):
        """Descarga el Excel vacío para cargar insumos."""
        respuesta = HttpResponse(
            excel.machote_insumos(),
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = 'attachment; filename="machote_insumos.xlsx"'
        return respuesta

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def importar(self, request):
        """Carga insumos desde un Excel."""
        subido = request.FILES.get("archivo")
        if subido is None or subido.size > padron.TAMANO_MAXIMO:
            msg = "Elige el machote lleno (máximo 5 MB)."
            raise serializers.ValidationError({"archivo": [msg]})
        try:
            return Response(excel.cargar_insumos(subido.read(), request.user))
        except empleados.MachoteInvalidoError as error:
            raise serializers.ValidationError({"archivo": error.errores}) from error
