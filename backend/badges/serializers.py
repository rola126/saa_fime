"""Serializadores del módulo Badges (Open Badges 3.0)."""

from django.utils.text import slugify
from rest_framework import serializers

from constancias.models import Alumno, Empleado

from .crypto import base_url_publica, url_linkedin
from .models import Credencial, Insignia


def _validar_url_http(valor: str) -> str:
    limpio = (valor or "").strip()
    if limpio and not limpio.lower().startswith(("http://", "https://")):
        raise serializers.ValidationError("La URL debe empezar con http:// o https://.")
    return limpio


class InsigniaSerializer(serializers.ModelSerializer):
    """Catálogo de insignias (Achievement)."""

    clave = serializers.SlugField(max_length=60, required=False, allow_blank=True)
    tipo_texto = serializers.CharField(source="get_tipo_display", read_only=True)
    lista_etiquetas = serializers.ListField(
        child=serializers.CharField(), read_only=True
    )
    con_imagen = serializers.BooleanField(read_only=True)
    actividad_ae_nombre = serializers.CharField(
        source="actividad_ae.nombre", read_only=True, default=None
    )
    total_emitidas = serializers.IntegerField(read_only=True, default=0)
    vigentes = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Insignia
        fields = (
            "id",
            "clave",
            "nombre",
            "tipo",
            "tipo_texto",
            "descripcion",
            "criterios",
            "etiquetas",
            "lista_etiquetas",
            "vigencia_dias",
            "color_acento",
            "con_imagen",
            "imagen_nombre",
            "actividad_ae",
            "actividad_ae_nombre",
            "activa",
            "total_emitidas",
            "vigentes",
            "creada",
            "actualizada",
        )
        read_only_fields = ("imagen_nombre", "creada", "actualizada")

    def validate_clave(self, valor: str) -> str:
        """Permite omitir la clave y evita colisiones."""
        limpio = slugify(valor or "")
        if not limpio:
            return ""
        qs = Insignia.objects.filter(clave=limpio)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe una insignia con esa clave.")
        return limpio

    def _clave_unica(self, nombre: str) -> str:
        base = (slugify(nombre) or "insignia")[:52]
        candidato = base
        indice = 2
        while Insignia.objects.filter(clave=candidato).exists():
            sufijo = f"-{indice}"
            candidato = f"{base[: 60 - len(sufijo)]}{sufijo}"
            indice += 1
        return candidato

    def create(self, validated_data):
        """Genera ``clave`` a partir del nombre si no se especificó."""
        if not validated_data.get("clave"):
            validated_data["clave"] = self._clave_unica(validated_data["nombre"])
        return super().create(validated_data)

    def update(self, instance, validated_data):
        """Conserva la clave existente si llega vacía en edición."""
        if "clave" in validated_data and not validated_data["clave"]:
            validated_data.pop("clave")
        return super().update(instance, validated_data)


class CredencialSerializer(serializers.ModelSerializer):
    """Lectura de una credencial emitida (sin inflar listas con el JWT/JSON)."""

    folio = serializers.CharField(read_only=True)
    codigo_formateado = serializers.CharField(read_only=True)
    estado = serializers.CharField(read_only=True)
    tipo_receptor = serializers.CharField(read_only=True)
    insignia_nombre = serializers.CharField(source="insignia.nombre", read_only=True)
    insignia_clave = serializers.CharField(source="insignia.clave", read_only=True)
    insignia_tipo = serializers.CharField(source="insignia.tipo", read_only=True)
    insignia_tipo_texto = serializers.CharField(
        source="insignia.get_tipo_display", read_only=True
    )
    insignia_descripcion = serializers.CharField(
        source="insignia.descripcion", read_only=True
    )
    insignia_criterios = serializers.CharField(
        source="insignia.criterios", read_only=True
    )
    etiquetas = serializers.ListField(
        source="insignia.lista_etiquetas",
        child=serializers.CharField(),
        read_only=True,
    )
    alumno_matricula = serializers.CharField(
        source="alumno.matricula", read_only=True, default=None
    )
    empleado_expediente = serializers.CharField(
        source="empleado.expediente", read_only=True, default=None
    )
    emitida_por_nombre = serializers.SerializerMethodField()
    revocada_por_nombre = serializers.SerializerMethodField()
    url_verificacion = serializers.SerializerMethodField()
    url_linkedin = serializers.SerializerMethodField()

    class Meta:
        model = Credencial
        fields = (
            "id",
            "folio",
            "codigo",
            "codigo_formateado",
            "insignia",
            "insignia_nombre",
            "insignia_clave",
            "insignia_tipo",
            "insignia_tipo_texto",
            "insignia_descripcion",
            "insignia_criterios",
            "etiquetas",
            "estado",
            "tipo_receptor",
            "alumno",
            "alumno_matricula",
            "empleado",
            "empleado_expediente",
            "receptor_nombre",
            "receptor_correo",
            "evidencia_url",
            "evidencia_nota",
            "emitida_en",
            "vence_en",
            "revocada_en",
            "motivo_revocacion",
            "emitida_por_nombre",
            "revocada_por_nombre",
            "url_verificacion",
            "url_linkedin",
        )

    def _base(self) -> str:
        return base_url_publica(self.context.get("request"))

    def get_emitida_por_nombre(self, obj) -> str:
        """Nombre visible de quien emitió la credencial."""
        return obj.emitida_por.get_full_name() or obj.emitida_por.username

    def get_revocada_por_nombre(self, obj) -> str:
        """Nombre visible de quien revocó la credencial, si aplica."""
        if not obj.revocada_por_id:
            return ""
        return obj.revocada_por.get_full_name() or obj.revocada_por.username

    def get_url_verificacion(self, obj) -> str:
        """URL pública de verificación de la insignia."""
        return f"{self._base()}/insignia/{obj.codigo}"

    def get_url_linkedin(self, obj) -> str:
        """Enlace prellenado para agregar la insignia a LinkedIn."""
        return url_linkedin(obj, self._base())


