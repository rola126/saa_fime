"""API de materias y horarios (prefijo ``/api/horarios/``)."""

from django.db.models import Count, F, OuterRef, ProtectedError, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias import empleados, padron
from constancias.models import Empleado, permisos_de

from . import materias
from .models import Clase, Grupo, Materia, semestre_de, siguiente, texto_de
from .serializers import (
    AsignarSerializer,
    CargaSerializer,
    GrupoSerializer,
    MateriaSerializer,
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
    en_uso = "Ya tiene docente en un grupo: no se puede quitar."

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
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Los grupos de un semestre y quién da cada materia."""

    permission_classes = [ArmaHorarios]
    serializer_class = GrupoSerializer
    pagination_class = None
    lookup_value_regex = r"\d+"
    en_uso = "Primero quita a sus docentes."

    def get_queryset(self):
        """Cada uno con cuántas materias lleva y cuántas ya tienen docente."""
        suyas = (
            Materia.objects.filter(plan=OuterRef("plan"), semestre=OuterRef("semestre"))
            .order_by()
            .values("plan")
            .annotate(n=Count("pk"))
            .values("n")
        )
        qs = (
            Grupo.objects.select_related("plan__carrera")
            .annotate(
                materias=Coalesce(Subquery(suyas), 0),
                con_docente=Count(
                    "clases", filter=Q(clases__materia__semestre=F("semestre"))
                ),
            )
            .order_by(*Grupo._meta.ordering)
        )
        if self.action != "list":
            return qs
        return qs.filter(periodo=self.request.query_params.get("periodo", ""))

    def retrieve(self, request, pk=None):
        """El grupo con sus materias, cada una con su docente o sin él."""
        grupo = self.get_object()
        clases = {
            c.materia_id: c for c in grupo.clases.select_related("materia", "docente")
        }
        lleva = Materia.objects.filter(plan=grupo.plan, semestre=grupo.semestre)
        # Si a una materia le cambian el semestre, quien ya la da la sigue dando.
        todas = {m.pk: m for m in [*lleva, *(c.materia for c in clases.values())]}
        return Response(
            {
                **self.get_serializer(grupo).data,
                "clases": [
                    {
                        "materia": MateriaSerializer(m).data,
                        "docente": clases[pk].docente_id if pk in clases else None,
                        "docente_nombre": (
                            clases[pk].docente.nombre if pk in clases else ""
                        ),
                    }
                    for pk, m in todas.items()
                ],
            }
        )

    @action(detail=True, methods=["post"])
    def asignar(self, request, pk=None):
        """Pone o quita a quien da una materia."""
        grupo = self.get_object()
        entrada = AsignarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        materia, docente = (entrada.validated_data[c] for c in ("materia", "docente"))
        if docente is None:
            grupo.clases.filter(materia=materia).delete()
        elif (materia.plan_id, materia.semestre) != (
            grupo.plan_id,
            grupo.semestre,
        ) and not grupo.clases.filter(materia=materia).exists():
            msg = "Esa materia no es de este grupo."
            raise serializers.ValidationError({"materia": msg})
        else:
            Clase.objects.update_or_create(
                grupo=grupo, materia=materia, defaults={"docente": docente}
            )
        return self.retrieve(request, pk)


class DocentesView(APIView):
    """A quién se le puede dar una materia y lo que ya da en el semestre."""

    permission_classes = [ArmaHorarios]

    def get(self, request):
        """Todos los empleados: el padrón no dice quiénes son docentes."""
        clases = (
            Clase.objects.filter(grupo__periodo=request.query_params.get("periodo", ""))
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
