"""Serializadores de laboratorios y préstamos."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from constancias.models import Alumno, Empleado
from mantenimiento.models import Equipo
from mantenimiento.serializers import como_ya_se_escribio

from .models import Material, Prestamo


class MaterialSerializer(serializers.ModelSerializer):
    """Material con cuántos están prestados y cuántos disponibles."""

    prestados = serializers.IntegerField(read_only=True, default=0)
    disponibles = serializers.SerializerMethodField()
    equipo_nombre = serializers.CharField(
        source="equipo.nombre", read_only=True, default=""
    )

    class Meta:
        model = Material
        fields = [
            "id",
            "nombre",
            "taller",
            "codigo",
            "equipo",
            "equipo_nombre",
            "total",
            "prestados",
            "disponibles",
            "notas",
            "activo",
        ]

    def get_disponibles(self, obj) -> int:
        """Piezas libres para prestar."""
        return max(0, obj.total - getattr(obj, "prestados", 0))

    def validate_total(self, valor: int) -> int:
        """No pueden quedar menos de los que ya están prestados."""
        if valor < (fuera := getattr(self.instance, "prestados", 0)):
            msg = f"Hay {fuera} prestados o por resolver: no pueden ser menos."
            raise serializers.ValidationError(msg)
        return valor

    def validate_taller(self, valor: str) -> str:
        """Como ya se escribió, aquí o en Equipo y talleres."""
        otros = Material.objects.exclude(pk=self.instance and self.instance.pk)
        valor = como_ya_se_escribio(valor, otros, campo="taller")
        return como_ya_se_escribio(valor, Equipo.objects)

    def validate_codigo(self, valor: str) -> str:
        """Evita repetir etiqueta sin distinguir mayúsculas."""
        limpio = valor.strip()
        if not limpio:
            return ""
        qs = Material.objects.filter(codigo__iexact=limpio)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya hay un material con ese código.")
        return limpio


class PrestamoSerializer(serializers.ModelSerializer):
    """Lectura de un préstamo."""

    material_nombre = serializers.CharField(source="material.nombre", read_only=True)
    taller = serializers.CharField(source="material.taller", read_only=True)
    persona_tipo = serializers.SerializerMethodField()
    persona_clave = serializers.SerializerMethodField()
    persona_nombre = serializers.SerializerMethodField()
    prestado_por = serializers.StringRelatedField()
    recibido_por = serializers.StringRelatedField()
    vencido = serializers.SerializerMethodField()

    class Meta:
        model = Prestamo
        fields = [
            "id",
            "material",
            "material_nombre",
            "taller",
            "cantidad",
            "persona_tipo",
            "persona_clave",
            "persona_nombre",
            "fecha_prestamo",
            "fecha_limite",
            "estado",
            "vencido",
            "prestado_por",
            "recibido_por",
            "fecha_devolucion",
            "notas",
            "nota_devolucion",
        ]

    def get_persona_tipo(self, obj) -> str:
        """Si se prestó a un alumno o a un empleado."""
        return "alumno" if obj.alumno_id else "empleado"

    def get_persona_clave(self, obj) -> str:
        """Matrícula o expediente."""
        return obj.alumno.matricula if obj.alumno_id else obj.empleado.expediente

    def get_persona_nombre(self, obj) -> str:
        """Nombre de quien tiene el material."""
        return obj.alumno.nombre if obj.alumno_id else obj.empleado.nombre

    def get_vencido(self, obj) -> bool:
        """Si sigue en préstamo y ya pasó la fecha límite."""
        return (
            obj.estado == Prestamo.Estado.PRESTADO
            and obj.fecha_limite < timezone.localdate()
        )


class NuevoPrestamoSerializer(serializers.Serializer):
    """Datos para registrar un préstamo nuevo."""

    material = serializers.PrimaryKeyRelatedField(queryset=Material.objects.all())
    cantidad = serializers.IntegerField(min_value=1, max_value=999, default=1)
    tipo_persona = serializers.ChoiceField(["alumno", "empleado"], default="alumno")
    clave = serializers.CharField(max_length=30)
    fecha_limite = serializers.DateField()
    notas = serializers.CharField(max_length=500, allow_blank=True, default="")

    def validate_fecha_limite(self, dia):
        """De hoy a un año: antes nacería vencido, y muy lejos es un error de dedo."""
        hoy = timezone.localdate()
        if not hoy <= dia <= hoy + timedelta(days=366):
            raise serializers.ValidationError("Va de hoy a un año. Revisa la fecha.")
        return dia

    def validate(self, attrs):
        """Busca al alumno por matrícula o al empleado por expediente."""
        clave = attrs.pop("clave").strip()
        tipo = attrs.pop("tipo_persona")
        if tipo == "alumno":
            alumno = Alumno.objects.filter(matricula=clave).first()
            if not alumno:
                raise serializers.ValidationError(
                    {"clave": "No hay un alumno con esa matrícula."}
                )
            attrs["alumno"] = alumno
            attrs["empleado"] = None
        else:
            empleado = Empleado.objects.filter(expediente=clave).first()
            if not empleado:
                raise serializers.ValidationError(
                    {"clave": "No hay un empleado con ese expediente."}
                )
            attrs["alumno"] = None
            attrs["empleado"] = empleado
        return attrs


class DevolverSerializer(serializers.Serializer):
    """Cómo regresó el material."""

    estado = serializers.ChoiceField(
        [
            Prestamo.Estado.DEVUELTO,
            Prestamo.Estado.DANADO,
            Prestamo.Estado.EXTRAVIADO,
        ]
    )
    cantidad = serializers.IntegerField(min_value=1, max_value=999, required=False)
    nota = serializers.CharField(max_length=500, allow_blank=True, default="")
    reportar_falla = serializers.BooleanField(default=False)

    def validate(self, attrs):
        """Si está dañado o extraviado, exige explicar qué pasó."""
        if attrs["estado"] != Prestamo.Estado.DEVUELTO and not attrs["nota"].strip():
            raise serializers.ValidationError(
                {"nota": "Escribe qué le pasó al material."}
            )
        return attrs


class ResolverSerializer(serializers.Serializer):
    """Motivo por el que se da por resuelta una incidencia de material."""

    nota = serializers.CharField(max_length=500)
