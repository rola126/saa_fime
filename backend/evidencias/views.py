"""API de las evidencias de los PTC (``/api/evidencias/``)."""

from django.db import transaction
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.models import Empleado, permisos_de
from horarios.horario import docente_de

from . import convocatorias
from .models import AREAS, DURAN, Evidencia, Ptc
from .serializers import (
    EsPtcSerializer,
    EvidenciaSerializer,
    SubirEvidenciaSerializer,
)

MAXIMO = 140  # las que recibe el SNII, la convocatoria que más admite


class VeEvidencias(IsAuthenticated):
    """El administrador o quien les busca a los PTC lo que les falta: Vinculación."""

    message = "No tienes permiso para ver las evidencias de los demás."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).ve_evidencias
        )


def _yo(request) -> Empleado:
    """El PTC que pregunta."""
    yo = docente_de(request.user)
    if not yo or not Ptc.objects.filter(pk=yo.pk).exists():
        raise NotFound
    return yo


def _de_quien(request) -> Empleado:
    """El suyo, o el que pidió quien puede ver los de todos."""
    if pedido := request.query_params.get("empleado"):
        if not permisos_de(request.user).ve_evidencias:
            raise PermissionDenied(VeEvidencias.message)
        if not pedido.isdecimal():
            raise NotFound
        return get_object_or_404(Empleado, ptc__isnull=False, pk=pedido[:18])
    return _yo(request)


def _expediente(empleado: Empleado) -> dict:
    """Lo que tiene y cómo va en cada convocatoria."""
    papeles, materias = convocatorias.de_cada_quien([empleado])[empleado.pk]
    return {
        "id": empleado.pk,
        "nombre": empleado.nombre,
        "evidencias": [
            {
                "id": p.pk,
                "tipo": p.tipo,
                "nombre": p.nombre,
                "fecha": p.fecha,
                "termino": p.termino,
                "de": p.de,
            }
            for p in sorted(papeles, key=lambda p: p.fecha, reverse=True)
        ],
        "convocatorias": convocatorias.como_va(papeles, materias),
        "areas": [
            {
                "nombre": area,
                "tipos": [
                    {"clave": t.value, "texto": t.label, "dura": t in DURAN}
                    for t in tipos
                ],
            }
            for area, tipos in AREAS
        ],
    }


class ExpedienteView(APIView):
    """Lo de un PTC: el que pregunta o, con permiso, otro."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def get(self, request):
        """Sus evidencias y lo que le falta. ``id`` nulo: no está en la lista de PTC."""
        try:
            return Response(_expediente(_de_quien(request)))
        except NotFound:
            if "empleado" in request.query_params:
                raise
            return Response({"id": None})

    @transaction.atomic
    def post(self, request):
        """Sube una evidencia suya."""
        yo = _yo(request)
        Empleado.objects.select_for_update().get(pk=yo.pk)  # que no se pasen del tope
        if Evidencia.objects.filter(empleado=yo).count() >= MAXIMO:
            msg = f"Ya tienes {MAXIMO}: quita las que no uses."
            raise serializers.ValidationError({"non_field_errors": [msg]})
        entrada = SubirEvidenciaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        _, contenido = entrada.validated_data.pop("archivo")
        nueva = Evidencia.objects.create(
            empleado=yo, archivo=contenido, **entrada.validated_data
        )
        return Response(EvidenciaSerializer(nueva).data, status=201)


class EvidenciaViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Una evidencia: la abre también Vinculación, la cambia solo quien la subió."""

    permission_classes = [IsAuthenticated]
    serializer_class = EvidenciaSerializer
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        """Lo que no le toca, para esa persona no existe."""
        todas = Evidencia.objects.all()
        if self.action == "retrieve" and permisos_de(self.request.user).ve_evidencias:
            return todas
        return todas.filter(empleado=docente_de(self.request.user))

    def retrieve(self, request, *args, **kwargs):
        """Su PDF."""
        respuesta = HttpResponse(
            bytes(self.get_object().archivo), content_type="application/pdf"
        )
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta


class CarpetaView(APIView):
    """Todo lo que lleva para una convocatoria, en un ZIP."""

    permission_classes = [IsAuthenticated]

    def get(self, request, clave):
        """Una carpeta por requisito y su índice en Excel."""
        convocatoria = convocatorias.POR_CLAVE.get(clave)
        if convocatoria is None:
            raise NotFound
        return FileResponse(
            convocatorias.carpeta(_de_quien(request), convocatoria),
            as_attachment=True,
            filename=f"{clave}.zip",
            content_type="application/zip",
        )


class TodosView(APIView):
    """Qué le falta a cada PTC, para que Vinculación se lo busque."""

    permission_classes = [VeEvidencias]

    def get(self, request):
        """De cada requisito, a quiénes; y de cada PTC, cuánto le falta."""
        suyos = list(Empleado.objects.filter(ptc__isnull=False))
        de = convocatorias.de_cada_quien(suyos)
        van = {e.pk: convocatorias.como_va(*de[e.pk]) for e in suyos}
        anio = convocatorias.anio_de_convocatoria()
        return Response(
            {
                "convocatorias": [
                    {
                        "clave": c.clave,
                        "nombre": c.nombre,
                        "anio": anio,
                        "cuando": c.cuando,
                        "requisitos": [
                            {
                                "que": r.que,
                                "nota": r.nota,
                                "suma": r.suma,
                                "sin_el": _sin_el(suyos, van, n, m),
                            }
                            for m, r in enumerate(c.requisitos)
                        ],
                    }
                    for n, c in enumerate(convocatorias.CONVOCATORIAS)
                ],
                "ptc": [
                    {
                        "id": e.pk,
                        "nombre": e.nombre,
                        "evidencias": len(de[e.pk][0]),
                        "faltan": {c["clave"]: c["faltan"] for c in van[e.pk]},
                    }
                    for e in suyos
                ],
            }
        )


def _sin_el(ptc: list[Empleado], van: dict, convocatoria: int, requisito: int) -> list:
    """A quiénes les falta ese requisito, y cuánto llevan."""
    salida = []
    for e in ptc:
        suyo = van[e.pk][convocatoria]["requisitos"][requisito]
        if suyo["estado"] in ("falta", "suma"):
            datos = {c: suyo[c] for c in ("lleva", "cuantas")}
            salida.append({"id": e.pk, "nombre": e.nombre, **datos})
    return salida


class QuienesView(APIView):
    """Quiénes son PTC."""

    permission_classes = [VeEvidencias]

    def get(self, request):
        """Todos los empleados, y cuáles están en la lista."""
        return Response(_quienes())

    def post(self, request):
        """Pone o quita a uno; sus evidencias se conservan."""
        entrada = EsPtcSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        empleado = entrada.validated_data["empleado"]
        if entrada.validated_data["va"]:
            Ptc.objects.get_or_create(empleado=empleado)
        else:
            Ptc.objects.filter(empleado=empleado).delete()
        return Response(_quienes())


def _quienes() -> list[dict]:
    return [
        {"id": e.pk, "nombre": e.nombre, "puesto": e.puesto, "ptc": hasattr(e, "ptc")}
        for e in Empleado.objects.select_related("ptc")
    ]
