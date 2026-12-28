"""API de las academias y sus reuniones."""

from datetime import date

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from oficios.pdf import minuta_en_pdf

from . import academias, horario
from .models import Academia, Reunion
from .serializers import (
    AcademiaSerializer,
    ContestarReunionSerializer,
    PasarListaSerializer,
    ReunionSerializer,
)
from .views import ArmaHorarios, _SeQuitaSiNoSeUsa

HECHO = status.HTTP_204_NO_CONTENT


def _solo_quien_convoca(academia: Academia, request) -> None:
    if not academias.convoca(academia, request.user, horario.docente_de(request.user)):
        msg = "Solo quien coordina la academia puede hacer eso."
        raise PermissionDenied(msg)


class AcademiaViewSet(
    _SeQuitaSiNoSeUsa,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Las academias: cada quien ve las suyas; las arma quien arma los horarios."""

    serializer_class = AcademiaSerializer
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    en_uso = "Ya tuvo reuniones: no se quita, para conservar sus minutas."

    def get_permissions(self):
        """Ver y convocar lo decide cada academia."""
        libre = self.action in ("list", "reuniones")
        return [IsAuthenticated() if libre else ArmaHorarios()]

    def get_queryset(self):
        """Lo que no le toca, para esa persona no existe."""
        return academias.de_quien(self.request.user)

    def list(self, request):
        """Con su gente y sus reuniones."""
        yo = horario.docente_de(request.user)
        # shortcut: desde enero del año pasado; si piden ver más, se elige el año.
        hoy = timezone.localdate()
        desde = date(hoy.year - 1, 1, 1)
        salida = []
        for a in academias.con_todo(self.get_queryset(), desde):
            convoca = academias.convoca(a, request.user, yo)
            salida.append(
                {
                    "id": a.pk,
                    "nombre": a.nombre,
                    "coordina": a.coordina_id,
                    "coordina_nombre": a.coordina.nombre if a.coordina else "",
                    "miembros": [
                        {"id": m.pk, "nombre": m.nombre} for m in a.miembros.all()
                    ],
                    "convoca": convoca,
                    "reuniones": [
                        academias.en_datos(r, a, yo, choca=convoca and r.fecha >= hoy)
                        for r in a.suyas
                    ],
                }
            )
        return Response(salida)

    @action(detail=True, methods=["post"])
    def reuniones(self, request, pk=None):
        """Convoca a una reunión."""
        academia = self.get_object()
        _solo_quien_convoca(academia, request)
        entrada = ReunionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        entrada.save(academia=academia)
        return Response(entrada.data, status=status.HTTP_201_CREATED)


class ReunionViewSet(viewsets.GenericViewSet):
    """Una reunión: la cambia quien convoca y contesta cada quien."""

    permission_classes = [IsAuthenticated]
    lookup_value_regex = r"\d+"

    def get_queryset(self):
        """Las de las academias que puede ver."""
        suyas = academias.de_quien(self.request.user)
        return Reunion.objects.filter(academia__in=suyas).select_related(
            "academia__coordina", "minuta"
        )

    def _la_que_convoca(self) -> Reunion:
        reunion = self.get_object()
        _solo_quien_convoca(reunion.academia, self.request)
        return reunion

    def partial_update(self, request, pk=None):
        """Cambia el día, la hora, el lugar o el asunto."""
        reunion = self._la_que_convoca()
        entrada = ReunionSerializer(reunion, data=request.data, partial=True)
        entrada.is_valid(raise_exception=True)
        academias.cambiar(reunion, entrada.validated_data)
        return Response(status=HECHO)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """Ya no se hace."""
        academias.cancelar(self._la_que_convoca())
        return Response(status=HECHO)

    @action(detail=True, methods=["post"])
    def contestar(self, request, pk=None):
        """Si va o no va quien pregunta."""
        yo = horario.docente_de(request.user)
        if not yo:
            raise NotFound
        reunion = get_object_or_404(self.get_queryset(), pk=pk, academia__miembros=yo)
        entrada = ContestarReunionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        academias.contestar(reunion, yo, entrada.validated_data["va"])
        return Response(status=HECHO)

    @action(detail=True, methods=["post"])
    def lista(self, request, pk=None):
        """Quiénes fueron y qué se acordó."""
        reunion = self._la_que_convoca()
        entrada = PasarListaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        academias.pasar_lista(reunion, **entrada.validated_data, usuario=request.user)
        return Response(status=HECHO)

    @action(detail=True, methods=["get"])
    def minuta(self, request, pk=None):
        """La hoja para firmar."""
        reunion = self.get_object()
        if not reunion.acta:
            raise NotFound
        respuesta = HttpResponse(
            minuta_en_pdf(reunion.acta), content_type="application/pdf"
        )
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta


class MisReunionesView(APIView):
    """Las que vienen, de quien pregunta."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """De hoy en adelante, con lo que contestó."""
        yo = horario.docente_de(request.user)
        return Response(academias.por_venir(yo) if yo else [])
