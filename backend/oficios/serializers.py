"""Serializadores del módulo de oficios y minutas."""

import re

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from constancias.models import Puesto

from . import firmas, services
from .models import (
    Acuerdo,
    AsistenteMinuta,
    Minuta,
    Oficio,
    OficioFirmante,
    PlantillaOficio,
    PuntoMinuta,
    SerieOficio,
)

TAMANO_MAX_ACUSE = 10 * 1024 * 1024
MAX_FIRMANTES = 20
CAMPOS_CONTENIDO_OFICIO = frozenset(
    {
        "serie",
        "tipo",
        "fecha",
        "lugar",
        "destinatario",
        "cargo_destinatario",
        "dependencia",
        "asunto",
        "cuerpo",
        "con_copia",
        "incluir_lema",
        "con_validacion",
        "firmante",
        "firmante_cargo",
        "firmante_nombre",
        "firmantes",
    }
)
User = get_user_model()


class SerieOficioSerializer(serializers.ModelSerializer):
    """Serie o prefijo institucional para oficios."""

    class Meta:
        model = SerieOficio
        fields = ["id", "prefijo", "nombre", "orden", "activa"]

    def validate_prefijo(self, valor: str) -> str:
        """Limpia espacios y valida que solo use letras, dígitos, guiones o diagonal."""
        limpio = valor.strip().upper().strip("/")
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9/_-]{1,28}", limpio):
            raise serializers.ValidationError(
                "Usa solo letras, números, «/», «-» o «_» (ej. FIME/DIR)."
            )
        return limpio


class OficioFirmanteSerializer(serializers.ModelSerializer):
    """Firmante individual de un oficio."""

    puesto_cargo = serializers.CharField(source="puesto.cargo", read_only=True)
    con_firma_imagen = serializers.SerializerMethodField()
    nombre = serializers.CharField(max_length=140, required=False, allow_blank=True)

    class Meta:
        model = OficioFirmante
        fields = [
            "id",
            "orden",
            "encabezado",
            "puesto",
            "puesto_cargo",
            "nombre",
            "cargo",
            "usar_firma_digital",
            "con_firma_imagen",
        ]

    def get_con_firma_imagen(self, obj) -> bool:
        """True si ya tiene instantánea PNG o su puesto tiene firma digital."""
        if getattr(obj, "firma_imagen", None):
            return True
        return bool(obj.puesto_id and hasattr(obj.puesto, "firma_digital"))

    def validate(self, attrs):
        """Exige al menos nombre, cargo o puesto."""
        nombre = (attrs.get("nombre") or "").strip()
        cargo = (attrs.get("cargo") or "").strip()
        puesto = attrs.get("puesto")
        if not nombre and not cargo and puesto is None:
            raise serializers.ValidationError(
                "Cada firmante debe incluir al menos un puesto, nombre o cargo."
            )
        if puesto:
            attrs["nombre"] = nombre or puesto.nombre
            attrs["cargo"] = cargo or puesto.cargo
        else:
            attrs["nombre"] = nombre
            attrs["cargo"] = cargo
        return attrs


