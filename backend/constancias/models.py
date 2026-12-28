"""Modelos del dominio: carreras, tipos de documento, alumnos y documentos."""

import hashlib
import re
import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import connection, models, transaction
from django.utils import timezone

# Variables que el sistema ya llena; un campo propio no puede usar estas claves.
CLAVES_RESERVADAS = {
    "matricula", "nombre", "carrera", "plan", "duracion", "folio", "fecha",
    "institucion", "dependencia", "unidad", "rango_fechas",
    "expediente", "puesto", "fecha_ingreso", "fecha_relacion_laboral", "antiguedad",
}  # fmt: skip

# Lo que el sistema pone en los documentos de empleados, además del nombre.
DATOS_DE_EMPLEADO = (
    ("expediente", "Expediente"),
    ("puesto", "Puesto"),
    ("fecha_ingreso", "Fecha de ingreso"),
    ("fecha_relacion_laboral", "Inicio de relación laboral"),
    ("antiguedad", "Antigüedad"),
)


ALFABETO_CODIGO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin 0/O ni 1/I/L (se confunden)
LARGO_CODIGO = 12
MAX_TIPOS = 99  # el número de tipo tiene dos dígitos


def nuevo_codigo():
    """Código aleatorio de verificación (≈59 bits: no se puede adivinar)."""
    return "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(LARGO_CODIGO))


def formatear_codigo(codigo):
    """``ABCDEFGHJKMN`` -> ``ABCD-EFGH-JKMN``."""
    return "-".join(codigo[i : i + 4] for i in range(0, len(codigo), 4))


def normalizar_codigo(texto):
    """Acepta el código con guiones, espacios o minúsculas: ``abcd-efgh-jkmn``."""
    return "".join(c for c in texto.upper() if c.isalnum())


class Carrera(models.Model):
    """Carrera del catálogo (lista precargada que elige la secretaria)."""

    nombre = models.CharField(max_length=200, unique=True)
    siglas = models.CharField(max_length=10, blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.siglas} - {self.nombre}" if self.siglas else self.nombre


