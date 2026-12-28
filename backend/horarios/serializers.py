"""Serializadores de materias, grupos, docentes, salones y horario."""

from django.db import transaction
from rest_framework import serializers

from constancias.models import Empleado, PlanEstudios
from constancias.periodos import SEMESTRE

from .equivalentes import plan_en_texto
from .models import (
    CLASES_AL_DIA,
    HORAS_MAXIMAS,
    Clase,
    Grupo,
    Hora,
    Materia,
    Salon,
)


def _plan():
    """Uno de los planes que siguen en curso."""
    return serializers.PrimaryKeyRelatedField(
        queryset=PlanEstudios.objects.filter(activo=True)
    )


class MateriaSerializer(serializers.ModelSerializer):
    """Una materia de un plan."""

    plan = _plan()
    semestre = serializers.IntegerField(min_value=1, max_value=20)
    horas = serializers.IntegerField(read_only=True)
    horas_teoria = serializers.IntegerField(min_value=0, max_value=HORAS_MAXIMAS)
    horas_practica = serializers.IntegerField(min_value=0, max_value=HORAS_MAXIMAS)

    class Meta:
        model = Materia
        fields = [
            "id", "plan", "clave", "nombre", "semestre", "horas_teoria",
            "horas_practica", "horas", "optativa",
        ]  # fmt: skip
        validators = []  # la clave repetida se dice abajo, junto a su campo

    def validate_clave(self, clave) -> str:
        """En mayúsculas, como en el plan."""
        return " ".join(clave.split()).upper()

    def _de(self, attrs, campo):
        """Lo que se manda o, al cambiar algo, lo que ya tenía."""
        return attrs.get(campo, getattr(self.instance, campo, None))

    def validate(self, attrs):
        """De un semestre del plan, con horas y su clave una sola vez en él."""
        if self.instance:
            attrs.pop("plan", None)  # al corregir, no cambia de plan
        plan = self._de(attrs, "plan")
        if self._de(attrs, "semestre") > plan.duracion_semestres:
            msg = f"El plan {plan.clave} tiene {plan.duracion_semestres} semestres."
            raise serializers.ValidationError({"semestre": msg})
        if not self._de(attrs, "horas_teoria") + self._de(attrs, "horas_practica"):
            msg = "Pon cuántas horas a la semana son, de teoría o de práctica."
            raise serializers.ValidationError({"horas_teoria": msg})
        otra = Materia.objects.filter(
            plan=plan, clave=self._de(attrs, "clave")
        ).exclude(pk=self.instance.pk if self.instance else None)
        if otra := otra.first():
            msg = f"Esa clave ya la tiene «{otra.nombre}»."
            raise serializers.ValidationError({"clave": msg})
        if self.instance and self._de(attrs, "nombre") != self.instance.nombre:
            attrs["revisada"] = False  # puede tener otras equivalentes
        return attrs


class EquivalenteSerializer(MateriaSerializer):
    """Una materia junto a las de otros planes."""

    plan_texto = serializers.SerializerMethodField()

    class Meta(MateriaSerializer.Meta):
        fields = [*MateriaSerializer.Meta.fields, "plan_texto"]

    def get_plan_texto(self, materia) -> str:
        """«IMTC, plan A34»."""
        return plan_en_texto(materia.plan)


class RevisarSerializer(serializers.Serializer):
    """Las que son la misma, y las otras que se vieron y no lo son."""

    materias = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Materia.objects.all()
    )
    otras = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Materia.objects.all(), default=list
    )

    def validate_materias(self, materias):
        """Ninguna, o dos o más."""
        if len(set(materias)) == 1:
            msg = "Elige al menos dos materias."
            raise serializers.ValidationError(msg)
        return materias


class CargaSerializer(serializers.Serializer):
    """El Excel con las materias de un plan."""

    plan = _plan()
    archivo = serializers.FileField()


class GrupoSerializer(serializers.ModelSerializer):
    """Un grupo, cuántas de sus materias tienen docente y cuántas horas ya puestas."""

    texto = serializers.CharField(source="__str__")
    materias = serializers.IntegerField()
    con_docente = serializers.IntegerField()
    horas = serializers.IntegerField()
    puestas = serializers.IntegerField()

    class Meta:
        model = Grupo
        fields = [
            "id", "periodo", "plan", "semestre", "nombre", "texto", "materias",
            "con_docente", "horas", "puestas",
        ]  # fmt: skip
        read_only_fields = fields