class OficioSerializer(serializers.ModelSerializer):
    """Lectura y escritura de oficios emitidos, recibidos o en borrador."""

    serie_prefijo = serializers.CharField(source="serie.prefijo", read_only=True)
    serie_nombre = serializers.CharField(source="serie.nombre", read_only=True)
    con_acuse = serializers.BooleanField(read_only=True, default=False)
    turnado_a_nombre = serializers.SerializerMethodField()
    creado_por_nombre = serializers.SerializerMethodField()
    codigo_visible = serializers.CharField(read_only=True)
    firmantes = OficioFirmanteSerializer(many=True, required=False)
    editable = serializers.SerializerMethodField()

    class Meta:
        model = Oficio
        fields = [
            "id",
            "serie",
            "serie_prefijo",
            "serie_nombre",
            "tipo",
            "anio",
            "consecutivo",
            "folio",
            "folio_externo",
            "fecha",
            "lugar",
            "destinatario",
            "cargo_destinatario",
            "dependencia",
            "asunto",
            "cuerpo",
            "con_copia",
            "incluir_lema",
            "con_validacion",
            "codigo_visible",
            "emitido_en",
            "firmante",
            "firmante_cargo",
            "firmante_nombre",
            "firmantes",
            "turnado_a",
            "turnado_a_nombre",
            "fecha_limite",
            "estado",
            "motivo_cancelacion",
            "fecha_envio",
            "con_acuse",
            "acuse_nombre",
            "editable",
            "creado_por_nombre",
            "creado",
            "actualizado",
        ]
        read_only_fields = [
            "anio",
            "consecutivo",
            "folio",
            "codigo_visible",
            "emitido_en",
            "motivo_cancelacion",
            "acuse_nombre",
            "creado",
            "actualizado",
        ]

    def get_turnado_a_nombre(self, obj) -> str:
        """Usuario al que se turnó el oficio."""
        if not obj.turnado_a:
            return ""
        return obj.turnado_a.get_full_name() or obj.turnado_a.username

    def get_creado_por_nombre(self, obj) -> str:
        """Usuario que registró el oficio."""
        return obj.creado_por.get_username() if obj.creado_por else ""

    def get_editable(self, obj) -> bool:
        """True si el contenido del oficio todavía se puede modificar."""
        if obj.estado == Oficio.Estado.BORRADOR:
            return True
        if obj.estado == Oficio.Estado.EMITIDO:
            con_acuse = bool(getattr(obj, "con_acuse", False))
            return not obj.con_validacion and not con_acuse
        return False

    def validate_estado(self, valor: str) -> str:
        """No permite cancelar desde PATCH; se usa la acción cancelar con motivo."""
        if valor == Oficio.Estado.CANCELADO:
            raise serializers.ValidationError(
                "Usa la opción «Cancelar oficio» para indicar el motivo."
            )
        return valor

    def validate_firmantes(self, valor):
        """Limita la lista a 20 firmantes por oficio."""
        if len(valor) > MAX_FIRMANTES:
            raise serializers.ValidationError(
                f"Máximo {MAX_FIRMANTES} firmantes por oficio."
            )
        return valor

    def validate(self, attrs):
        """Valida snapshots legacy y bloqueos de edición en oficios sellados."""
        inst = self.instance
        if inst is not None and inst.estado != Oficio.Estado.BORRADOR:
            if attrs.get("estado") == Oficio.Estado.BORRADOR:
                raise serializers.ValidationError(
                    {"estado": "Un oficio emitido no puede volver a borrador."}
                )
            toca_contenido = bool(set(attrs.keys()) & CAMPOS_CONTENIDO_OFICIO)
            if toca_contenido:
                if inst.estado == Oficio.Estado.CANCELADO:
                    raise serializers.ValidationError(
                        "No se puede editar un oficio cancelado."
                    )
                if inst.con_validacion:
                    raise serializers.ValidationError(
                        "Este oficio está sellado con código QR y su texto no "
                        "se puede alterar. Duplícalo como borrador si necesitas "
                        "corregirlo."
                    )
                if bool(getattr(inst, "con_acuse", False)):
                    raise serializers.ValidationError(
                        "Este oficio ya tiene acuse firmado; duplícalo si "
                        "necesitas hacer otra versión."
                    )
                if inst.estado in (Oficio.Estado.ENVIADO, Oficio.Estado.RESPONDIDO):
                    raise serializers.ValidationError(
                        "Un oficio enviado o respondido ya no admite cambios "
                        "en su redacción; duplícalo como borrador."
                    )
                if "serie" in attrs and attrs["serie"] != inst.serie:
                    raise serializers.ValidationError(
                        {"serie": "No puedes cambiar la serie tras asignar folio."}
                    )
                if attrs.get("con_validacion") and not inst.con_validacion:
                    raise serializers.ValidationError(
                        {
                            "con_validacion": (
                                "La validación QR solo se activa antes de emitir."
                            )
                        }
                    )

        if "firmante" in attrs and attrs["firmante"] is not None:
            puesto = attrs["firmante"]
            if not attrs.get("firmante_cargo"):
                attrs["firmante_cargo"] = puesto.cargo
            if not attrs.get("firmante_nombre"):
                attrs["firmante_nombre"] = puesto.nombre
        return attrs