class PlanEstudios(models.Model):
    """Plan de estudios de una carrera; de él sale la duración en semestres.

    Un plan que ya no recibe alumnos nuevos se deja activo mientras haya
    alumnos en curso, para poder seguir expidiéndoles documentos.
    """

    carrera = models.ForeignKey(
        Carrera, on_delete=models.CASCADE, related_name="planes"
    )
    clave = models.CharField(max_length=20, help_text="Ej. 966, A05.")
    duracion_semestres = models.PositiveSmallIntegerField(
        "duración (semestres)",
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["carrera__nombre", "clave"]
        verbose_name = "plan de estudios"
        verbose_name_plural = "planes de estudios"
        constraints = [
            models.UniqueConstraint(
                fields=["carrera", "clave"], name="plan_unico_por_carrera"
            )
        ]

    def __str__(self):
        return f"{self.carrera} · plan {self.clave} ({self.duracion_semestres} sem.)"


class Puesto(models.Model):
    """Puesto de la Facultad y quién lo ocupa; cada documento elige quién firma."""

    cargo = models.CharField("puesto", max_length=200)  # se imprime bajo la firma
    nombre = models.CharField(max_length=120, blank=True)  # vacío = solo el puesto
    es_director = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["id"]
        verbose_name = "puesto y firmante"
        verbose_name_plural = "puestos y firmantes"

    def __str__(self):
        return f"{self.cargo} — {self.nombre}" if self.nombre else self.cargo


class TipoDocumento(models.Model):
    """Plantilla de documento. El administrador puede crear nuevos tipos."""

    class Formato(models.TextChoices):
        """Aspecto de la hoja."""

        OFICIAL = "oficial", "Oficial: texto formal, con la validación al pie"
        SENCILLO = (
            "sencillo",
            "Sencillo: texto corto y letra grande, con la validación debajo",
        )

    nombre = models.CharField(max_length=120, unique=True)
    formato = models.CharField(
        max_length=10,
        choices=Formato.choices,
        default=Formato.OFICIAL,
        help_text="Cómo se ve la hoja. Los documentos ya emitidos no cambian.",
    )
    folio_prefijo = models.CharField(
        "prefijo del folio",
        max_length=15,
        blank=True,
        validators=[
            RegexValidator(
                r"^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$",
                "Solo letras, números y guiones, sin espacios (ej. CE).",
            )
        ],
        help_text="Clave del área que expide, p. ej. CE: el folio queda CE-2026-00001, "
        "con su propio consecutivo. Vacío = los documentos salen sin folio. Los tipos "
        "con el mismo prefijo comparten consecutivo.",
    )
    puesto_firmante = models.ForeignKey(
        Puesto,
        verbose_name="quién firma",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tipos",
        help_text="Vacío = firma el Director de la Facultad.",
    )
    cuerpo = models.TextField(
        help_text="Texto del documento. Variables: {nombre} {matricula} {carrera} "
        "{duracion} {fecha} {folio} y la clave de cada campo propio, p. ej. "
        "{semestre}. Separa párrafos con una línea en blanco. Admite <b>negritas</b>. "
        "Un fragmento que solo debe salir si el campo se llenó se escribe así: "
        "[si:clave] texto con {clave} [/si]"
    )
    activo = models.BooleanField(default=True)
    lleva_pago = models.BooleanField(
        "lleva control de pago",
        default=True,
        help_text="Si se desmarca, al emitir no se pide el pago y el documento queda "
        "como «Sin costo» (p. ej. el justificante de faltas, que siempre es gratis).",
    )
    acepta_planes_inactivos = models.BooleanField(
        default=False,
        help_text="Permite emitir a alumnos de carreras o planes inactivos "
        "(p. ej. la constancia de terminación para egresados).",
    )
    para_bajas = models.BooleanField(
        "para quien causó baja",
        default=False,
        help_text="La constancia de estudios parciales: solo a quien no terminó.",
    )
    sin_adeudos = models.BooleanField(
        "solo si no debe nada",
        default=False,
        help_text="No se emite a quien deba algo, ni sin revisar lo que debía de "
        "antes (p. ej. la constancia de no adeudo).",
    )
    # Se emite a un empleado (por expediente) en lugar de a un alumno.
    para_empleados = models.BooleanField(default=False, editable=False)
    # Los alumnos lo pueden pedir en su página (módulo de solicitudes).
    en_linea = models.BooleanField(default=False)
    lleva_validacion = models.BooleanField(
        "lleva validación (QR y código)",
        default=True,
        help_text="Apagado, la hoja sale sin el recuadro de validación y se firma a "
        "mano.",
    )
    numero = models.PositiveSmallIntegerField(
        "número de tipo",
        unique=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(99)],
        help_text=(
            "Número que identifica este tipo de documento (01, 02…). Se asigna solo "
            "(déjalo en blanco); no se puede cambiar si ya hay documentos de este tipo."
        ),
    )

    class Meta:
        verbose_name = "tipo de documento"
        verbose_name_plural = "tipos de documento"
        ordering = ["numero"]

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        """Asigna el siguiente número libre y no deja cambiarlo si ya hay documentos."""
        self.folio_prefijo = self.folio_prefijo.strip().upper()
        if self.numero is None:
            ultimo = TipoDocumento.objects.aggregate(m=models.Max("numero"))["m"]
            self.numero = (ultimo or 0) + 1
            if self.numero > MAX_TIPOS:
                msg = f"Ya existen {MAX_TIPOS} tipos de documento."
                raise ValidationError(msg)
        elif self.pk:
            antes = (
                TipoDocumento.objects.filter(pk=self.pk)
                .values_list("numero", flat=True)
                .first()
            )
            if antes not in (None, self.numero) and self.documento_set.exists():
                msg = (
                    "El número de un tipo con documentos emitidos no se puede cambiar."
                )
                raise ValidationError(msg)
        super().save(*args, **kwargs)

    @property
    def clave(self):
        """El número de tipo con dos dígitos: ``01``."""
        return f"{self.numero:02d}"

    @property
    def para(self) -> str:
        """A quién se le emite, por su estado en el padrón: a un solo grupo."""
        if self.para_bajas:
            return Alumno.Estado.BAJA
        egresados = self.acepta_planes_inactivos
        return Alumno.Estado.EGRESADO if egresados else Alumno.Estado.ACTIVO

    @property
    def firmante(self) -> tuple[str, str]:
        """(nombre, cargo) que cierra el documento: el del tipo o el del Director."""
        puesto = self.puesto_firmante or Puesto.objects.filter(es_director=True).first()
        if puesto is None:  # base sin puestos: lo de la configuración
            return settings.FIRMANTE_NOMBRE, settings.FIRMANTE_CARGO
        return puesto.nombre, puesto.cargo


