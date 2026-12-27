"""Serializadores de la API."""

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from acceso.modulos import encendidos
from pagos.adeudos import cuotas_vencidas, exigir_cuotas, lo_que_debe, revisar
from pagos.services import enlazar_con_su_ficha

from . import foto as fotografia
from . import services
from .models import (
    DATOS_DE_EMPLEADO,
    Alumno,
    CampoTipo,
    CargaPadron,
    Carrera,
    Documento,
    Empleado,
    PlanEstudios,
    TipoDocumento,
    permisos_de,
)
from .pdf import (
    TextoMuyLargoError,
    caracteres_no_imprimibles,
    mes_anio_largo,
    texto_de,
)
from .periodos import periodo_escolar, semestre_de, texto_vacaciones


def _imprimible(valor: str) -> str:
    """Rechaza texto con caracteres que el PDF no puede dibujar (saldrían como ▮)."""
    raros = caracteres_no_imprimibles(valor)
    if raros:
        msg = f"Caracteres que no se pueden imprimir en el PDF: {raros}"
        raise serializers.ValidationError(msg)
    return valor


class PlanSerializer(serializers.ModelSerializer):
    """Plan de estudios con su duración."""

    class Meta:
        model = PlanEstudios
        fields = ["id", "clave", "duracion_semestres", "activo"]


class CarreraSerializer(serializers.ModelSerializer):
    """Carrera del catálogo con todos sus planes y su estado (activo/inactivo).

    Se devuelven también los inactivos: algunos documentos (p. ej. la constancia
    de terminación) aceptan egresados de planes ya cerrados. La API valida la
    regla al emitir; el frontend solo decide qué mostrar.
    """

    planes = PlanSerializer(many=True, read_only=True)

    class Meta:
        model = Carrera
        fields = ["id", "nombre", "siglas", "activa", "planes"]


class CampoTipoSerializer(serializers.ModelSerializer):
    """Campo propio de un tipo de documento."""

    opciones = serializers.SerializerMethodField()

    class Meta:
        model = CampoTipo
        fields = ["clave", "etiqueta", "tipo", "opciones", "requerido", "valor_inicial"]

    def get_opciones(self, obj) -> list[str]:
        """Opciones de un campo de lista."""
        return obj.lista_opciones()


class TipoDocumentoSerializer(serializers.ModelSerializer):
    """Tipo de documento disponible para emitir, con su clave y sus campos."""

    clave = serializers.CharField(read_only=True)
    campos = CampoTipoSerializer(many=True, read_only=True)
    puede_emitir = serializers.SerializerMethodField()

    class Meta:
        model = TipoDocumento
        fields = [
            "id", "clave", "nombre", "lleva_pago", "para", "sin_adeudos", "campos",
            "puede_emitir", "para_empleados",
        ]  # fmt: skip

    def get_puede_emitir(self, obj) -> bool:
        """El perfil de quien pregunta incluye este documento."""
        return self.context["permisos"].puede_emitir(obj)


class AlumnoSerializer(serializers.ModelSerializer):
    """Datos persistentes del alumno."""

    class Meta:
        model = Alumno
        fields = ["matricula", "nombre", "carrera", "plan"]
        extra_kwargs = {
            "matricula": {"validators": []},
            "plan": {"required": True, "allow_blank": False},
        }

    def validate_nombre(self, valor: str) -> str:
        """El nombre se imprime tal cual: solo caracteres que el PDF dibuja."""
        return _imprimible(valor)


class EmpleadoConsultaSerializer(serializers.ModelSerializer):
    """Empleado para autocompletar el formulario."""

    class Meta:
        model = Empleado
        fields = [
            "expediente", "nombre", "puesto", "fecha_ingreso", "fecha_relacion_laboral",
        ]  # fmt: skip


DIAS_RECIENTE = 30  # hasta cuándo se avisa que el alumno ya tiene un documento igual


