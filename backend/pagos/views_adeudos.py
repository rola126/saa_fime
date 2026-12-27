"""API de lo que deben los alumnos: ``cuentas/`` (cada quien) y ``adeudos/``."""

import io

from django.db.models import Prefetch, Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

from constancias import empleados
from constancias.gestion import busca_nombre
from constancias.models import Alumno, permisos_de
from constancias.padron import TAMANO_MAXIMO
from constancias.periodos import texto_de
from constancias.reportes import _agregar, _encabezado

from . import adeudos
from .models import Adeudo
from .serializers import (
    AdeudoSerializer,
    CobroSerializer,
    CuentaSerializer,
    ElegidosSerializer,
    NuevoAdeudoSerializer,
    RechazarSerializer,
)

EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class CargaAdeudos(IsAuthenticated):
    """Todos los del módulo ven quién debe; lo cambia quien tiene permiso."""

    message = "No tienes permiso para cargar ni cancelar adeudos."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return super().has_permission(request, view) and (
            request.method in SAFE_METHODS or permisos_de(request.user).carga_adeudos
        )


def _excel(contenido: bytes, nombre: str) -> HttpResponse:
    respuesta = HttpResponse(contenido, content_type=EXCEL)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


class CuentaViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """La cuenta de cada alumno: qué debe, qué pagó y si ya se revisó lo de antes."""

    permission_classes = [CargaAdeudos]
    serializer_class = CuentaSerializer
    lookup_field = "matricula"
    lookup_value_regex = "[^/]+"

    def get_queryset(self):
        """En la lista, los que se buscan; los adeudos que se dicen, sin pagar."""
        qs = (
            adeudos.cuentas()
            .prefetch_related(
                Prefetch(
                    "adeudos",
                    Adeudo.objects.por_cobrar().select_related("concepto"),
                    to_attr="por_cobrar",
                )
            )
            .order_by("nombre", "pk")
        )
        if self.action not in {"list", "excel"}:
            return qs
        params = self.request.query_params
        if texto := params.get("q", "").strip()[:60]:
            es = Q(matricula__icontains=texto) | busca_nombre("nombre", texto)
            qs = qs.filter(es)
        return adeudos.filtrar(qs, params.get("estado", ""), params.get("cobro", ""))

    def retrieve(self, request, matricula=None):
        """Con todo lo que se le ha cargado, de lo más nuevo a lo más viejo."""
        alumno = self.get_object()
        suyos = (
            alumno.adeudos.select_related("concepto", "cargado_por", "cancelado_por")
            .prefetch_related("renglones__ficha__pagos")
            .order_by("-semestre", "-id")
        )
        revisada = getattr(alumno, "cuenta_revisada", None)
        return Response(
            {
                **self.get_serializer(alumno).data,
                "adeudos": AdeudoSerializer(suyos, many=True).data,
                "revisada": revisada
                and {"fecha": revisada.revisada, "por": str(revisada.revisada_por)},
            }
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def ficha(self, request, matricula=None):
        """La ficha de lo que se elige; la hace quien haga fichas."""
        entrada = ElegidosSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        ficha = adeudos.hacer_ficha(
            self.get_object(), entrada.validated_data["adeudos"], request.user
        )
        datos = {"id": ficha.pk, "referencia": ficha.referencia}
        return Response(datos, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post", "delete"])
    def revisado(self, request, matricula=None):
        """Ya está cargado todo lo que debía de antes; o todavía no."""
        alumno = Alumno.objects.filter(pk=self.get_object().pk)
        if request.method == "POST":
            adeudos.revisar(request.user, alumno)
        else:
            adeudos.CuentaRevisada.objects.filter(alumno__in=alumno).delete()
        return self.retrieve(request, matricula)

    @action(detail=False, methods=["post"], url_path="revisar-a-todos")
    def revisar_a_todos(self, request):
        """Ya se cargó a todos los que debían: los demás activos no deben de antes."""
        activos = Alumno.objects.filter(estado=Alumno.Estado.ACTIVO)
        return Response({"revisados": adeudos.revisar(request.user, activos)})

    @action(detail=False)
    def excel(self, request):
        """La misma lista, completa."""
        libro = Workbook()
        hoja = libro.active
        hoja.title = "Adeudos"
        titulos = ("Matrícula", "Nombre", "Carrera", "Semestre", "Debe", "De qué")
        _encabezado(hoja, 1, titulos)
        for a in self.get_queryset():
            datos = (a.matricula, a.nombre, a.carrera, a.semestre, a.debe or 0)
            _agregar(hoja, (*datos, "; ".join(map(str, a.por_cobrar))))
        for columna, ancho in zip("ABCDEF", (14, 42, 36, 11, 12, 90), strict=True):
            hoja.column_dimensions[columna].width = ancho
        hoja.freeze_panes = "A2"
        salida = io.BytesIO()
        libro.save(salida)
        return _excel(salida.getvalue(), f"adeudos_{timezone.localdate()}.xlsx")


class AdeudoViewSet(viewsets.GenericViewSet):
    """Cargar lo que se debe: a uno, a todos o desde Excel; y cancelarlo."""

    permission_classes = [CargaAdeudos]
    queryset = Adeudo.objects.all()
    lookup_value_regex = r"\d+"

    def create(self, request):
        """A un alumno."""
        entrada = NuevoAdeudoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        adeudo = adeudos.cargar(request.user, **entrada.validated_data)
        datos = AdeudoSerializer(adeudo).data
        return Response(datos, status=status.HTTP_201_CREATED)

    @action(detail=False)
    def resumen(self, request):
        """Cuánto nos deben y cómo va cada cobro; y los semestres para elegir."""
        semestres = [{"clave": s, "texto": texto_de(s)} for s in adeudos.semestres()]
        cobros = adeudos.resumen()
        return Response(
            {**cobros, "semestres": semestres, "por_cargar": adeudos.por_cargar()}
        )

    @action(detail=False, methods=["get", "post"], url_path="a-todos")
    def a_todos(self, request):
        """A cuántos activos les falta ese cobro; con POST, se les carga."""
        entrada = CobroSerializer(data=request.data or request.query_params)
        entrada.is_valid(raise_exception=True)
        cobro = entrada.validated_data
        nuevos = (
            adeudos.cargar_a_todos(request.user, **cobro)
            if request.method == "POST"
            else adeudos.faltan_de_cargar(**cobro).count()
        )
        return Response({"nombre": str(Adeudo(**cobro)), "nuevos": nuevos})

    @action(detail=False)
    def machote(self, request):
        """El Excel vacío para llenar."""
        return _excel(
            empleados.machote("Adeudos", adeudos.COLUMNAS), "machote_adeudos.xlsx"
        )

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def importar(self, request):
        """Un adeudo por renglón."""
        archivo = request.FILES.get("archivo")
        if archivo is None or archivo.size > TAMANO_MAXIMO:
            msg = "Elige el archivo de Excel (máximo 5 MB)."
            raise ValidationError({"archivo": [msg]})
        try:
            return Response(adeudos.importar(request.user, archivo.read()))
        except empleados.MachoteInvalidoError as error:
            raise ValidationError({"archivo": error.errores}) from error

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """No lo debía o quedó exento, y por qué."""
        entrada = RechazarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        adeudos.cancelar(self.get_object(), request.user, **entrada.validated_data)
        return Response(AdeudoSerializer(self.get_object()).data)