class CampoTipo(models.Model):
    """Campo extra que la secretaria captura al emitir un tipo de documento."""

    class Tipo(models.TextChoices):
        """Tipos de dato soportados."""

        TEXTO = "texto", "Texto corto"
        PARRAFO = "parrafo", "Párrafo"
        FECHA = "fecha", "Fecha"
        MES_ANIO = "mes_anio", "Mes y año"
        CICLO = "ciclo", "Ciclo escolar (enero – junio o agosto – diciembre)"
        NUMERO = "numero", "Número"
        PROMEDIO = "promedio", "Promedio (de 0 a 100, hasta 2 decimales)"
        ANIO = "anio", "Año (4 dígitos)"
        ELECCION = "eleccion", "Elegir de una lista"
        SEMESTRE = "semestre", "Semestre (1 hasta la duración de la carrera)"
        PERIODO = "periodo", "Periodo escolar (se calcula con la fecha de expedición)"
        VACACIONES = "vacaciones", "Periodo vacacional (lo define el administrador)"

    tipo_documento = models.ForeignKey(
        TipoDocumento, on_delete=models.CASCADE, related_name="campos"
    )
    clave = models.CharField(
        max_length=40, help_text="Nombre de la variable en el texto: {clave}."
    )
    etiqueta = models.CharField(max_length=120)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.TEXTO)
    opciones = models.TextField(
        blank=True, help_text="Solo para «Elegir de una lista»: una opción por línea."
    )
    requerido = models.BooleanField(default=True)
    valor_inicial = models.CharField(
        max_length=200,
        blank=True,
        help_text=(
            "Texto que aparece ya escrito al emitir; la secretaria puede cambiarlo o, "
            "si el campo no es obligatorio, borrarlo para omitirlo. También se usa en "
            "los documentos emitidos antes de que existiera este campo."
        ),
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["tipo_documento", "clave"], name="clave_unica_por_tipo"
            )
        ]

    def __str__(self):
        return f"{self.tipo_documento}: {self.clave}"

    def lista_opciones(self) -> list[str]:
        """Opciones de un campo de tipo lista, sin líneas vacías."""
        return [o.strip() for o in self.opciones.splitlines() if o.strip()]

    def clean(self):
        """Valida la clave, que no choque con las del sistema, y las opciones."""
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", self.clave or ""):
            raise ValidationError(
                {"clave": "Usa minúsculas, números y guion bajo; empieza con letra."}
            )
        if self.clave in CLAVES_RESERVADAS:
            raise ValidationError({"clave": "Esa clave la usa el sistema."})
        if self.tipo == self.Tipo.ELECCION and len(self.lista_opciones()) < 2:  # noqa: PLR2004
            raise ValidationError({"opciones": "Escribe al menos dos opciones."})


# Código de «Estatus» del padrón → situación académica del documento.
SITUACION_DE_ESTATUS = {"AR": "regular", "AI": "irregular"}


class Alumno(models.Model):
    """Alumno al que se le expiden documentos.

    Los datos de ``correo`` a ``nombre_padron`` vienen del padrón de estudiantes
    (``constancias.padron``); la carrera y el plan los elige quien emite.
    """

    class Estado(models.TextChoices):
        """Dónde está el alumno según el padrón de estudiantes."""

        ACTIVO = "activo", "Activo"
        EGRESADO = "egresado", "Egresado"
        BAJA = "baja", "Baja"
        POR_CLASIFICAR = "por_clasificar", "Inactivo, por clasificar"

    matricula = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=200)
    carrera = models.CharField(max_length=200)  # nombre de una Carrera del catálogo
    plan = models.CharField(max_length=20, blank=True)  # clave de su PlanEstudios
    correo = models.EmailField(blank=True)
    semestre = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Grado que trae el padrón."
    )
    estatus = models.CharField(
        max_length=10, blank=True, help_text="Código del padrón: AR, AI, NI…"
    )
    estado = models.CharField(
        max_length=15,
        choices=Estado.choices,
        default=Estado.ACTIVO,
        help_text="Activo = aparece en el último padrón de estudiantes.",
    )
    # El día que cambió de estado; vacío, sigue como llegó. Un activo que lo tiene es
    # que reingresó. Sirve para cobrarlo (``pagos.adeudos.sin_su_cobro``).
    cambio = models.DateField(null=True, editable=False)
    nombre_padron = models.CharField(
        max_length=200,
        blank=True,
        editable=False,
        help_text="Nombre como venía en el último padrón (para no pisar correcciones).",
    )

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.matricula} - {self.nombre}"

    @property
    def activo(self) -> bool:
        """Aparece en el último padrón de estudiantes."""
        return self.estado == self.Estado.ACTIVO

    @property
    def situacion(self) -> str:
        """``regular`` o ``irregular`` según el estatus; vacío si se ignora."""
        return SITUACION_DE_ESTATUS.get(self.estatus, "")


