"""API de materias y horarios (prefijo ``/api/horarios/``)."""

from django.db import transaction
from django.db.models import Count, ProtectedError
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

from . import equivalentes, materias
from .models import Clase, Grupo, Materia
from .serializers import (
    AbrirSerializer,
    AsignarSerializer,
    CargaSerializer,
    EquivalenteSerializer,
    GrupoSerializer,
    LlevarSerializer,
    MateriaSerializer,
    RevisarSerializer,
)


class ArmaHorarios(IsAuthenticated):
    """Todos los del módulo lo ven; lo cambia quien arma los horarios."""

    message = "No tienes permiso para cambiar materias ni grupos."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return super().has_permission(request, view) and (
            request.method in SAFE_METHODS or permisos_de(request.user).arma_horarios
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
    en_uso = "Ya la lleva un grupo: no se puede quitar."

    def get_queryset(self):
        """En la lista, las del plan que se pide."""
        plan = self.request.query_params.get("plan", "")
        if self.action != "list":
            return Materia.objects.all()
        return Materia.objects.filter(plan=int(plan) if plan.isdecimal() else None)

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
    en_uso = "Primero quita a sus docentes."

    def get_queryset(self):
        """Cada uno con cuántas materias lleva y cuántas ya tienen docente."""
        qs = (
            Grupo.objects.select_related("plan__carrera")
            .annotate(materias=Count("clases"), con_docente=Count("clases__docente"))
            .order_by(*Grupo._meta.ordering)
        )
        if self.action != "list":
            return qs
        return qs.filter(periodo=self.request.query_params.get("periodo", ""))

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
        """Con sus materias, si nadie las da todavía."""
        instance.clases.filter(docente=None).delete()
        super().perform_destroy(instance)

    def retrieve(self, request, pk=None):
        """El grupo con sus materias, cada una con su docente o sin él."""
        grupo = self.get_object()
        clases = grupo.clases.select_related("materia", "docente")
        tambien = equivalentes.tambien(grupo)
        return Response(
            {
                **self.get_serializer(grupo).data,
                "clases": [
                    {
                        "materia": MateriaSerializer(c.materia).data,
                        "docente": c.docente_id,
                        "docente_nombre": c.docente.nombre if c.docente else "",
                        "tambien": tambien.get(c.materia.equivalencia, []),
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
        clases = self.get_object().clases.filter(
            materia=entrada.validated_data["materia"]
        )
        if not clases.update(docente=entrada.validated_data["docente"]):
            msg = "El grupo no lleva esa materia."
            raise serializers.ValidationError({"materia": msg})
        return self.retrieve(request, pk)

    @action(detail=True, methods=["post"])
    def llevar(self, request, pk=None):
        """Agrega o quita una materia: una optativa, o una que no se va a dar."""
        grupo = self.get_object()
        entrada = LlevarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        materia = entrada.validated_data["materia"]
        if not entrada.validated_data["lleva"]:
            grupo.clases.filter(materia=materia, docente=None).delete()
            if grupo.clases.filter(materia=materia).exists():
                msg = "Primero quítale a su docente."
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
        clases = (
            Clase.objects.filter(
                docente__isnull=False,
                grupo__periodo=request.query_params.get("periodo", ""),
            )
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
        return Response(
            [
                {
                    "id": e.pk,
                    "nombre": e.nombre,
                    "horas": sum(c["horas"] for c in suyas.get(e.pk, [])),
                    "clases": suyas.get(e.pk, []),
                }
                for e in Empleado.objects.order_by("nombre", "pk")
            ]
        )