class CredencialDetalleSerializer(CredencialSerializer):
    """Detalle completo incluyendo credencial_json y VC-JWT firmado."""

    class Meta(CredencialSerializer.Meta):
        fields = (*CredencialSerializer.Meta.fields, "credencial_json", "jwt_firmado")


class EmitirCredencialSerializer(serializers.Serializer):
    """Datos para emitir una insignia individual."""

    insignia = serializers.PrimaryKeyRelatedField(queryset=Insignia.objects.all())
    matricula = serializers.CharField(required=False, allow_blank=True, default="")
    expediente = serializers.CharField(required=False, allow_blank=True, default="")
    receptor_nombre = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=200
    )
    receptor_correo = serializers.EmailField(
        required=False, allow_blank=True, default=""
    )
    evidencia_url = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )
    evidencia_nota = serializers.CharField(required=False, allow_blank=True, default="")
    vence_en = serializers.DateTimeField(required=False, allow_null=True, default=None)

    def validate_evidencia_url(self, valor: str) -> str:
        """Exige esquema http o https si se envía enlace de evidencia."""
        return _validar_url_http(valor)

    def validate(self, attrs):
        """Valida que el receptor sea alumno, empleado o persona externa."""
        mat = (attrs.get("matricula") or "").strip()
        exp = (attrs.get("expediente") or "").strip()
        nombre = (attrs.get("receptor_nombre") or "").strip()

        if mat and exp:
            raise serializers.ValidationError(
                "Indica matrícula de alumno o expediente de empleado, no ambos."
            )
        if mat:
            alumno = Alumno.objects.filter(matricula=mat).first()
            if not alumno:
                raise serializers.ValidationError(
                    {"matricula": f"No se encontró el alumno con matrícula {mat}."}
                )
            attrs["alumno"] = alumno
        elif exp:
            empleado = Empleado.objects.filter(expediente=exp).first()
            if not empleado:
                raise serializers.ValidationError(
                    {"expediente": f"No se encontró el empleado con expediente {exp}."}
                )
            attrs["empleado"] = empleado
        elif not nombre:
            raise serializers.ValidationError(
                {
                    "receptor_nombre": (
                        "Escribe una matrícula, un expediente o el nombre de la "
                        "persona externa."
                    )
                }
            )
        return attrs


class ExternoMasivoSerializer(serializers.Serializer):
    """Renglón externo para emisión en lote."""

    nombre = serializers.CharField(max_length=200)
    correo = serializers.EmailField(required=False, allow_blank=True, default="")


class EmisionMasivaSerializer(serializers.Serializer):
    """Datos para emitir una insignia en lote."""

    insignia = serializers.PrimaryKeyRelatedField(queryset=Insignia.objects.all())
    matriculas = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    expedientes = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    externos = ExternoMasivoSerializer(many=True, required=False, default=list)
    evidencia_url = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )
    evidencia_nota = serializers.CharField(required=False, allow_blank=True, default="")
    vence_en = serializers.DateTimeField(required=False, allow_null=True, default=None)

    def validate_evidencia_url(self, valor: str) -> str:
        """Exige esquema http o https si se envía enlace de evidencia."""
        return _validar_url_http(valor)

    def validate(self, attrs):
        """Exige al menos un destinatario en el lote."""
        if not (attrs["matriculas"] or attrs["expedientes"] or attrs["externos"]):
            raise serializers.ValidationError(
                "Agrega al menos una matrícula, expediente o persona externa."
            )
        return attrs


class RevocarSerializer(serializers.Serializer):
    """Motivo obligatorio al revocar una credencial."""

    motivo = serializers.CharField(max_length=300)