class PeriodoVacacional(models.Model):
    """Vacaciones que define el administrador; solo salen las validadas."""

    inicio = models.DateField("primer día")
    fin = models.DateField("último día")
    validado = models.BooleanField(default=False)

    class Meta:
        ordering = ["inicio"]
        verbose_name = "periodo vacacional"
        verbose_name_plural = "periodos vacacionales"

    def __str__(self):
        return f"{self.inicio:%d/%m/%Y} – {self.fin:%d/%m/%Y}"

    def clean(self):
        """El periodo no va al revés ni se encima con otro."""
        if not (self.inicio and self.fin):
            return
        if self.fin < self.inicio:
            raise ValidationError({"fin": "No puede ser anterior al primer día."})
        otros = PeriodoVacacional.objects.exclude(pk=self.pk)
        if otros.filter(inicio__lte=self.fin, fin__gte=self.inicio).exists():
            raise ValidationError({"fin": "Se encima con otro periodo ya registrado."})


class CargaPadron(models.Model):
    """Bitácora de cada vez que se subió el padrón de estudiantes."""

    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    archivo = models.CharField(max_length=200)
    ciclo = models.CharField(max_length=30, blank=True)
    fecha_del_padron = models.CharField(max_length=40, blank=True)
    nuevos = models.PositiveIntegerField(default=0)
    actualizados = models.PositiveIntegerField(default=0)
    sin_cambios = models.PositiveIntegerField(default=0)
    reactivados = models.PositiveIntegerField(default=0)
    desactivados = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "carga del padrón"
        verbose_name_plural = "cargas del padrón"

    def __str__(self):
        return f"Padrón {self.ciclo or '?'} · {self.fecha:%d/%m/%Y}"


class Empleado(models.Model):
    """Empleado de la Facultad; se carga con el machote de Excel."""

    expediente = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=200)
    fecha_ingreso = models.DateField("fecha de ingreso", null=True, blank=True)
    fecha_relacion_laboral = models.DateField(
        "inicio de relación laboral", null=True, blank=True
    )
    puesto = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.expediente} - {self.nombre}"