class AlumnoConsultaSerializer(serializers.ModelSerializer):
    """Alumno para autocompletar el formulario: sus datos y lo que dice el padrón."""

    situacion = serializers.CharField(read_only=True)
    recientes = serializers.SerializerMethodField()
    cuotas = serializers.SerializerMethodField()
    debe = serializers.SerializerMethodField()
    cuenta_revisada = serializers.SerializerMethodField()

    class Meta:
        model = Alumno
        fields = [
            "matricula", "nombre", "carrera", "plan", "estado", "semestre",
            "situacion", "recientes", "cuotas", "debe", "cuenta_revisada",
        ]  # fmt: skip

    def get_recientes(self, obj) -> list[dict]:
        """Sus documentos vigentes de hace poco, para avisar antes de repetir uno.

        Cuentan los de cualquiera: lo común es que dos personas hagan el mismo. Solo
        van los tipos que puede emitir quien pregunta.
        """
        permisos = permisos_de(self.context["request"].user)
        desde = timezone.now() - timedelta(days=DIAS_RECIENTE)
        recientes = obj.documento_set.filter(cancelado=False, fecha__gte=desde)
        return [
            {"tipo": d.tipo_id, "fecha": d.fecha, "emitido_por": str(d.emitido_por)}
            for d in recientes.select_related("tipo", "emitido_por")
            if permisos.puede_emitir(d.tipo)
        ]

    def get_cuotas(self, obj) -> list[str]:
        """Las que no pagó a tiempo: no se le puede hacer ningún documento."""
        return cuotas_vencidas(obj)

    def get_debe(self, obj) -> list[str]:
        """Todo lo que debe, para los documentos que dicen que no debe nada."""
        return lo_que_debe(obj)

    def get_cuenta_revisada(self, obj) -> bool:
        """Ya se revisó si debía de ciclos anteriores."""
        return hasattr(obj, "cuenta_revisada")


def mostrar(campo: CampoTipo, valor: str, datos: dict) -> str:
    """Texto legible de un valor capturado."""
    if campo.tipo == CampoTipo.Tipo.FECHA:
        return date.fromisoformat(valor).strftime("%d/%m/%Y")
    if campo.tipo == CampoTipo.Tipo.MES_ANIO:
        return mes_anio_largo(valor)
    if campo.tipo == CampoTipo.Tipo.CICLO:
        return texto_de(valor)
    if campo.tipo == CampoTipo.Tipo.SEMESTRE:
        return f"{valor} de {datos.get('duracion', '?')}"
    return valor


_INSTRUCCION = re.compile(r"\s*\([^)]*\)\s*$")


def etiqueta_corta(etiqueta: str) -> str:
    """Etiqueta sin la instrucción entre paréntesis que solo sirve en el formulario.

    «Último día (déjalo vacío si fue un solo día)» se muestra como «Último día».
    """
    return _INSTRUCCION.sub("", etiqueta) or etiqueta


def detalles_de(obj, *, con_plan=True) -> list[dict[str, str]]:
    """Datos del documento con su etiqueta, en el orden de los campos del tipo."""
    if "expediente" in obj.datos:  # de un empleado
        filas = [
            {"etiqueta": etiqueta, "valor": obj.datos[clave]}
            for clave, etiqueta in DATOS_DE_EMPLEADO
            if obj.datos.get(clave)
        ]
    else:
        filas = [
            {"etiqueta": "Matrícula", "valor": obj.datos.get("matricula", "")},
            {"etiqueta": "Carrera", "valor": obj.datos.get("carrera", "")},
        ]
        if con_plan:
            filas.append(
                {"etiqueta": "Plan de estudios", "valor": obj.datos.get("plan", "")}
            )
    for campo in obj.tipo.campos.all():
        valor = obj.datos.get(campo.clave)
        if valor:
            filas.append(
                {
                    "etiqueta": etiqueta_corta(campo.etiqueta),
                    "valor": mostrar(campo, valor, obj.datos),
                }
            )
    return filas


