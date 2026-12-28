"""API de la encuesta de materias intrasemestrales e intersemestrales."""

from rest_framework.generics import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from . import encuestas
from .models import Encuesta
from .serializers import (
    AbrirEncuestaSerializer,
    CualEncuestaSerializer,
    MateriaDeEncuestaSerializer,
    SeAbreSerializer,
    que_cobran_a_alumnos,
)
from .views import ArmaHorarios
from .views_armado import _validos


def _la_de(datos: dict) -> Encuesta:
    return get_object_or_404(
        Encuesta, periodo=datos.pop("periodo"), tipo=datos.pop("tipo")
    )


class EncuestaView(APIView):
    """La de un semestre: hasta cuándo se contesta y cuántos llevarían cada materia."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Sin abrir, dice solo con qué se podría cobrar."""
        cual = _validos(CualEncuestaSerializer, request.query_params)
        return self._como_va(Encuesta.objects.filter(**cual).first())

    def post(self, request):
        """La abre, o cambia hasta cuándo y cuánto cuesta."""
        datos = _validos(AbrirEncuestaSerializer, request.data)
        encuesta, _ = Encuesta.objects.update_or_create(
            periodo=datos.pop("periodo"), tipo=datos.pop("tipo"), defaults=datos
        )
        return self._como_va(encuesta)

    @staticmethod
    def _como_va(encuesta: Encuesta | None) -> Response:
        return Response(
            {
                "conceptos": que_cobran_a_alumnos().values("id", "nombre", "precio"),
                "encuesta": encuesta
                and {
                    "nombre": str(encuesta),
                    "hasta": encuesta.hasta,
                    "apuntarse_hasta": encuesta.apuntarse_hasta,
                    "empiezan": encuesta.empiezan,
                    "concepto": encuesta.concepto_id,
                    "contestaron": encuestas.contestaron(encuesta),
                },
                "materias": encuestas.resultados(encuesta) if encuesta else [],
            }
        )


class SeAbreView(EncuestaView):
    """Dice a los alumnos que una materia es seguro que se abre, o que ya no."""

    http_method_names = ["post", "options"]

    def post(self, request):
        """Con sus equivalentes."""
        datos = _validos(SeAbreSerializer, request.data)
        encuesta = _la_de(datos)
        encuestas.decir_si_se_abre(
            encuesta, datos["materia"], request.user, si=datos["se_abre"]
        )
        return self._como_va(encuesta)


class QuitarSinPagarView(EncuestaView):
    """Quita de una materia a los que se apuntaron y no la pagaron."""

    http_method_names = ["post", "options"]

    def post(self, request):
        """Deja a quien ya hizo su ficha: puede estar pagándola."""
        datos = _validos(MateriaDeEncuestaSerializer, request.data)
        encuesta = _la_de(datos)
        encuestas.quitar_sin_pagar(encuesta, datos["materia"], request.user)
        return self._como_va(encuesta)


class InteresadosView(APIView):
    """Quiénes llevarían una materia."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """De todas las carreras en que se da."""
        datos = _validos(MateriaDeEncuestaSerializer, request.query_params)
        return Response(encuestas.quienes(_la_de(datos), datos["materia"]))