class PermisosBase(models.Model):
    """Lo que se le puede dar a una persona o a un grupo (ver ``acceso.modulos``).

    Todo nace apagado: lo que nadie dio, no se puede.
    """

    usa_tramites = models.BooleanField(default=False)
    usa_mantenimiento = models.BooleanField(default=False)
    usa_pagos = models.BooleanField(default=False)
    usa_solicitudes = models.BooleanField(default=False)
    usa_compras = models.BooleanField(default=False)
    usa_horarios = models.BooleanField(default=False)
    usa_docentes = models.BooleanField(default=False)
    usa_privacidad = models.BooleanField(default=False)
    # Incluye los tipos que se creen después; si no, solo los marcados.
    todos_los_documentos = models.BooleanField(default=False)
    documentos = models.ManyToManyField(TipoDocumento, blank=True, related_name="+")
    puede_cancelar = models.BooleanField(default=False)
    ve_todo = models.BooleanField(default=False)  # si no, solo lo que emite
    # Caja: el pago de los documentos de otros; para cobrarlos, también los ve.
    registra_pagos = models.BooleanField(default=False)
    ve_reportes = models.BooleanField(default=False)
    # Emitir y ver documentos de empleados (datos laborales).
    empleados = models.BooleanField(default=False)
    # Tipos de documento, vacaciones, y puestos y firmas, sin ser administrador.
    configura_tramites = models.BooleanField(default=False)
    # Control Escolar y Secretaría Académica: la carrera y el estado de los alumnos.
    lleva_alumnos = models.BooleanField(default=False)
    # Atender las fallas de todos; reportar y seguir las propias va con entrar.
    mantenimiento = models.BooleanField(default=False)
    # Aparte de hacer fichas: quien cobra no debería ser quien entrega.
    confirma_pagos = models.BooleanField(default=False)
    # Aparte de validar: quien cobra no debería ser quien coteja con el banco.
    concilia_pagos = models.BooleanField(default=False)
    # Lo que deben los alumnos: cargarlo, quitarlo y decir quién va al corriente.
    carga_adeudos = models.BooleanField(default=False)
    # Del secretario administrativo: cuántos días hay para pagar la cuota del ciclo.
    pone_plazo = models.BooleanField(default=False)
    # También suyo, y aparte: qué se cobra y cuánto cuesta.
    pone_precios = models.BooleanField(default=False)
    # Lo que entra y sale de la cuenta y lo que no cuadra, sin poder cambiar nada.
    ve_cuentas = models.BooleanField(default=False)
    # Hacer las órdenes; pedir lo que hace falta va con entrar.
    maneja_compras = models.BooleanField(default=False)
    # Aparte de hacer órdenes: quien pide no debería ser quien autoriza.
    autoriza_compras = models.BooleanField(default=False)
    # Materias, grupos, salones y horarios; verlos va con entrar.
    arma_horarios = models.BooleanField(default=False)
    # Lo de todos los docentes: verlo y coordinarlo; lo suyo va con entrar.
    ve_docentes = models.BooleanField(default=False)
    coordina_docentes = models.BooleanField(default=False)
    # La asistencia de los docentes: verla, anotarla, justificar y poner checadores.
    lleva_asistencia = models.BooleanField(default=False)
    # Laboratorios: prestar y recibir herramienta; administrar material y adeudos.
    usa_laboratorios = models.BooleanField(default=False)
    maneja_laboratorios = models.BooleanField(default=False)
    # Calendario y avisos oficiales; publicar fechas y avisos.
    usa_comunicacion = models.BooleanField(default=False)
    publica_comunicacion = models.BooleanField(default=False)
    # Capacitación y certificaciones del personal; administrar y exportar Excel.
    usa_capacitacion = models.BooleanField(default=False)
    maneja_capacitacion = models.BooleanField(default=False)
    # Atención: dudas, quejas y sugerencias con folio; atender y responder.
    usa_atencion = models.BooleanField(default=False)
    atiende_atencion = models.BooleanField(default=False)
    # Tablero de la dirección: indicadores consolidados e informe ejecutivo PDF.
    usa_tablero = models.BooleanField(default=False)
    # Extracurriculares: proponer y pasar lista; coordinar/aprobar; liberar AE1-AE6.
    usa_extracurriculares = models.BooleanField(default=False)
    coordina_extracurriculares = models.BooleanField(default=False)
    libera_extracurriculares = models.BooleanField(default=False)
    # Oficios y minutas: consultar y actualizar sus acuerdos; gestionar todo.
    usa_oficios = models.BooleanField(default=False)
    maneja_oficios = models.BooleanField(default=False)
    # Reservas: ver disponibilidad y apartar; catálogo, autorizar, entregar y Excel.
    usa_reservas = models.BooleanField(default=False)
    maneja_reservas = models.BooleanField(default=False)
    # Evidencias de PTC: guardar las suyas; ver las de todos y qué les falta.
    usa_evidencias = models.BooleanField(default=False)
    ve_evidencias = models.BooleanField(default=False)
    # Contabilidad: consultar; operar/clasificar/cerrar; autorizar/reabrir.
    usa_contabilidad = models.BooleanField(default=False)
    maneja_contabilidad = models.BooleanField(default=False)
    autoriza_contabilidad = models.BooleanField(default=False)
    # Badges (Open Badges 3.0): consultar; crear insignias, emitir y revocar.
    usa_badges = models.BooleanField(default=False)
    maneja_badges = models.BooleanField(default=False)
    # Cursos y diplomados (LMS): entrar; gestionar cursos, revisiones y constancias.
    usa_cursos = models.BooleanField(default=False)
    maneja_cursos = models.BooleanField(default=False)

    class Meta:
        abstract = True