class VistaPreviaFirmanteSerializer(serializers.Serializer):
    """Firmante temporal para vista previa PDF."""

    encabezado = serializers.CharField(max_length=80, required=False, allow_blank=True)
    puesto = serializers.PrimaryKeyRelatedField(
        queryset=Puesto.objects.all(), required=False, allow_null=True
    )
    nombre = serializers.CharField(max_length=140, required=False, allow_blank=True)
    cargo = serializers.CharField(max_length=200, required=False, allow_blank=True)
    usar_firma_digital = serializers.BooleanField(required=False, default=False)


class VistaPreviaOficioSerializer(serializers.Serializer):
    """Datos temporales para previsualizar el PDF real sin gastar folio."""

    serie = serializers.PrimaryKeyRelatedField(
        queryset=SerieOficio.objects.all(), required=False, allow_null=True
    )
    folio = serializers.CharField(max_length=60, required=False, allow_blank=True)
    fecha = serializers.DateField(required=False)
    lugar = serializers.CharField(max_length=120, required=False, allow_blank=True)
    destinatario = serializers.CharField(
        max_length=180, required=False, allow_blank=True
    )
    cargo_destinatario = serializers.CharField(
        max_length=180, required=False, allow_blank=True
    )
    dependencia = serializers.CharField(
        max_length=200, required=False, allow_blank=True
    )
    asunto = serializers.CharField(max_length=250, required=False, allow_blank=True)
    cuerpo = serializers.CharField(required=False, allow_blank=True)
    con_copia = serializers.CharField(required=False, allow_blank=True)
    incluir_lema = serializers.BooleanField(required=False, default=True)
    con_validacion = serializers.BooleanField(required=False, default=False)
    firmantes = VistaPreviaFirmanteSerializer(many=True, required=False)

    def validate_firmantes(self, valor):
        """Máximo 20 firmantes en vista previa."""
        if len(valor) > MAX_FIRMANTES:
            raise serializers.ValidationError(
                f"Máximo {MAX_FIRMANTES} firmantes por oficio."
            )
        return valor


class PlantillaOficioSerializer(serializers.ModelSerializer):
    """Machote reutilizable para redactar oficios."""

    serie_prefijo = serializers.CharField(source="serie.prefijo", read_only=True)

    class Meta:
        model = PlantillaOficio
        fields = [
            "id",
            "nombre",
            "descripcion",
            "serie",
            "serie_prefijo",
            "asunto",
            "destinatario",
            "cargo_destinatario",
            "dependencia",
            "cuerpo",
            "con_copia",
            "incluir_lema",
            "con_validacion",
            "firmantes_base",
            "activa",
            "orden",
            "creado",
            "actualizado",
        ]
        read_only_fields = ["creado", "actualizado"]

    def validate_firmantes_base(self, valor):
        """Valida que firmantes_base sea una lista limpia de hasta 20 objetos."""
        if not isinstance(valor, list):
            raise serializers.ValidationError("Debe ser una lista de firmantes.")
        if len(valor) > MAX_FIRMANTES:
            raise serializers.ValidationError(
                f"Máximo {MAX_FIRMANTES} firmantes por machote."
            )
        limpios = []
        for item in valor:
            if not isinstance(item, dict):
                raise serializers.ValidationError("Cada firmante debe ser un objeto.")
            puesto_id = item.get("puesto")
            if puesto_id is not None and not isinstance(puesto_id, int):
                puesto_id = None
            limpios.append(
                {
                    "encabezado": str(item.get("encabezado", ""))[:80],
                    "puesto": puesto_id,
                    "nombre": str(item.get("nombre", ""))[:140],
                    "cargo": str(item.get("cargo", ""))[:200],
                    "usar_firma_digital": bool(item.get("usar_firma_digital", False)),
                }
            )
        return limpios


