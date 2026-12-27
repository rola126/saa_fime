"""API de lo que deben los alumnos: ``cuentas/`` (cada quien) y ``adeudos/``."""

import io

from django.conf import settings
from django.db import transaction
from django.db.models import Prefetch, Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

from acceso.bitacora import anotar
from constancias import empleados
from constancias.gestion import busca_nombre
from constancias.models import Alumno, permisos_de
from constancias.padron import TAMANO_MAXIMO
from constancias.pdf import texto_de
from constancias.permissions import EsAdministrador
from constancias.reportes import _agregar, _encabezado

from . import adeudos, estado_de_cuenta
from .ficha import SIN_CUENTA, cuenta_configurada
from .models import Adeudo
from .papelitos import hojas_de_fichas
from .serializers import (
    AdeudoSerializer,
    AVariosSerializer,
    CobroSerializer,
    CuentaSerializer,
    DeshacerSerializer,
    ElegidosSerializer,
    FichasSerializer,
    MatriculasSerializer,
    NuevoAdeudoSerializer,
    PlazoSerializer,
    QuitarSerializer,
    RechazarSerializer,
)

ALUMNO = {"Matrícula": 14, "Nombre": 42, "Carrera": 36}  # columna y su ancho
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class CargaAdeudos(IsAuthenticated):
    """Todos los del módulo ven quién debe; lo cambia quien tiene permiso."""

    message = "No tienes permiso para cargar ni quitar adeudos."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return super().has_permission(request, view) and (
            request.method in SAFE_METHODS or permisos_de(request.user).carga_adeudos
        )


class PonePlazo(IsAuthenticated):
    """El secretario administrativo, o quien tenga su permiso."""

    message = "El plazo para pagar la cuota lo pone el secretario administrativo."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).pone_plazo
        )


def en_excel(contenido: bytes, nombre: str) -> HttpResponse:
    """Para descargarlo."""
    respuesta = HttpResponse(contenido, content_type=EXCEL)
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


def del_archivo(request, importar):
    """Lo que da ``importar`` con el Excel que se subió, o qué filas están mal."""
    archivo = request.FILES.get("archivo")
    if archivo is None or archivo.size > TAMANO_MAXIMO:
        msg = "Elige el archivo de Excel (máximo 5 MB)."
        raise ValidationError({"archivo": [msg]})
    try:
        return importar(request.user, archivo.read())
    except empleados.MachoteInvalidoError as error:
        raise ValidationError({"archivo": error.errores}) from error