class GrupoPermisos(PermisosBase):
    """Permisos que comparten varias personas, como «Secretarias»."""

    nombre = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Permisos(PermisosBase):
    """Lo propio de quien no es administrador: se suma, o se quita, a sus grupos."""

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="permisos"
    )
    grupos = models.ManyToManyField(GrupoPermisos, blank=True, related_name="miembros")
    # Lo que esta persona no puede aunque lo dé su grupo: quitar gana siempre.
    quitados = models.JSONField(default=list, blank=True)  # nombres de INTERRUPTORES
    documentos_quitados = models.ManyToManyField(
        TipoDocumento, blank=True, related_name="+"
    )

    class Meta:
        verbose_name_plural = "permisos"

    def __str__(self):
        return f"Permisos de {self.usuario}"

    def _marcados(self):
        """Tipos marcados uno por uno, suyos o de sus grupos, sin los quitados."""
        if not self.pk:  # nadie le ha dado nada todavía
            return TipoDocumento.objects.none()
        return TipoDocumento.objects.filter(
            models.Q(pk__in=self.documentos.values("pk"))
            | models.Q(pk__in=self.grupos.values("documentos"))
        ).exclude(pk__in=self.documentos_quitados.values("pk"))

    def puede_emitir(self, tipo) -> bool:
        """Puede emitir documentos de ese tipo."""
        if tipo.para_empleados:
            return self.empleados
        if not self.todos_los_documentos:
            return self._marcados().filter(pk=tipo.pk).exists()
        # Sin ``pk`` es el administrador, a quien no se le quita nada.
        return not (self.pk and self.documentos_quitados.filter(pk=tipo.pk).exists())

    @property
    def emite_algo(self) -> bool:
        """Tiene al menos un documento que emitir."""
        activos = TipoDocumento.objects.filter(activo=True)
        if self.empleados and activos.filter(para_empleados=True).exists():
            return True
        return (
            self.todos_los_documentos
            or self._marcados().filter(activo=True, para_empleados=False).exists()
        )

    def filtrar(self, documentos, usuario):
        """De esos documentos, los que quien tiene estos permisos puede ver."""
        if not (self.ve_todo or self.registra_pagos):
            documentos = documentos.filter(emitido_por=usuario)
        if not self.empleados:
            documentos = documentos.filter(empleado__isnull=True)
        return documentos


# Los permisos de sí o no; aparte van los tipos de documento marcados uno por uno.
INTERRUPTORES = [
    campo.name
    for campo in Permisos._meta.local_fields
    if isinstance(campo, models.BooleanField)
]


def permisos_propios(usuario) -> Permisos:
    """Lo que se le dio a la persona, sin contar sus grupos."""
    return Permisos.objects.filter(usuario=usuario).first() or Permisos()


def permisos_de(usuario) -> Permisos:
    """Lo que puede hacer: el administrador, todo; los demás, lo suyo y lo del grupo.

    Lo que se le quitó a la persona no lo puede, aunque lo dé su grupo.
    """
    if usuario.is_staff:
        return Permisos(**dict.fromkeys(INTERRUPTORES, True))
    permisos = permisos_propios(usuario)
    if permisos.pk:
        for grupo in permisos.grupos.all():
            for campo in INTERRUPTORES:
                if getattr(grupo, campo):
                    setattr(permisos, campo, True)
        for campo in permisos.quitados:
            setattr(permisos, campo, False)
    return permisos