class DocumentoSerializer(serializers.ModelSerializer):
    """Lectura de un documento emitido."""

    tipo = serializers.CharField(source="nombre_de_tipo", read_only=True)
    tipo_clave = serializers.CharField(source="tipo.clave", read_only=True)
    alumno = AlumnoSerializer(read_only=True)
    emitido_por = serializers.StringRelatedField()
    cancelado_por = serializers.StringRelatedField()
    lleva_pago = serializers.BooleanField(source="tipo.lleva_pago", read_only=True)
    pdf_disponible = serializers.BooleanField(read_only=True)
    destinatario = serializers.SerializerMethodField()
    identificador = serializers.SerializerMethodField()
    detalles = serializers.SerializerMethodField()

    class Meta:
        model = Documento
        fields = [
            "identificador", "con_validacion", "folio", "codigo",
            "tipo", "tipo_clave", "destinatario", "alumno",
            "detalles", "fecha", "emitido_por", "lleva_pago", "estado_pago", "recibo",
            "observaciones", "cancelado", "motivo_cancelacion", "cancelado_por",
            "tiene_foto",
            "pdf_disponible",
        ]  # fmt: skip

    def get_identificador(self, obj) -> str:
        """Matrícula o expediente de quien lo recibe."""
        return obj.datos.get("matricula") or obj.datos.get("expediente", "")

    def get_destinatario(self, obj) -> str:
        """Nombre de quien recibe el documento."""
        return obj.datos.get("nombre", "")

    def get_detalles(self, obj) -> list[dict[str, str]]:
        """Datos capturados con su etiqueta, en el orden de los campos del tipo."""
        return detalles_de(obj)


class _PagoMixin:
    """Validación común del control de pago."""

    def validate(self, attrs):
        """Exige folio de recibo cuando el documento está pagado."""
        estado = attrs.get("estado_pago", getattr(self.instance, "estado_pago", None))
        recibo = attrs.get("recibo", getattr(self.instance, "recibo", ""))
        if estado == Documento.Pago.PAGADO and not recibo:
            raise serializers.ValidationError(
                {"recibo": "Indica el folio de recibo si el documento está pagado."}
            )
        return attrs


class PagoSerializer(_PagoMixin, serializers.ModelSerializer):
    """Única parte editable de un documento ya emitido."""

    class Meta:
        model = Documento
        fields = ["estado_pago", "recibo", "observaciones"]

    def validate(self, attrs):
        """Un documento que no lleva pago no se edita; «Sin costo» no se elige."""
        if not self.instance.tipo.lleva_pago:
            raise serializers.ValidationError(
                {"estado_pago": "Este documento no lleva control de pago."}
            )
        if attrs.get("estado_pago") == Documento.Pago.GRATIS:
            raise serializers.ValidationError(
                {"estado_pago": "Elige Pagado, No pagado o Beca."}
            )
        return super().validate(attrs)


_MES_ANIO = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")
_CICLO = re.compile(r"(19[5-9]|20\d)\d-[12]")
# (primer día, último día): si el tipo tiene ambos campos de fecha, el último no puede
# ser anterior al primero (p. ej. el justificante de faltas).
RANGOS_DE_FECHAS = (("fecha_inicio", "fecha_fin"),)
PROMEDIO_MAXIMO = 100  # escala de calificaciones de la Universidad