class FirmaPuestoArchivoSerializer(serializers.Serializer):
    """Valida la imagen PNG o JPG de una firma digital de puesto."""

    archivo = serializers.FileField()
    quitar_fondo = serializers.BooleanField(required=False, default=True)

    def validate(self, attrs):
        """Procesa y limpia la imagen con Pillow."""
        archivo = attrs["archivo"]
        quitar_fondo = attrs.get("quitar_fondo", True)
        if archivo.size > firmas.FIRMA_MAX_BYTES:
            raise serializers.ValidationError(
                {"archivo": "La imagen de firma pesa más de 2 MB."}
            )
        crudo = archivo.read()
        try:
            attrs["png"] = firmas.procesar_firma(crudo, quitar_fondo=quitar_fondo)
        except firmas.FirmaInvalidaError as error:
            raise serializers.ValidationError({"archivo": str(error)}) from error
        return attrs


class CancelarOficioSerializer(serializers.Serializer):
    """Motivo obligatorio al cancelar un oficio."""

    motivo = serializers.CharField(max_length=1000)

    def validate_motivo(self, valor: str) -> str:
        """No acepta motivo vacío."""
        limpio = valor.strip()
        if not limpio:
            raise serializers.ValidationError("Escribe el motivo de cancelación.")
        return limpio


class AcusePdfSerializer(serializers.Serializer):
    """Valida el acuse o copia firmada en PDF (máximo 10 MB)."""

    archivo = serializers.FileField()

    def validate_archivo(self, archivo) -> tuple[str, bytes]:
        """Comprueba tamaño y encabezado ``%PDF-``."""
        if archivo.size > TAMANO_MAX_ACUSE:
            raise serializers.ValidationError("El PDF pesa más de 10 MB.")
        contenido = archivo.read()
        if not contenido.startswith(b"%PDF-"):
            raise serializers.ValidationError("Ese archivo no es un PDF.")
        crudo = (archivo.name or "acuse.pdf").split("/")[-1].split("\\")[-1]
        nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", crudo).strip("._")[:160]
        return nombre or "acuse.pdf", contenido


class AcuerdoSerializer(serializers.ModelSerializer):
    """Acuerdo de una minuta de junta."""

    minuta_folio = serializers.CharField(source="minuta.folio", read_only=True)
    minuta_titulo = serializers.CharField(source="minuta.titulo", read_only=True)
    responsable_etiqueta = serializers.SerializerMethodField()
    vencido = serializers.BooleanField(read_only=True)

    class Meta:
        model = Acuerdo
        fields = [
            "id",
            "minuta",
            "punto",
            "minuta_folio",
            "minuta_titulo",
            "descripcion",
            "responsable",
            "responsable_nombre",
            "responsable_etiqueta",
            "fecha_limite",
            "estado",
            "vencido",
            "nota_avance",
            "cumplido_en",
            "creado",
            "actualizado",
        ]
        read_only_fields = ["cumplido_en", "creado", "actualizado"]

    def get_responsable_etiqueta(self, obj) -> str:
        """Nombre legible del responsable."""
        if obj.responsable_nombre:
            return obj.responsable_nombre
        if obj.responsable:
            return obj.responsable.get_full_name() or obj.responsable.username
        return ""

    def validate(self, attrs):
        """Rellena ``responsable_nombre``; no se cambia de minuta y el punto es suyo."""
        minuta = self.instance.minuta if self.instance else attrs["minuta"]
        if attrs.get("minuta", minuta) != minuta:
            raise serializers.ValidationError({"minuta": "No se cambia de minuta."})
        if (punto := attrs.get("punto")) and punto.minuta_id != minuta.pk:
            raise serializers.ValidationError({"punto": "Ese punto es de otra junta."})
        resp = attrs.get("responsable", getattr(self.instance, "responsable", None))
        nombre = attrs.get(
            "responsable_nombre",
            getattr(self.instance, "responsable_nombre", ""),
        )
        if resp and not nombre:
            attrs["responsable_nombre"] = resp.get_full_name() or resp.username
        return attrs