class Documento(models.Model):
    """Documento emitido, con su huella digital y su control de pago."""

    class Pago(models.TextChoices):
        """Estados posibles del pago."""

        PAGADO = "pagado", "Pagado"
        PENDIENTE = "pendiente", "No pagado"
        BECA = "beca", "Beca"
        GRATIS = "gratis", "Sin costo"  # solo para tipos que no llevan pago

    # Nulo = su tipo no tiene prefijo (varios nulos no chocan con «unique»).
    folio = models.CharField(  # noqa: DJ001
        max_length=30, unique=True, null=True, editable=False
    )
    tipo = models.ForeignKey(TipoDocumento, on_delete=models.PROTECT)
    # Nombre con que se emitió (es parte del sello): renombrar el tipo no lo cambia.
    tipo_nombre = models.CharField(max_length=120, blank=True, editable=False)
    # Cada documento es de un alumno o de un empleado.
    alumno = models.ForeignKey(Alumno, on_delete=models.PROTECT, null=True, blank=True)
    empleado = models.ForeignKey(
        Empleado,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="documentos",
    )
    # Si la hoja salió con el recuadro de validación (QR y código).
    con_validacion = models.BooleanField(default=True, editable=False)
    # Instantánea de todos los datos al emitir (no cambia si el alumno cambia).
    datos = models.JSONField(default=dict, editable=False)
    emitido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fecha = models.DateTimeField(default=timezone.now, editable=False)

    estado_pago = models.CharField(
        max_length=10, choices=Pago.choices, default=Pago.PENDIENTE
    )
    recibo = models.CharField("folio de recibo", max_length=60, blank=True)
    observaciones = models.TextField(blank=True)

    # Código no adivinable que va en el QR y se escribe en la hoja (12 caracteres).
    codigo = models.CharField(max_length=12, unique=True, editable=False)
    huella = models.CharField(max_length=64, editable=False)  # SHA-256 de los datos
    # SHA-256 del PDF exacto que se entregó: detecta si el PDF guardado fue tocado.
    huella_pdf = models.CharField(
        max_length=64, blank=True, db_index=True, editable=False
    )
    # SHA-256 de la fotografía con que se emitió; vacío si el documento no lleva foto.
    huella_foto = models.CharField(max_length=64, blank=True, editable=False)
    # Sello HMAC-SHA256 con SELLO_CLAVE; vacío si no estaba configurada al emitir.
    sello_hmac = models.CharField(max_length=64, blank=True, editable=False)
    cancelado = models.BooleanField(default=False)
    motivo_cancelacion = models.CharField(max_length=200, blank=True)
    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.PROTECT,
        related_name="+",
    )
    sincronizado = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return self.folio or self.codigo_visible

    @property
    def nombre_de_tipo(self) -> str:
        """El que dice la hoja: el del día en que se emitió."""
        return self.tipo_nombre or self.tipo.nombre

    @property
    def archivo_pdf(self) -> str:
        """Nombre con que se descarga o se adjunta."""
        return f"{self.folio or self.codigo}.pdf"

    @property
    def pdf_disponible(self) -> bool:
        """El PDF solo se entrega si no está cancelado y no está «No pagado»."""
        return not self.cancelado and self.estado_pago != self.Pago.PENDIENTE

    @property
    def tiene_foto(self) -> bool:
        """Indica si el documento se emitió con la fotografía del interesado."""
        return bool(self.huella_foto)

    @staticmethod
    def siguiente_folio(tipo):
        """Siguiente folio del año (p. ej. ``CE-2026-00001``) o ``None`` sin prefijo.

        El prefijo es el del tipo de documento (su área: Secretaría Académica,
        Control Escolar…); sin él el documento no lleva folio. Cada prefijo lleva su
        propio consecutivo, que reinicia cada año; los tipos que comparten prefijo
        comparten consecutivo.

        Dos emisiones a la vez nunca deben recibir el mismo folio: se toma un candado
        por prefijo y año que se suelta al terminar la transacción de la emisión, así la
        segunda espera a que la primera guarde su documento y cuenta uno más. Debe
        llamarse dentro de esa transacción.
        """
        if not tipo.folio_prefijo:
            return None
        anio = timezone.localdate().year  # coherente con la fecha impresa
        base = f"{tipo.folio_prefijo}-{anio}-"
        with transaction.atomic():
            clave = int.from_bytes(
                hashlib.sha256(base.encode()).digest()[:8], "big", signed=True
            )
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [clave])
            n = Documento.objects.filter(folio__startswith=base).count() + 1
        return f"{base}{n:05d}"

    @property
    def codigo_visible(self):
        """El código en grupos de cuatro para leerlo y teclearlo: ``ABCD-EFGH-JKMN``."""
        return formatear_codigo(self.codigo)


class ArchivoPdf(models.Model):
    """PDF exacto que se entregó al emitir el documento.

    Se guarda aparte para que las consultas de documentos nunca carguen los bytes.
    Editar después la plantilla no cambia lo ya emitido: el archivo es este.
    """

    documento = models.OneToOneField(
        Documento, on_delete=models.PROTECT, related_name="archivo", editable=False
    )
    contenido = models.BinaryField(editable=False)

    def __str__(self):
        return f"PDF de {self.documento_id}"


class FotoDocumento(models.Model):
    """Fotografía (JPEG ya recortada) con la que se emitió un documento.

    Va aparte, como el PDF, para que las consultas de documentos no carguen los
    bytes. Solo existe ligada a su documento: no es un expediente del alumno.
    """

    documento = models.OneToOneField(
        Documento, on_delete=models.PROTECT, related_name="foto", editable=False
    )
    imagen = models.BinaryField(editable=False)

    def __str__(self):
        return f"Foto de {self.documento_id}"