def _normalizar_campo(campo: CampoTipo, valor: str, duracion: int) -> str:
    """Valida un valor según el tipo del campo y lo devuelve normalizado."""
    tipos = CampoTipo.Tipo
    try:
        if campo.tipo == tipos.FECHA:
            return date.fromisoformat(valor).isoformat()
        if campo.tipo == tipos.MES_ANIO:
            anio, mes = _MES_ANIO.fullmatch(valor).groups()  # AttributeError si no
            if not 1950 <= int(anio) <= timezone.localdate().year + 1:  # noqa: PLR2004
                raise ValueError
            return f"{anio}-{mes}"
        if campo.tipo == tipos.CICLO:
            hoy = semestre_de(timezone.localdate())
            if not _CICLO.fullmatch(valor) or valor > hoy:
                raise ValueError
            return valor
        if campo.tipo == tipos.NUMERO:
            numero = Decimal(valor)
            if not numero.is_finite():
                raise InvalidOperation
            return format(numero, "f")
        if campo.tipo == tipos.PROMEDIO:
            promedio = Decimal(valor)
            if not promedio.is_finite():
                raise InvalidOperation
            if not 0 <= promedio <= PROMEDIO_MAXIMO:
                msg = f"El promedio debe estar entre 0 y {PROMEDIO_MAXIMO}."
                raise serializers.ValidationError(msg)
            if promedio != promedio.quantize(Decimal("0.01")):
                msg = "El promedio lleva como máximo dos decimales."
                raise serializers.ValidationError(msg)
            return format(promedio.quantize(Decimal("0.01")), "f")
        if campo.tipo == tipos.ANIO:
            anio = int(valor)
            if not 1950 <= anio <= timezone.localdate().year + 1:  # noqa: PLR2004
                raise ValueError
            return str(anio)
        if campo.tipo == tipos.SEMESTRE:
            semestre = int(valor)
            if not 1 <= semestre <= duracion:
                msg = f"El semestre debe estar entre 1 y {duracion}."
                raise serializers.ValidationError(msg)
            return str(semestre)
    except (ValueError, AttributeError, InvalidOperation) as error:
        msg = {
            tipos.FECHA: "Fecha inválida (use AAAA-MM-DD).",
            tipos.MES_ANIO: "Elige un mes y un año válidos.",
            tipos.CICLO: "Elige el ciclo y su año, no después del de hoy.",
            tipos.ANIO: "Año inválido (4 dígitos).",
            tipos.PROMEDIO: "Promedio inválido (ej. 88.14).",
        }.get(campo.tipo, "Número inválido.")
        raise serializers.ValidationError(msg) from error
    if campo.tipo == tipos.ELECCION and valor not in campo.lista_opciones():
        msg = "Elige una de las opciones."
        raise serializers.ValidationError(msg)
    return valor


def _no_cambia(enviado: str, registrado: str) -> str:
    """El dato registrado; rechaza que se mande otro distinto."""
    limpio = " ".join(enviado.split()).upper()
    if limpio and limpio != " ".join(registrado.split()).upper():
        msg = (
            f"Ya está registrado como «{registrado}»; solo el administrador lo cambia."
        )
        raise serializers.ValidationError(msg)
    return registrado


def del_padron(campo: CampoTipo, alumno: Alumno | None) -> str:
    """Semestre o regular/irregular del padrón para este campo; vacío si no hay."""
    if alumno is None:
        return ""
    if campo.tipo == CampoTipo.Tipo.SEMESTRE:
        return str(alumno.semestre or "")
    es_situacion = campo.clave == "situacion" and campo.tipo == CampoTipo.Tipo.ELECCION
    if es_situacion and alumno.situacion in campo.lista_opciones():
        return alumno.situacion
    return ""


def validar_padron(registrado: Alumno | None, tipo: TipoDocumento) -> None:
    """Con un padrón cargado, cada documento se emite solo a quien le corresponde.

    Los documentos normales, solo a alumnos activos; los de «Acepta egresados» (la
    constancia de terminación), solo a egresados, y los de «Para quien causó baja» (la
    de estudios parciales), solo a ellos. Estos dos, también a quien el sistema no
    conoce, que queda registrado como tal; no a un alumno activo (hasta que alguien lo
    cambie), ni a quien dejó de aparecer sin que se sepa por qué (hay que clasificarlo
    antes).
    """
    if not CargaPadron.objects.exists():
        return
    e = Alumno.Estado
    estado = registrado.estado if registrado else None
    if estado == tipo.para or (estado is None and tipo.para != e.ACTIVO):
        return
    quienes = {
        e.ACTIVO: "alumnos activos",
        e.EGRESADO: "egresados",
        e.BAJA: "quien causó baja",
    }
    solo = f"{tipo.nombre} solo se emite a {quienes[tipo.para]}."
    if estado == e.ACTIVO:
        cuando = (
            "Si ya causó baja, el administrador lo marca así"
            if tipo.para == e.BAJA
            else "Cuando termine, el administrador lo marca como egresado"
        )
        msg = f"Sigue como alumno activo: {solo} {cuando} (Administración → Alumnos)."
    elif estado == e.EGRESADO:
        msg = f"Es egresado: {solo}"
    elif estado == e.BAJA:
        msg = f"Está dado de baja: {solo}"
    elif tipo.para == e.ACTIVO:
        msg = (
            f"No aparece en el padrón de estudiantes activos, y {solo} "
            "Revisa la matrícula; si es correcta, pide al administrador que "
            "actualice el padrón."
        )
    else:
        msg = (
            "Ya no aparece en el padrón y aún no está clasificado como "
            "egresado o baja. Pide al administrador que lo clasifique "
            "(Administración → Alumnos)."
        )
    raise serializers.ValidationError({"alumno": {"matricula": msg}})


