"""Serializadores de materias, grupos y docentes."""

from rest_framework import serializers

from constancias.models import Empleado, PlanEstudios

from .models import HORAS_MAXIMAS, Grupo, Materia


def _plan():
    """Uno de los planes que siguen en curso."""
    return serializers.PrimaryKeyRelatedField(
        queryset=PlanEstudios.objects.filter(activo=True)
    )


class _DelPlan(serializers.ModelSerializer):
    """Lo que es de un semestre de un plan."""

    plan = _plan()
    semestre = serializers.IntegerField(min_value=1, max_value=20)

    def _de(self, attrs, campo):
        """Lo que se manda o, al cambiar algo, lo que ya tenía."""
        return attrs.get(campo, getattr(self.instance, campo, None))

    def validate(self, attrs):
        """El semestre es de los que tiene el plan; al corregir, no cambia de plan."""
        if self.instance:
            attrs.pop("plan", None)
        plan = self._de(attrs, "plan")
        if self._de(attrs, "semestre") > plan.duracion_semestres:
            msg = f"El plan {plan.clave} tiene {plan.duracion_semestres} semestres."
            raise serializers.ValidationError({"semestre": msg})
        return attrs


class MateriaSerializer(_DelPlan):
    """Una materia de un plan."""

    horas = serializers.IntegerField(read_only=True)
    horas_teoria = serializers.IntegerField(min_value=0, max_value=HORAS_MAXIMAS)
    horas_practica = serializers.IntegerField(min_value=0, max_value=HORAS_MAXIMAS)

    class Meta:
        model = Materia
        fields = [
            "id", "plan", "clave", "nombre", "semestre", "horas_teoria",
            "horas_practica", "horas",
        ]  # fmt: skip
        validators = []  # la clave repetida se dice abajo, junto a su campo

    def validate_clave(self, clave) -> str:
        """En mayúsculas, como en el plan."""
        return " ".join(clave.split()).upper()

    def validate(self, attrs):
        """Con horas, y su clave una sola vez en el plan."""
        attrs = super().validate(attrs)
        if not self._de(attrs, "horas_teoria") + self._de(attrs, "horas_practica"):
            msg = "Pon cuántas horas a la semana son, de teoría o de práctica."
            raise serializers.ValidationError({"horas_teoria": msg})
        otra = Materia.objects.filter(
            plan=self._de(attrs, "plan"), clave=self._de(attrs, "clave")
        ).exclude(pk=self.instance.pk if self.instance else None)
        if otra := otra.first():
            msg = f"Esa clave ya la tiene «{otra.nombre}»."
            raise serializers.ValidationError({"clave": msg})
        return attrs


class CargaSerializer(serializers.Serializer):
    """El Excel con las materias de un plan."""

    plan = _plan()
    archivo = serializers.FileField()


class GrupoSerializer(_DelPlan):
    """Un grupo y cuántas de sus materias ya tienen docente."""

    texto = serializers.CharField(source="__str__", read_only=True)
    materias = serializers.IntegerField(read_only=True, default=0)
    con_docente = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Grupo
        fields = [
            "id", "periodo", "plan", "semestre", "nombre", "texto", "materias",
            "con_docente",
        ]  # fmt: skip
        validators = []  # el repetido se dice abajo, junto a su campo

    def validate_nombre(self, nombre) -> str:
        """En mayúsculas: así no hay un grupo «a» y otro «A»."""
        return " ".join(nombre.split()).upper()

    def validate(self, attrs):
        """Con materias que dar, y una sola vez en el semestre."""
        attrs = super().validate(attrs)
        semestre = {"plan": attrs["plan"], "semestre": attrs["semestre"]}
        if not Materia.objects.filter(**semestre).exists():
            msg = "Ese semestre no tiene materias: cárgalas primero en Materias."
            raise serializers.ValidationError({"semestre": msg})
        if Grupo.objects.filter(**attrs).exists():
            raise serializers.ValidationError({"nombre": "Ese grupo ya está abierto."})
        return attrs


class AsignarSerializer(serializers.Serializer):
    """Quién da la materia; vacío, nadie todavía."""

    materia = serializers.PrimaryKeyRelatedField(queryset=Materia.objects.all())
    docente = serializers.PrimaryKeyRelatedField(
        queryset=Empleado.objects.all(), allow_null=True
    )
