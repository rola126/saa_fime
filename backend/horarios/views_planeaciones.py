"""API de las cartas descriptivas y la planeación de clase de cada docente."""

from django.db.models import Q
from django.http import HttpResponse
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias import empleados
from constancias.models import permisos_de
from constancias.padron import TAMANO_MAXIMO
from constancias.pdf import texto_de

from . import horario, planeaciones, syllabus
from .models import Planeacion, PlazoDePlaneacion
from .serializers import (
    EmpezarPlaneacionSerializer,
    HoraPlaneadaSerializer,
    PlaneacionSerializer,
    PlazoDePlaneacionSerializer,
)
from .views import CoordinaDocentes


class PlaneacionesView(APIView):
    """Cómo van las de todos, y hasta cuándo se piden."""

    permission_classes = [CoordinaDocentes]

    def get(self, request):
        """Las de un semestre."""
        periodo = request.query_params.get("periodo", "")
        plazo = PlazoDePlaneacion.objects.filter(periodo=periodo).first()
        return Response(
            {
                "plazo": plazo and PlazoDePlaneacionSerializer(plazo).data,
                "docentes": planeaciones.de_cada_quien(periodo),
            }
        )

    def post(self, request):
        """Las pide, o cambia hasta cuándo y de cuántas semanas."""
        periodo = str(request.data.get("periodo", ""))
        entrada = PlazoDePlaneacionSerializer(
            PlazoDePlaneacion.objects.filter(periodo=periodo).first(), data=request.data
        )
        entrada.is_valid(raise_exception=True)
        entrada.save()
        return Response(entrada.data)

    def delete(self, request):
        """Deja de pedirlas; lo que ya se escribió se conserva."""
        periodo = request.query_params.get("periodo", "")
        PlazoDePlaneacion.objects.filter(periodo=periodo).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MisPlaneacionesView(APIView):
    """Las de quien pregunta."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Sus materias de un semestre y cómo va en cada una."""
        if not (yo := horario.docente_de(request.user)):
            return Response({"id": None})
        periodos = planeaciones.periodos(yo)
        periodo = request.query_params.get("periodo")
        if periodo not in periodos:
            periodo = planeaciones.de_entrada(yo, periodos)
        plazo = PlazoDePlaneacion.objects.filter(periodo=periodo).first()
        suyo = planeaciones.de_cada_quien(periodo, docente=yo)
        return Response(
            {
                "id": yo.pk,
                "periodo": periodo,
                "periodos": [{"clave": p, "texto": texto_de(p)} for p in periodos],
                "hasta": plazo and plazo.hasta,
                **(
                    suyo[0]
                    if suyo
                    else {"faltan": 0, "atrasada": False, "materias": []}
                ),
            }
        )

    def post(self, request):
        """Empieza la de una materia, o dice cuál es si ya la empezó."""
        if not (yo := horario.docente_de(request.user)):
            raise NotFound
        entrada = EmpezarPlaneacionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        suya = planeaciones.empezar(yo, **entrada.validated_data)
        return Response({"id": suya.pk, "nombre": suya.materia.nombre})


class PlaneacionViewSet(
    mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    """Una: la escribe solo su docente y la ve también quien ve lo de todos."""

    permission_classes = [IsAuthenticated]
    serializer_class = PlaneacionSerializer
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        """Lo que no le toca, para esa persona no existe."""
        yo = horario.docente_de(self.request.user)
        suyas = Q(docente=yo) if yo else Q(pk__in=[])
        permisos = permisos_de(self.request.user)
        if self.request.method in SAFE_METHODS and (
            permisos.ve_docentes or permisos.coordina_docentes
        ):
            suyas = Q()
        return (
            Planeacion.objects.filter(suyas)
            .select_related("docente", "materia__plan__carrera")
            .prefetch_related("horas")
        )

    @action(detail=True, methods=["post"])
    def hora(self, request, pk=None):
        """Guarda una hora; en blanco, la quita."""
        planeacion = self.get_object()
        entrada = HoraPlaneadaSerializer(
            data=request.data, context={"planeacion": planeacion}
        )
        entrada.is_valid(raise_exception=True)
        numero = entrada.validated_data.pop("numero")
        if any(entrada.validated_data.values()):
            planeacion.horas.update_or_create(
                numero=numero, defaults=entrada.validated_data
            )
        else:
            planeacion.horas.filter(numero=numero).delete()
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True)
    def pdf(self, request, pk=None):
        """La carta descriptiva y la planeación, para firmarse."""
        p = self.get_object()
        como_va = self.get_serializer(p).data
        horas = [h for h in p.horas.all() if h.numero <= como_va["total"]]
        respuesta = HttpResponse(
            syllabus.generar(
                p, horas, planeaciones.programas(p), terminada=como_va["completa"]
            ),
            content_type="application/pdf",
        )
        respuesta["Content-Disposition"] = f'inline; filename="planeacion-{p.pk}.pdf"'
        return respuesta

    @action(detail=True)
    def machote(self, request, pk=None):
        """El Excel con un renglón por hora y lo que ya se escribió."""
        respuesta = HttpResponse(
            planeaciones.excel(self.get_object()),
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = 'attachment; filename="planeacion.xlsx"'
        return respuesta

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser])
    def importar(self, request, pk=None):
        """Carga las horas desde ese Excel."""
        planeacion = self.get_object()
        archivo = request.FILES.get("archivo")
        if archivo is None or archivo.size > TAMANO_MAXIMO:
            msg = "Elige un Excel de hasta 5 MB."
            raise serializers.ValidationError({"archivo": [msg]})
        try:
            cuantas = planeaciones.cargar(planeacion, archivo.read())
        except empleados.MachoteInvalidoError as error:
            raise serializers.ValidationError({"archivo": error.errores}) from error
        return Response({"horas": cuantas})