# Los pone el sistema según la fecha de expedición.
CAMPOS_AUTOMATICOS = (CampoTipo.Tipo.PERIODO, CampoTipo.Tipo.VACACIONES)


def limpiar_campos(
    campos,
    recibidos: dict[str, str],
    alumno: Alumno | None,
    duracion: int,
    fecha: date,
) -> dict[str, str]:
    """Valida lo capturado en los campos propios de un documento."""
    definidos = {c.clave: c for c in campos}
    errores, limpios = {}, {}
    for clave in recibidos.keys() - definidos.keys():
        errores[clave] = "Campo no permitido para este documento."
    for clave, campo in definidos.items():
        if campo.tipo == CampoTipo.Tipo.PERIODO:
            # Lo pone el sistema según la fecha de expedición; lo enviado se ignora.
            limpios[clave] = periodo_escolar(fecha)
            continue
        if campo.tipo == CampoTipo.Tipo.VACACIONES:
            # Las define el administrador; lo enviado se ignora.
            if texto := texto_vacaciones(fecha):
                limpios[clave] = texto
            continue
        valor = (recibidos.get(clave) or "").strip()
        fijo = del_padron(campo, alumno)
        if fijo:
            if valor and valor != fijo:
                errores[clave] = (
                    f"El padrón dice «{fijo}»; solo el administrador lo cambia."
                )
                continue
            valor = fijo
        if not valor:
            if campo.requerido:
                errores[clave] = "Este campo es obligatorio."
            elif campo.valor_inicial:
                # Vacío a propósito: se guarda para distinguirlo de «sin capturar»
                # (que en el PDF equivale al valor inicial).
                limpios[clave] = ""
            continue
        try:
            limpios[clave] = _imprimible(_normalizar_campo(campo, valor, duracion))
        except serializers.ValidationError as error:
            errores[clave] = error.detail[0]
            if fijo:  # solo el semestre puede no caber: el padrón y el plan chocan
                errores[clave] = (
                    f"El padrón dice semestre {fijo} y el plan tiene {duracion}: "
                    "pide al administrador que lo corrija."
                )
    for inicio, fin in RANGOS_DE_FECHAS:
        if limpios.get(inicio) and limpios.get(fin) and limpios[fin] < limpios[inicio]:
            errores.setdefault(fin, "No puede ser anterior al primer día.")
    if errores:
        raise serializers.ValidationError({"campos": errores})
    return limpios


