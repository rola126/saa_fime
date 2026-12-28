"""API de materias y horarios (prefijo ``/api/horarios/``)."""

from django.db import transaction
from django.db.models import Count, F, OuterRef, ProtectedError, Subquery, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias import empleados, padron
from constancias.models import Empleado, permisos_de
from constancias.pdf import texto_de
from constancias.periodos import semestre_de, siguiente

from . import equivalentes, horario, materias
from .models import (
    CLASES_AL_DIA,
    Clase,
    Grupo,
    Hora,
    Materia,
    MateriaDeDocente,
    Salon,
    tramo,
)
from .serializers import (
    AbrirSerializer,
    AsignarSerializer,
    CambiarGrupoSerializer,
    CargaSerializer,
    DondeSerializer,
    EquivalenteSerializer,
    GrupoSerializer,
    HoraSerializer,
    LlevarSerializer,
    MateriaSerializer,
    RevisarSerializer,
    SalonSerializer,
)


class ArmaHorarios(IsAuthenticated):
    """Lo ve quien entra al módulo y lo cambia quien arma los horarios."""

    message = "No tienes permiso para esto en Materias y horarios."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return super().has_permission(request, view) and (
            (permisos := permisos_de(request.user)).arma_horarios
            or (request.method in SAFE_METHODS and permisos.usa_horarios)
        )


class CoordinaDocentes(IsAuthenticated):
    """Lo de todos los docentes: lo ve quien tiene permiso y lo cambia quien coordina.

    Con solo entrar al módulo, cada docente ve lo suyo (``MiHorarioView``).
    """

    message = "No tienes permiso para esto en Docentes."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return super().has_permission(request, view) and (
            (permisos := permisos_de(request.user)).coordina_docentes
            or (request.method in SAFE_METHODS and permisos.ve_docentes)
        )


class _SeQuitaSiNoSeUsa(mixins.DestroyModelMixin):
    """Para corregir una equivocación; lo que ya se usa no se borra."""

    en_uso = ""

    def perform_destroy(self, instance):
        """Lo impide la base de datos, así no hay forma de saltárselo."""
        try:
            instance.delete()
        except ProtectedError as error:
            raise serializers.ValidationError(
                {"non_field_errors": [self.en_uso]}
            ) from error


