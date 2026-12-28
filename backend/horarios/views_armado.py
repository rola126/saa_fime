"""API de lo que hace falta para que el sistema arme el horario, y de entregarlo."""

from django.db import transaction
from django.http import HttpResponse
from rest_framework import mixins, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.models import Empleado
from constancias.pdf import texto_de

from . import armado, hojas, horario, proyeccion
from .equivalentes import plan_en_texto
from .models import CLASES_AL_DIA, Armado, Hora, Materia, Turno, tramo
from .serializers import (
    ArmarSerializer,
    DocenciaSerializer,
    HojasSerializer,
    PeriodoSerializer,
    PropiaDocenciaSerializer,
    ProyeccionSerializer,
    PublicarSerializer,
    TurnoSerializer,
)
from .views import ArmaHorarios, _SeQuitaSiNoSeUsa


def _tramos() -> list[str]:
    return [tramo(n) for n in range(1, CLASES_AL_DIA + 1)]


def _validos(clase, datos) -> dict:
    entrada = clase(data=datos)
    entrada.is_valid(raise_exception=True)
    return entrada.validated_data


class TurnoViewSet(
    _SeQuitaSiNoSeUsa,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Los turnos del día."""

    permission_classes = [ArmaHorarios]
    serializer_class = TurnoSerializer
    queryset = Turno.objects.all()
    pagination_class = None
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    en_uso = "Hay grupos en este turno: primero cámbialos a otro."


class ProyeccionView(APIView):
    """Cuántos alumnos se esperan en cada semestre de un plan."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Según el padrón."""
        return Response(
            proyeccion.esperados(**_validos(ProyeccionSerializer, request.query_params))
        )


class ArmadoView(APIView):
    """El horario del semestre: cómo va, qué conviene revisar y cómo quedó."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Mientras se arma, la pantalla lo pregunta seguido: entonces no se revisa."""
        periodo = _validos(PeriodoSerializer, request.query_params)["periodo"]
        return self._como_va(periodo)

    def post(self, request):
        """Lo manda armar."""
        datos = _validos(ArmarSerializer, request.data)
        armado.lanzar(**datos)
        return self._como_va(datos["periodo"])

    @staticmethod
    def _como_va(periodo: str) -> Response:
        suyo = Armado.objects.filter(periodo=periodo).first() or Armado(periodo=periodo)
        armandose = armado.armandose(suyo)
        se_perdio = suyo.empezo and not suyo.termino and not armandose
        error = {"error": "Se interrumpió antes de terminar. Vuelve a armarlo."}
        return Response(
            {
                "sabado": suyo.sabado,
                "armandose": armandose,
                "termino": suyo.termino,
                "publicado": suyo.publicado,
                "tramos": _tramos(),
                "resultado": error if se_perdio else suyo.resultado or None,
                "por_revisar": []
                if armandose
                else armado.por_revisar(periodo, sabado=suyo.sabado),
                "sin_completar": [] if armandose else armado.sin_completar(periodo),
            }
        )


class QuitarArmadoView(ArmadoView):
    """Quita lo que puso el sistema."""

    http_method_names = ["post", "options"]

    def post(self, request):
        """Lo hecho a mano se queda."""
        periodo = _validos(PeriodoSerializer, request.data)["periodo"]
        armado.quitar(periodo)
        return self._como_va(periodo)


class PublicarView(ArmadoView):
    """Deja que cada docente vea el suyo."""

    http_method_names = ["post", "options"]

    def post(self, request):
        """O deja de publicarlo, para corregirlo."""
        datos = _validos(PublicarSerializer, request.data)
        armado.publicar(datos["periodo"], si=datos["publicado"])
        return self._como_va(datos["periodo"])


def _pdf(contenido: bytes, nombre: str) -> HttpResponse:
    respuesta = HttpResponse(contenido, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'inline; filename="{nombre}.pdf"'
    return respuesta


class HojasView(APIView):
    """Las hojas para entregar: una por grupo, por docente o por salón."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Solo de quien tiene horas; antes de publicarlo dicen «borrador»."""
        datos = _validos(HojasSerializer, request.query_params)
        periodo, de = datos["periodo"], datos["de"]
        campo = "salon" if de == "salon" else f"clase__{de}"
        filtro = {campo: datos["id"]} if "id" in datos else {f"{campo}__isnull": False}
        suyas: dict[int, tuple[str, list]] = {}
        nombre = {"grupo": "grupo_texto", "salon": "salon_nombre"}.get(
            de, "docente_nombre"
        )
        for h in horario.ver(periodo, **filtro):
            suyas.setdefault(h[de], (h[nombre], []))[1].append(h)
        if not suyas:
            msg = "Todavía no hay horas puestas."
            raise NotFound(msg)
        orden = list(suyas.values())
        if de != "grupo":
            orden.sort(key=lambda x: x[0])
        publicado = Armado.objects.filter(periodo=periodo, publicado__isnull=False)
        return _pdf(
            hojas.generar(
                periodo,
                de,
                orden,
                borrador=not (periodo.endswith("V") or publicado.exists()),
            ),
            f"horario-{de}-{periodo}",
        )


def _opciones() -> list[dict]:
    """Las materias de los planes en curso; las equivalentes, una sola vez."""
    unicas: dict = {}
    for m in (
        Materia.objects.filter(plan__activo=True)
        .select_related("plan__carrera")
        .order_by("nombre", "pk")
    ):
        unicas.setdefault(m.equivalencia or m.pk, []).append(m)
    return [
        {
            "materia": suyas[0].pk,
            "nombre": suyas[0].nombre,
            "de": "; ".join(plan_en_texto(m.plan) for m in suyas),
            "ids": [m.pk for m in suyas],
        }
        for suyas in unicas.values()
    ]


def _docencia(empleado: Empleado) -> dict:
    """Lo anotado de un docente; si no hay nada, puede a cualquier hora."""
    suya = getattr(empleado, "docencia", None)
    de = {pk: o["de"] for o in _opciones() for pk in o["ids"]}
    return {
        "id": empleado.pk,
        "nombre": empleado.nombre,
        "horas_maximas": suya and suya.horas_maximas,
        "no_puede": suya.no_puede if suya else [],
        "prefiere": suya.prefiere if suya else [],
        "materias": [
            {
                "materia": m.pk,
                "nombre": m.nombre,
                "de": de.get(m.pk) or plan_en_texto(m.plan),
                "de_a": de_a,
                "grupos": grupos,
            }
            for m, (de_a, grupos) in horario.materias_que_da(empleado).items()
        ],
        "tramos": _tramos(),
    }


class DocenciaView(APIView):
    """Qué materias da un docente, cuántas horas y cuándo puede."""

    permission_classes = [ArmaHorarios]

    def get(self, request, pk):
        """Con las materias que se le pueden poner."""
        empleado = get_object_or_404(Empleado, pk=pk)
        return Response({**_docencia(empleado), "opciones": _opciones()})

    def patch(self, request, pk):
        """Cambia lo que se manda."""
        entrada = DocenciaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        entrada.guardar(get_object_or_404(Empleado, pk=pk))
        return self.get(request, pk)


class MiHorarioView(APIView):
    """El de quien pregunta: su usuario es su número de expediente."""

    permission_classes = [IsAuthenticated]

    def _yo(self) -> Empleado | None:
        usuario = self.request.user.get_username()
        return Empleado.objects.filter(expediente__iexact=usuario).first()

    def get(self, request):
        """Lo que dijo y, si ya se publicó, su horario del semestre más nuevo."""
        yo = self._yo()
        if not yo:
            return Response({"id": None})
        periodos = self._publicados(yo)
        pedido = request.query_params.get("periodo")
        # De entrada, un semestre: lo de vacaciones se elige.
        primero = min(periodos, key=lambda p: p.endswith("V"), default="")
        periodo = pedido if pedido in periodos else primero
        return Response(
            {
                **_docencia(yo),
                "periodos": [{"clave": p, "texto": texto_de(p)} for p in periodos],
                "periodo": periodo,
                "horas": self._horas(yo, periodo),
            }
        )

    @staticmethod
    def _publicados(yo: Empleado) -> list[str]:
        """En los que ya se puede ver lo que da, del más nuevo al más viejo."""
        suyas = Hora.objects.filter(horario.a_la_vista(), clase__docente=yo)
        periodos = suyas.order_by("-clase__grupo__periodo")
        return list(periodos.values_list("clase__grupo__periodo", flat=True).distinct())

    @staticmethod
    def _horas(yo: Empleado, periodo: str) -> list[dict]:
        return horario.ver(periodo, horario.a_la_vista(), clase__docente=yo.pk)

    @transaction.atomic
    def patch(self, request):
        """A qué horas puede, cuáles prefiere y de a cuántas quiere cada materia."""
        entrada = PropiaDocenciaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        if not (yo := self._yo()):
            raise NotFound
        entrada.guardar(yo)
        return self.get(request)


class MiHojaView(MiHorarioView):
    """Su horario en PDF."""

    http_method_names = ["get", "head", "options"]

    def get(self, request):
        """Solo el suyo y ya publicado."""
        yo = self._yo()
        periodo = request.query_params.get("periodo", "")
        if not yo or periodo not in self._publicados(yo):
            raise NotFound
        horas = self._horas(yo, periodo)
        return _pdf(
            hojas.generar(periodo, "docente", [(yo.nombre, horas)], borrador=False),
            f"horario-{periodo}",
        )