class EmitirSerializer(_PagoMixin, serializers.Serializer):
    """Entrada para emitir un documento nuevo."""

    alumno = AlumnoSerializer(required=False)  # o el expediente de un empleado
    expediente = serializers.CharField(required=False, max_length=20)
    tipo = serializers.PrimaryKeyRelatedField(
        queryset=TipoDocumento.objects.filter(activo=True)
    )
    campos = serializers.DictField(
        child=serializers.CharField(allow_blank=True, max_length=2000),
        required=False,
        default=dict,
    )
    fecha = serializers.DateField(required=False)
    estado_pago = serializers.ChoiceField(
        choices=Documento.Pago.choices, required=False
    )
    recibo = serializers.CharField(max_length=60, required=False, allow_blank=True)
    observaciones = serializers.CharField(required=False, allow_blank=True)
    # Quien la hace dice que ya revisó si debía de ciclos anteriores.
    cuenta_revisada = serializers.BooleanField(required=False, default=False)
    foto = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        max_length=fotografia.FOTO_MAX_TEXTO,
        help_text="Fotografía del interesado en base64 (data URL); opcional.",
    )

    def validate_foto(self, valor: str) -> bytes | None:
        """Imagen ya recortada y recodificada, o ``None`` si no se envió foto."""
        if not valor:
            return None
        try:
            return fotografia.desde_texto(valor)
        except fotografia.FotoInvalidaError as error:
            raise serializers.ValidationError(str(error)) from error

    def validate_fecha(self, valor: date) -> date:
        """Solo el administrador cambia la fecha de expedición; nunca a futuro."""
        hoy = timezone.localdate()
        if valor > hoy:
            msg = "La fecha no puede ser futura."
            raise serializers.ValidationError(msg)
        if valor != hoy and not self.context["request"].user.is_staff:
            msg = "Solo el administrador puede cambiar la fecha de expedición."
            raise serializers.ValidationError(msg)
        return valor

    @staticmethod
    def _normalizar_pago(attrs: dict) -> dict:
        """Un tipo sin pago queda «Sin costo»; uno con pago exige su estado."""
        if not attrs["tipo"].lleva_pago:
            attrs["estado_pago"] = Documento.Pago.GRATIS
            attrs["recibo"] = ""
            return attrs
        estado = attrs.get("estado_pago")
        if not estado:
            raise serializers.ValidationError(
                {"estado_pago": "Indica si está pagado, no pagado o con beca."}
            )
        if estado == Documento.Pago.GRATIS:
            raise serializers.ValidationError(
                {"estado_pago": "Este documento sí lleva pago: elige otro estado."}
            )
        return attrs

    @staticmethod
    def _fijar_alumno(alumno: dict) -> Alumno | None:
        """Con la matrícula ya registrada, sus datos mandan: aquí no se cambian."""
        matricula = alumno["matricula"].strip()
        registrado = Alumno.objects.filter(matricula=matricula).first()
        if registrado is None:
            return None
        fijos = {"nombre": registrado.nombre}
        # Carrera y plan solo si siguen en el catálogo (si no, se eligen otra vez).
        if PlanEstudios.objects.filter(
            carrera__nombre=registrado.carrera, clave=registrado.plan
        ).exists():
            fijos.update(carrera=registrado.carrera, plan=registrado.plan)
        errores = {}
        for clave, valor in fijos.items():
            try:
                alumno[clave] = _no_cambia(alumno[clave], valor)
            except serializers.ValidationError as error:
                errores[clave] = error.detail[0]
        if errores:
            raise serializers.ValidationError({"alumno": errores})
        return registrado

    @staticmethod
    def _validar_plan(
        alumno: dict, tipo: TipoDocumento, registrado: Alumno | None
    ) -> PlanEstudios:
        """Valida carrera y plan: existen, se corresponden y están activos.

        Se permiten inactivos cuando el documento es para quien ya no es alumno
        (de planes ya cerrados).
        """
        solo_activos = tipo.para == Alumno.Estado.ACTIVO
        ayuda = ""
        if registrado and (registrado.carrera, registrado.plan) == (
            alumno["carrera"],
            alumno["plan"],
        ):
            ayuda = " Es el dato registrado del alumno: lo corrige el administrador."
        carreras = Carrera.objects.filter(nombre=alumno["carrera"])
        if solo_activos:
            carreras = carreras.filter(activa=True)
        if not carreras.exists():
            raise serializers.ValidationError(
                {"alumno": {"carrera": f"Elige una carrera del catálogo.{ayuda}"}}
            )
        planes = PlanEstudios.objects.filter(carrera__in=carreras, clave=alumno["plan"])
        if solo_activos:
            planes = planes.filter(activo=True)
        plan = planes.first()
        if plan is None:
            msg = f"Ese plan no corresponde a la carrera elegida.{ayuda}"
            raise serializers.ValidationError({"alumno": {"plan": msg}})
        return plan

    def validate(self, attrs):
        """Valida el pago y los campos propios según el tipo y la carrera elegidos."""
        if not permisos_de(self.context["request"].user).puede_emitir(attrs["tipo"]):
            msg = "Tu perfil no permite emitir este documento."
            raise serializers.ValidationError({"general": msg})
        attrs = self._normalizar_pago(attrs)
        attrs = super().validate(attrs)
        expediente = attrs.pop("expediente", "")
        if attrs["tipo"].para_empleados:
            attrs.pop("alumno", None)
            attrs["empleado"] = Empleado.objects.filter(expediente=expediente).first()
            if attrs["empleado"] is None:
                msg = "No hay un empleado con ese expediente."
                raise serializers.ValidationError({"expediente": msg})
            registrado, duracion = None, 0
        else:
            if "alumno" not in attrs:
                msg = "Escribe la matrícula."
                raise serializers.ValidationError({"alumno": {"matricula": msg}})
            registrado = self._fijar_alumno(attrs["alumno"])
            if registrado:
                try:
                    exigir_cuotas(registrado)
                except serializers.ValidationError as error:
                    raise serializers.ValidationError(
                        {"alumno": error.detail}
                    ) from error
            plan = self._validar_plan(attrs["alumno"], attrs["tipo"], registrado)
            duracion = plan.duracion_semestres
            validar_padron(registrado, attrs["tipo"])
            if attrs["tipo"].sin_adeudos:
                self._sin_adeudos(registrado, revisada=attrs["cuenta_revisada"])
        fecha = attrs.get("fecha") or timezone.localdate()
        campos = attrs["tipo"].campos.all()
        attrs["campos"] = limpiar_campos(
            campos, attrs.get("campos", {}), registrado, duracion, fecha
        )
        if any(c.tipo in CAMPOS_AUTOMATICOS for c in campos):
            attrs["fecha"] = fecha  # el documento usa el mismo día que el periodo
        return attrs

    def _sin_adeudos(self, registrado: Alumno | None, *, revisada: bool) -> None:
        """Para decir que no debe nada: ni hoy, ni de material, ni de antes."""
        from laboratorios.services import adeudos_de_material

        if "pagos" not in encendidos():
            msg = "Para saber si debe algo, el administrador enciende Pagos."
            raise serializers.ValidationError({"general": msg})
        if debe := registrado and lo_que_debe(registrado):
            msg = f"Debe {'; '.join(debe)}. Se le hace cuando lo pague."
            raise serializers.ValidationError({"alumno": {"matricula": msg}})
        if material := registrado and adeudos_de_material(registrado):
            msg = (
                f"Tiene material pendiente en laboratorios: {'; '.join(material)}. "
                "Se le hace cuando se devuelva o se resuelva."
            )
            raise serializers.ValidationError({"alumno": {"matricula": msg}})
        if hasattr(registrado, "cuenta_revisada"):
            return
        msg = ""
        if not revisada:
            msg = "Falta revisar si debía algo de ciclos anteriores."
        elif not permisos_de(self.context["request"].user).carga_adeudos:
            msg = "Eso lo revisa quien tiene permiso de cargar adeudos."
        if msg:
            raise serializers.ValidationError({"cuenta_revisada": msg})

    @transaction.atomic
    def create(self, validated_data):
        """Delega la emisión a la capa de servicios."""
        usuario, tipo = self.context["request"].user, validated_data.pop("tipo")
        revisada = validated_data.pop("cuenta_revisada")
        documento = self._emitir(usuario, tipo, validated_data)
        if tipo.sin_adeudos and revisada:
            # Queda en su cuenta quién lo revisó.
            revisar(usuario, Alumno.objects.filter(pk=documento.alumno_id))
        enlazar_con_su_ficha(documento)
        return documento

    @staticmethod
    def _emitir(usuario, tipo, validated_data) -> Documento:
        try:
            return services.emitir_documento(
                usuario=usuario,
                tipo=tipo,
                datos_alumno=validated_data.pop("alumno", None),
                empleado=validated_data.pop("empleado", None),
                campos=validated_data.pop("campos"),
                fecha=validated_data.pop("fecha", None),
                foto=validated_data.pop("foto", None),
                **validated_data,
            )
        except TextoMuyLargoError as error:
            raise serializers.ValidationError({"general": str(error)}) from error