class MateriaViewSet(
    _SeQuitaSiNoSeUsa,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Las materias de cada plan."""

    permission_classes = [ArmaHorarios]
    serializer_class = MateriaSerializer
    pagination_class = None
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    en_uso = (
        "Ya la lleva un grupo, la eligió un alumno o un docente la planeó: "
        "no se puede quitar."
    )

    def get_queryset(self):
        """En la lista, las del plan que se pide."""
        plan = self.request.query_params.get("plan", "")
        materias = Materia.objects.prefetch_related("laboratorios")
        if self.action != "list":
            return materias
        return materias.filter(plan=int(plan) if plan.isdecimal() else None)

    @action(detail=False)
    def machote(self, request):
        """El Excel vacío para llenar."""
        respuesta = HttpResponse(
            empleados.machote("Materias", materias.COLUMNAS),
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = (
            'attachment; filename="machote_materias.xlsx"'
        )
        return respuesta

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def importar(self, request):
        """Carga las materias de un plan."""
        entrada = CargaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        archivo = entrada.validated_data["archivo"]
        if archivo.size > padron.TAMANO_MAXIMO:
            msg = "El archivo es demasiado grande (máximo 5 MB)."
            raise serializers.ValidationError({"archivo": [msg]})
        try:
            resultado = materias.cargar(archivo.read(), entrada.validated_data["plan"])
        except empleados.MachoteInvalidoError as error:
            raise serializers.ValidationError({"archivo": error.errores}) from error
        return Response(resultado)

    @action(detail=True, methods=["post"])
    def separar(self, request, pk=None):
        """No era la misma que las de otros planes."""
        Materia.objects.filter(pk=self.get_object().pk).update(
            equivalencia=None, revisada=True
        )
        return Response(_equivalentes())


def _equivalentes() -> dict:
    """Las que faltan de revisar y las que ya están juntas."""

    def datos(suyas):
        return EquivalenteSerializer(suyas, many=True).data

    return {
        "por_revisar": [
            {**p, "materias": datos(p["materias"])} for p in equivalentes.por_revisar()
        ],
        "juntas": [datos(conjunto) for conjunto in equivalentes.juntas()],
    }


class EquivalentesView(APIView):
    """La misma materia en varios planes: lo que se propone y lo ya confirmado."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Lo que falta de revisar y lo ya confirmado."""
        return Response(_equivalentes())

    def post(self, request):
        """Dice cuáles son la misma; sin ninguna, que las que se vieron no lo son."""
        entrada = RevisarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        equivalentes.revisar(**entrada.validated_data)
        return Response(_equivalentes())


class PeriodosView(APIView):
    """Los semestres que se pueden ver: los que tienen grupos, este y el que sigue."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Del más nuevo al más viejo, con cuántos grupos tiene cada uno."""
        grupos = Grupo.objects.values_list("periodo").annotate(Count("pk")).order_by()
        este = semestre_de(timezone.localdate())
        cuantos = {este: 0, siguiente(este): 0, **dict(grupos)}
        return Response(
            [
                {"clave": p, "texto": texto_de(p), "grupos": cuantos[p]}
                for p in sorted(cuantos, reverse=True)
            ]
        )


class GrupoViewSet(
    _SeQuitaSiNoSeUsa,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Los grupos de un semestre, las materias que llevan y quién da cada una."""

    permission_classes = [ArmaHorarios]
    serializer_class = GrupoSerializer
    pagination_class = None
    lookup_value_regex = r"\d+"
    en_uso = "Primero quita a sus docentes y sus horas."

    def get_queryset(self):
        """Cada uno con sus materias, sus horas y cuántas ya tienen docente y hora."""
        puestas = Hora.objects.filter(clase__grupo=OuterRef("pk")).order_by()
        puestas = puestas.values("clase__grupo").annotate(n=Count("pk")).values("n")
        horas = F("clases__materia__horas_teoria") + F(
            "clases__materia__horas_practica"
        )
        qs = (
            Grupo.objects.select_related("plan__carrera", "turno", "encuesta")
            .annotate(
                materias=Count("clases"),
                con_docente=Count("clases__docente"),
                horas=Coalesce(Sum(horas), 0),
                puestas=Coalesce(Subquery(puestas), 0),
            )
            .order_by(*Grupo._meta.ordering)
        )
        if self.action != "list":
            return qs
        return qs.filter(periodo=self.request.query_params.get("periodo", ""))

    def partial_update(self, request, pk=None):
        """Cuántos alumnos se esperan y en qué turno va."""
        entrada = CambiarGrupoSerializer(
            Grupo.objects.get(pk=self.get_object().pk), data=request.data, partial=True
        )
        entrada.is_valid(raise_exception=True)
        entrada.save()
        return self.retrieve(request, pk)

    def create(self, request):
        """Abre los grupos de una carrera; devuelve cuáles fueron."""
        entrada = AbrirSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        grupos = entrada.save()
        return Response(
            [{"id": g.pk, "texto": str(g)} for g in grupos],
            status=status.HTTP_201_CREATED,
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        """Con sus materias, si nadie las da todavía ni tienen horas."""
        self._que_sea_del_semestre(instance)
        instance.clases.filter(docente=None, horas=None).delete()
        super().perform_destroy(instance)

    @staticmethod
    def _que_sea_del_semestre(grupo: Grupo) -> None:
        """El de una materia con costo se hace y se quita con su encuesta."""
        if grupo.encuesta_id:
            msg = "Se quita en «Intra e intersemestrales», al decir que ya no se abre."
            raise serializers.ValidationError({"non_field_errors": [msg]})

    def retrieve(self, request, pk=None):
        """El grupo con sus materias, cada una con su docente o sin él."""
        grupo = self.get_object()
        clases = grupo.clases.select_related("materia", "docente").prefetch_related(
            "materia__laboratorios"
        )
        tambien = equivalentes.tambien(grupo)
        return Response(
            {
                **self.get_serializer(grupo).data,
                "clases": [
                    {
                        "materia": MateriaSerializer(c.materia).data,
                        "docente": c.docente_id,
                        "docente_nombre": c.docente.nombre if c.docente else "",
                        "tambien": tambien[c.materia_id],
                    }
                    for c in clases
                ],
            }
        )

    @action(detail=True, methods=["post"])
    def asignar(self, request, pk=None):
        """Pone o quita a quien da una de sus materias."""
        entrada = AsignarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        clase = self._clase(entrada.validated_data["materia"])
        horario.asignar(clase, entrada.validated_data["docente"])
        return self.retrieve(request, pk)

    def _clase(self, materia: int) -> Clase:
        """La de este grupo."""
        clases = Clase.objects.select_related("grupo", "materia")
        clase = clases.filter(grupo=self.get_object().pk, materia=materia).first()
        if not clase:
            msg = "El grupo no lleva esa materia."
            raise serializers.ValidationError({"materia": msg})
        return clase

    @action(detail=True)
    def ocupadas(self, request, pk=None):
        """Lo que ya hay cada hora, para saber dónde cabe una materia en un salón."""
        entrada = DondeSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        clase = self._clase(entrada.validated_data["materia"])
        hay = horario.ocupadas(clase, entrada.validated_data["salon"])
        return Response(
            [
                {"dia": dia, "numero": numero, "cabe": cabe, "que": que}
                for (dia, numero), (cabe, que) in hay.items()
            ]
        )

    @action(detail=True, methods=["post"])
    def hora(self, request, pk=None):
        """Pone o quita una hora de una de sus materias."""
        entrada = HoraSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        clase = self._clase(datos["materia"])
        if datos["va"]:
            horario.poner(clase, datos["salon"], datos["dia"], datos["numero"])
        else:
            clase.horas.filter(dia=datos["dia"], numero=datos["numero"]).delete()
        return self.retrieve(request, pk)

    @action(detail=True, methods=["post"])
    def llevar(self, request, pk=None):
        """Agrega o quita una materia: una optativa, o una que no se va a dar."""
        grupo = self.get_object()
        self._que_sea_del_semestre(grupo)
        entrada = LlevarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        materia = entrada.validated_data["materia"]
        if not entrada.validated_data["lleva"]:
            grupo.clases.filter(materia=materia, docente=None, horas=None).delete()
            if grupo.clases.filter(materia=materia).exists():
                msg = "Primero quítale a su docente y sus horas."
                raise serializers.ValidationError({"materia": msg})
        elif materia.plan_id != grupo.plan_id:
            msg = "Esa materia es de otro plan."
            raise serializers.ValidationError({"materia": msg})
        else:
            Clase.objects.get_or_create(grupo=grupo, materia=materia)
        return self.retrieve(request, pk)


class DocentesView(APIView):
    """A quién se le puede dar una materia y lo que ya da en el semestre."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Todos los empleados: el padrón no dice quiénes son docentes."""
        periodo = request.query_params.get("periodo", "")
        repetidas = horario.repetidas(periodo)
        clases = (
            Clase.objects.filter(docente__isnull=False, grupo__periodo=periodo)
            .select_related("materia", "grupo__plan__carrera")
            .order_by(*(f"grupo__{c}" for c in Grupo._meta.ordering), "materia__clave")
        )
        suyas: dict[int, list] = {}
        for c in clases:
            suyas.setdefault(c.docente_id, []).append(
                {
                    "grupo": c.grupo_id,
                    "grupo_texto": str(c.grupo),
                    "materia": c.materia.nombre,
                    "horas": c.materia.horas,
                }
            )
        anotadas = dict(
            MateriaDeDocente.objects.order_by()
            .values_list("docencia__empleado")
            .annotate(Count("pk"))
        )
        return Response(
            [
                {
                    "id": e.pk,
                    "nombre": e.nombre,
                    "anotadas": anotadas.get(e.pk, 0),
                    "horas": sum(c["horas"] for c in suyas.get(e.pk, []))
                    - repetidas[e.pk],
                    "clases": suyas.get(e.pk, []),
                }
                for e in Empleado.objects.order_by("nombre", "pk")
            ]
        )


class SalonViewSet(
    _SeQuitaSiNoSeUsa,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Los salones, laboratorios y salas de cómputo."""

    permission_classes = [ArmaHorarios]
    serializer_class = SalonSerializer
    queryset = Salon.objects.all()
    pagination_class = None
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    en_uso = "Ya tuvo clases: en lugar de quitarlo, márcalo como que ya no se usa."


class HorarioView(APIView):
    """El horario de un grupo, un docente o un salón en un semestre."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Las horas de clase del día y lo que hay del que se pide, uno de los tres."""
        de = {
            campo: int(valor)
            for nombre, campo in (
                ("grupo", "clase__grupo"),
                ("docente", "clase__docente"),
                ("salon", "salon"),
            )
            if (valor := request.query_params.get(nombre, "")).isdecimal()
        }
        periodo = request.query_params.get("periodo", "")
        return Response(
            {
                "tramos": [tramo(n) for n in range(1, CLASES_AL_DIA + 1)],
                "horas": horario.ver(periodo, **de) if de else [],
            }
        )