def _lista(nombre: str, titulos: dict[str, int], filas) -> HttpResponse:
    """Una hoja de Excel con esas columnas (título y ancho) y esos renglones."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = nombre
    _encabezado(hoja, 1, tuple(titulos))
    for fila in filas:
        _agregar(hoja, fila)
    for numero, ancho in enumerate(titulos.values(), start=1):
        hoja.column_dimensions[get_column_letter(numero)].width = ancho
    hoja.freeze_panes = "A2"
    salida = io.BytesIO()
    libro.save(salida)
    archivo = f"{nombre.lower()}_{timezone.localdate()}.xlsx"
    return en_excel(salida.getvalue(), archivo)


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
        if carrera := params.get("carrera", ""):
            qs = qs.filter(carrera=carrera)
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
            self.get_object(), usuario=request.user, **entrada.validated_data
        )
        datos = {"id": ficha.pk, "referencia": ficha.referencia}
        return Response(datos, status=status.HTTP_201_CREATED)

    @action(detail=True)
    def pdf(self, request, matricula=None):
        """Su estado de cuenta: lo que debe y lo que ha pagado."""
        return estado_de_cuenta.en_pdf(self.get_object())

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
        titulos = {**ALUMNO, "Semestre": 11, "Debe": 12, "De qué": 90}
        filas = (
            (a.matricula, a.nombre, a.carrera, a.semestre, a.debe or 0,
             "; ".join(map(str, a.por_cobrar)))
            for a in self.get_queryset()
        )  # fmt: skip
        return _lista("Adeudos", titulos, filas)

    @action(detail=False)
    def cuotas(self, request):
        """El histórico: un renglón por alumno y una columna por ciclo."""
        semestres, alumnos = adeudos.cuotas_por_ciclo()
        titulos = {**ALUMNO, "Estado": 12, **{texto_de(s): 26 for s in semestres}}
        filas = (
            (a.matricula, a.nombre, a.carrera, a.get_estado_display(),
             *(suyas.get(s, "") for s in semestres))
            for a, suyas in alumnos
        )  # fmt: skip
        return _lista("Cuotas", titulos, filas)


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
        """Cuánto nos deben y cómo va cada cobro; y los ciclos para elegir."""
        semestres = [{"clave": s, "texto": texto_de(s)} for s in adeudos.semestres()]
        return Response(
            {
                **adeudos.resumen(),
                "cargas": adeudos.cargas(request.user),
                "semestres": semestres,
                "por_cargar": adeudos.por_cargar(),
            }
        )

    @action(detail=False, methods=["post"])
    def deshacer(self, request):
        """Lo que se cargó mal a varios, de una vez."""
        entrada = DeshacerSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        n = adeudos.deshacer(request.user, **entrada.validated_data)
        return Response({"quitados": n, "nombre": f"{n} en total"})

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

    @action(detail=False, methods=["post"], url_path="a-varios")
    def a_varios(self, request):
        """Lo mismo a los de una lista."""
        cobro = self._de_varios(request)
        nuevos = adeudos.cargar_a_varios(request.user, **cobro)
        del cobro["matriculas"]
        return Response({"nombre": str(Adeudo(**cobro)), "nuevos": nuevos})

    @action(detail=False, methods=["post"], url_path="a-varios/vista-previa")
    def a_varios_vista_previa(self, request):
        """A quiénes se les va a cargar, antes de hacerlo."""
        faltan, ya_estaban = adeudos.de_la_lista(**self._de_varios(request))
        alumnos = [{"matricula": a.matricula, "nombre": a.nombre} for a in faltan]
        return Response({"alumnos": alumnos, "ya_estaban": ya_estaban})

    @staticmethod
    def _de_varios(request) -> dict:
        entrada = AVariosSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return entrada.validated_data

    @action(detail=False)
    def machote(self, request):
        """El Excel vacío para llenar."""
        return en_excel(
            empleados.machote("Adeudos", adeudos.COLUMNAS), "machote_adeudos.xlsx"
        )

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def importar(self, request):
        """Un adeudo por renglón."""
        return Response(del_archivo(request, adeudos.importar))

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """No lo debía, y por qué."""
        return self._cancelar(request, QuitarSerializer)

    @action(detail=True, methods=["post"], permission_classes=[EsAdministrador])
    def condonar(self, request, pk=None):
        """Sí lo debía, pero la dirección se lo perdona, y por qué."""
        return self._cancelar(request, RechazarSerializer, condonado=True)

    def _cancelar(self, request, forma, **extra):
        entrada = forma(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = {**entrada.validated_data, **extra}
        adeudos.cancelar(self.get_object(), request.user, **datos)
        return Response(AdeudoSerializer(self.get_object()).data)

    @action(detail=False, methods=["post"], permission_classes=[PonePlazo])
    def plazo(self, request):
        """Cuántos días hay para pagar la cuota; vale también para la ya cargada."""
        entrada = PlazoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dias = entrada.validated_data["dias"]
        adeudos.poner_plazo(dias)
        return Response({"nombre": f"{dias} días"})

    @action(detail=False, methods=["get", "post"])
    def fichas(self, request):
        """Las de la cuota de una carrera, para repartirlas; antes, cuántas faltan."""
        if request.method == "GET":
            return Response(adeudos.fichas_por_carrera())
        entrada = FichasSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        carrera = entrada.validated_data["carrera"]
        if not cuenta_configurada():
            raise ValidationError({"carrera": SIN_CUENTA})
        # Si la hoja no se puede hacer, no queda ninguna ficha hecha.
        with transaction.atomic():
            fichas = adeudos.fichas_de_la_cuota(request.user, **entrada.validated_data)
            if not fichas:
                msg = "En esa carrera ya no falta ninguna."
                raise ValidationError({"carrera": msg})
            pagina = request.build_absolute_uri(f"{settings.DIRECCION_ALUMNOS}/avisar")
            hoja = hojas_de_fichas(carrera, fichas, pagina)
        quien = request.user.get_username()
        detalle = f"fichas: {len(fichas)}"
        anotar(quien, "Sacó las fichas de la cuota", carrera, detalle, request)
        respuesta = HttpResponse(hoja, content_type="application/pdf")
        respuesta["Content-Disposition"] = 'inline; filename="fichas.pdf"'
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta

    @action(detail=False, methods=["post"], url_path="ya-no-son-alumnos")
    def ya_no_son_alumnos(self, request):
        """Les quita la cuota del ciclo que ya no van a cursar."""
        n = adeudos.quitar_a_quien_ya_no_es_alumno(request.user)
        return Response({"quitados": n})

    @action(
        detail=False,
        methods=["post"],
        url_path=f"no-les-toca/(?P<palabra>{'|'.join(adeudos.CAMBIOS)})",
    )
    def no_les_toca(self, request, palabra):
        """A los que quedan no se les cobra la baja o el reingreso: ya no se avisa."""
        entrada = MatriculasSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        # Solo los que vio quien lo decide, no otro que haya llegado después.
        suyos = Alumno.objects.filter(
            pk__in=adeudos.sin_su_cobro(palabra).values("pk"),
            matricula__in=entrada.validated_data["matriculas"],
        )
        return Response({"quitados": suyos.update(cambio=None), "nombre": palabra})