class EnviarCorreoSerializer(serializers.Serializer):
    """Dirección a la que se manda el documento."""

    correo = serializers.EmailField(max_length=254)

    def validate_correo(self, valor: str) -> str:
        """Solo a correos institucionales: el dominio exacto, sin subdominios."""
        direccion = valor.strip().lower()
        if direccion.rsplit("@", 1)[-1] != settings.CORREO_DOMINIO:
            msg = (
                "Solo se puede enviar a correos institucionales "
                f"(@{settings.CORREO_DOMINIO})."
            )
            raise serializers.ValidationError(msg)
        return direccion


class PeriodoSerializer(serializers.Serializer):
    """Periodo (``AAAA-MM-DD``, inclusivo) de un reporte; todo opcional."""

    desde = serializers.DateField(required=False)
    hasta = serializers.DateField(required=False)

    def validate(self, attrs):
        """El periodo no puede ir al revés ni ser de hace siglos."""
        desde, hasta = attrs.get("desde"), attrs.get("hasta")
        for campo in attrs.keys() & {"desde", "hasta"}:
            if not 2000 <= attrs[campo].year <= 2100:  # noqa: PLR2004
                raise serializers.ValidationError({campo: "Revisa el año."})
        if desde and hasta and desde > hasta:
            raise serializers.ValidationError(
                {"hasta": "La fecha final es anterior a la inicial."}
            )
        return attrs