class AvanceAcuerdoSerializer(serializers.ModelSerializer):
    """Campos editables por el responsable asignado sin permiso de gestión."""

    class Meta:
        model = Acuerdo
        fields = ["estado", "nota_avance"]


class MinutaSerializer(serializers.ModelSerializer):
    """Una minuta en la lista, sin lo que se escribió."""

    acuerdos_total = serializers.IntegerField(read_only=True, default=0)
    acuerdos_pendientes = serializers.IntegerField(read_only=True, default=0)
    creada_por_nombre = serializers.SerializerMethodField()
    aprobada_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = Minuta
        fields = [
            "id",
            "anio",
            "consecutivo",
            "folio",
            "titulo",
            "tipo",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "lugar",
            "convoco",
            "estado",
            "acuerdos_total",
            "acuerdos_pendientes",
            "creada_por_nombre",
            "aprobada_por_nombre",
            "aprobada_en",
            "creada",
            "actualizada",
        ]
        read_only_fields = [
            "anio",
            "consecutivo",
            "folio",
            "estado",
            "aprobada_en",
            "creada",
            "actualizada",
        ]

    def get_creada_por_nombre(self, obj) -> str:
        """Usuario creador de la minuta."""
        return obj.creada_por.get_username() if obj.creada_por else ""

    def get_aprobada_por_nombre(self, obj) -> str:
        """Usuario que aprobó la minuta."""
        return obj.aprobada_por.get_username() if obj.aprobada_por else ""

    def validate(self, attrs):
        """Valida que hora de fin sea posterior a hora de inicio."""
        ini = attrs.get("hora_inicio", getattr(self.instance, "hora_inicio", None))
        fin = attrs.get("hora_fin", getattr(self.instance, "hora_fin", None))
        if ini and fin and fin <= ini:
            raise serializers.ValidationError(
                {"hora_fin": "La hora de fin debe ser posterior a la de inicio."}
            )
        return attrs


class AsistenteMinutaSerializer(serializers.ModelSerializer):
    """Uno de la lista de empleados, o un invitado con su nombre."""

    nombre = serializers.CharField(max_length=200, required=False)

    class Meta:
        model = AsistenteMinuta
        fields = ["empleado", "nombre", "va", "fue"]
        read_only_fields = ["va"]

    def validate(self, attrs):
        """Sin empleado hace falta el nombre."""
        if not (attrs.get("empleado") or attrs.get("nombre")):
            msg = "Elige a la persona o escribe su nombre."
            raise serializers.ValidationError(msg)
        return attrs


class PuntoMinutaSerializer(serializers.ModelSerializer):
    """Un punto; con ``id``, el que ya estaba."""

    id = serializers.IntegerField(required=False)
    titulo = serializers.CharField(max_length=2000)

    class Meta:
        model = PuntoMinuta
        fields = ["id", "titulo", "desarrollo"]


class ContestarMinutaSerializer(serializers.Serializer):
    """Si va a la junta."""

    va = serializers.BooleanField()