class _PorSemestreSerializer(serializers.Serializer):
    """Los grupos que se abren de un semestre y las optativas que llevan."""

    semestre = serializers.IntegerField(min_value=1, max_value=20)
    nombres = serializers.ListField(
        child=serializers.CharField(max_length=20), allow_empty=False, max_length=20
    )
    optativas = serializers.ListField(child=serializers.IntegerField(), default=list)

    def validate_nombres(self, nombres) -> list[str]:
        """En mayúsculas: así no hay un grupo «a» y otro «A»."""
        return [" ".join(n.split()).upper() for n in nombres]


class AbrirSerializer(serializers.Serializer):
    """Los grupos de una carrera; cada uno nace con las materias de su semestre."""

    periodo = serializers.RegexField(SEMESTRE)
    plan = _plan()
    semestres = _PorSemestreSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        """Cada grupo una sola vez y con materias; las optativas, de su semestre."""
        plan, periodo = attrs["plan"], attrs["periodo"]
        abiertos = set(
            Grupo.objects.filter(plan=plan, periodo=periodo).values_list(
                "semestre", "nombre"
            )
        )
        errores = []
        for s in attrs["semestres"]:
            de = f"{s['semestre']}.º semestre"
            suyas = Materia.objects.filter(plan=plan, semestre=s["semestre"])
            lleva = [m for m in suyas if not m.optativa or m.pk in s["optativas"]]
            if set(s["optativas"]) - {m.pk for m in lleva if m.optativa}:
                errores.append(f"{de}: una de las optativas no es de ese semestre.")
            elif not lleva:
                errores.append(
                    f"{de}: no tiene materias; elige alguna optativa o cárgalas."
                )
            for nombre in s["nombres"]:
                if (s["semestre"], nombre) in abiertos:
                    errores.append(f"{de}: el grupo {nombre} ya está abierto.")
                abiertos.add((s["semestre"], nombre))
            s["materias"] = lleva
        if errores:
            raise serializers.ValidationError({"semestres": errores})
        return attrs

    @transaction.atomic
    def create(self, datos) -> list[Grupo]:
        """Los abre todos o ninguno."""
        grupos = []
        for s in datos["semestres"]:
            for nombre in s["nombres"]:
                grupo = Grupo.objects.create(
                    periodo=datos["periodo"],
                    plan=datos["plan"],
                    semestre=s["semestre"],
                    nombre=nombre,
                )
                Clase.objects.bulk_create(
                    Clase(grupo=grupo, materia=m) for m in s["materias"]
                )
                grupos.append(grupo)
        return grupos


class AsignarSerializer(serializers.Serializer):
    """Quién da la materia; vacío, nadie todavía."""

    materia = serializers.IntegerField()
    docente = serializers.PrimaryKeyRelatedField(
        queryset=Empleado.objects.all(), allow_null=True
    )


class LlevarSerializer(serializers.Serializer):
    """Si el grupo lleva o no una materia."""

    materia = serializers.PrimaryKeyRelatedField(queryset=Materia.objects.all())
    lleva = serializers.BooleanField()


class SalonSerializer(serializers.ModelSerializer):
    """Un salón, con su nombre una sola vez."""

    class Meta:
        model = Salon
        fields = ["id", "nombre", "tipo", "lugares", "activo"]
        extra_kwargs = {"lugares": {"min_value": 1, "max_value": 1000}}

    def validate_nombre(self, nombre) -> str:
        """Sin espacios de más; «aula 1» y «Aula 1» son el mismo."""
        nombre = " ".join(nombre.split())
        otros = Salon.objects.exclude(pk=self.instance.pk if self.instance else None)
        if otros.filter(nombre__iexact=nombre).exists():
            msg = "Ya hay un salón con ese nombre."
            raise serializers.ValidationError(msg)
        return nombre


class DondeSerializer(serializers.Serializer):
    """Una materia del grupo y el salón en que se quiere poner; vacío, sin salón."""

    materia = serializers.IntegerField()
    salon = serializers.PrimaryKeyRelatedField(
        queryset=Salon.objects.filter(activo=True), allow_null=True, default=None
    )


class HoraSerializer(DondeSerializer):
    """Una hora de la semana, que se pone o se quita."""

    dia = serializers.ChoiceField(choices=Hora.Dia.choices)
    numero = serializers.IntegerField(min_value=1, max_value=CLASES_AL_DIA)
    va = serializers.BooleanField()