class ReporteFiltroSerializer(PeriodoSerializer):
    """Un periodo y, si se quiere, un tipo de documento."""

    tipo = serializers.PrimaryKeyRelatedField(
        queryset=TipoDocumento.objects.all(), required=False
    )


class CancelarSerializer(serializers.Serializer):
    """Motivo obligatorio para cancelar."""

    motivo = serializers.CharField(max_length=200)


class DocumentoPublicoSerializer(serializers.ModelSerializer):
    """Lo que ve quien verifica: lo mismo que dice la hoja, sin datos de cobro."""

    tipo = serializers.CharField(source="nombre_de_tipo")
    codigo = serializers.CharField(source="codigo_visible")
    nombre = serializers.SerializerMethodField()
    emisor = serializers.SerializerMethodField()
    detalles = serializers.SerializerMethodField()

    class Meta:
        model = Documento
        fields = [
            "tipo", "folio", "codigo", "nombre", "emisor", "fecha", "detalles",
            "tiene_foto",
        ]  # fmt: skip

    def get_emisor(self, obj) -> str:
        """Quién expide el documento (facultad y unidad)."""
        return f"{settings.DEPENDENCIA}, {settings.UNIDAD}"

    def get_nombre(self, obj) -> str:
        """Nombre completo de quien recibió el documento."""
        return obj.datos.get("nombre", "")

    def get_detalles(self, obj) -> list[dict[str, str]]:
        """Datos de la hoja (sin el plan de estudios, que no sirve para comparar)."""
        return detalles_de(obj, con_plan=False)


class VerificacionSerializer(serializers.Serializer):
    """Respuesta pública de verificación por código."""

    encontrado = serializers.BooleanField()
    estado = serializers.ChoiceField(
        choices=["vigente", "cancelado", "alterado", "no_encontrado"]
    )
    valido = serializers.BooleanField()
    documento = DocumentoPublicoSerializer(allow_null=True)