class MinutaDetalleSerializer(MinutaSerializer):
    """Minuta completa: su gente, sus puntos, sus acuerdos y lo que venía de antes."""

    # De una academia, la lista y la hora se cambian en Academias, de donde salen.
    DE_ACADEMIA = {"puntos", "resumen"}

    asistentes = AsistenteMinutaSerializer(many=True, required=False)
    puntos = PuntoMinutaSerializer(many=True, required=False)
    acuerdos = AcuerdoSerializer(many=True, read_only=True)
    pendientes = serializers.SerializerMethodField()
    de_academia = serializers.SerializerMethodField()
    convocar = serializers.BooleanField(write_only=True, default=False)
    continua_de_texto = serializers.SerializerMethodField()

    class Meta(MinutaSerializer.Meta):
        fields = [
            *MinutaSerializer.Meta.fields,
            "asunto",
            "comentarios",
            "continua_de",
            "continua_de_texto",
            "resumen",
            "asistentes",
            "puntos",
            "acuerdos",
            "pendientes",
            "de_academia",
            "convocar",
        ]

    def get_pendientes(self, obj) -> list:
        """Mientras se prepara o se escribe; solo a quien gestiona."""
        abierta = obj.estado in (Minuta.Estado.CONVOCADA, Minuta.Estado.BORRADOR)
        if not (abierta and self.context.get("gestiona")):
            return []
        return AcuerdoSerializer(services.pendientes_de_antes(obj), many=True).data

    def get_continua_de_texto(self, obj) -> str:
        """Folio y título de la junta anterior."""
        return str(obj.continua_de) if obj.continua_de else ""

    def get_de_academia(self, obj) -> bool:
        """Nació al pasar lista en una academia."""
        return hasattr(obj, "reunion")

    def validate_asistentes(self, asistentes):
        """Nadie sale dos veces."""
        suyos = [a["empleado"] for a in asistentes if a.get("empleado")]
        if len(suyos) != len(set(suyos)):
            raise serializers.ValidationError("Alguien está dos veces en la lista.")
        return asistentes

    def validate(self, attrs):
        """Para convocar hace falta saber cuándo, dónde y a quién."""
        attrs = super().validate(attrs)
        convocar = attrs.pop("convocar", False)
        m = self.instance
        if m and hasattr(m, "reunion") and set(attrs) - self.DE_ACADEMIA:
            msg = "Es de una academia: la lista, el día y la hora se cambian ahí."
            raise serializers.ValidationError(msg)
        antes = attrs.get("continua_de")
        if antes and antes.pk != (m and m.continua_de_id):
            hecha = antes.estado in (Minuta.Estado.BORRADOR, Minuta.Estado.APROBADA)
            if not hecha or antes == m:
                msg = "Elige una junta que ya se hizo."
                raise serializers.ValidationError({"continua_de": msg})
        fecha = attrs.get("fecha")
        if m and fecha and fecha.year != m.anio:
            msg = f"Su folio es de {m.anio}: cancélala y haz otra."
            raise serializers.ValidationError({"fecha": msg})
        if m:
            convocar = m.estado == Minuta.Estado.CONVOCADA
        if not convocar:
            return attrs
        for campo in ("hora_inicio", "hora_fin", "lugar"):
            if not attrs.get(campo, getattr(m, campo, None)):
                msg = "Hace falta para convocar."
                raise serializers.ValidationError({campo: msg})
        if not attrs.get("asistentes", m and m.asistentes.exists()):
            msg = "Elige a quién se convoca."
            raise serializers.ValidationError({"asistentes": msg})
        cambia = fecha and fecha != (m and m.fecha)
        if (not m or cambia) and (fecha or timezone.localdate()) < timezone.localdate():
            msg = "Ese día ya pasó."
            raise serializers.ValidationError({"fecha": msg})
        if not m:
            attrs["estado"] = Minuta.Estado.CONVOCADA
        return attrs


class PuestoOpcionSerializer(serializers.ModelSerializer):
    """Puesto y firmante elegible al redactar un oficio."""

    con_firma = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Puesto
        fields = ["id", "cargo", "nombre", "con_firma"]


class PersonaOpcionSerializer(serializers.ModelSerializer):
    """Usuario elegible para turnar oficios o asignar acuerdos."""

    nombre = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "nombre"]

    def get_nombre(self, obj) -> str:
        """Nombre completo o usuario."""
        return obj.get_full_name() or obj.username
