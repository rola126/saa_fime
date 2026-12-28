"""Las materias de cada plan, los grupos del semestre, quién las da, cuándo y dónde."""

from django.conf import settings
from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models
from django.db.models.functions import Upper

from constancias.models import Alumno, Empleado, PlanEstudios
from constancias.pdf import texto_de
from constancias.periodos import SEMESTRE

SEMANAS = 16  # de clase en un semestre, si no se dice otra cosa
HORAS_MAXIMAS = 20  # a la semana, de teoría o de práctica
# Cada hora de clase es de 50 minutos (lo dijo la persona).
# shortcut: van seguidas desde las 7:00, sin receso; si no, se cambia aquí y en `tramo`.
MINUTOS, ENTRADA, CLASES_AL_DIA = 50, 7 * 60, 17
# Con V, las vacaciones que siguen: «2027-1V» es el verano de 2027. Va aparte del
# semestre, así lo de uno no choca con lo del otro.
PERIODO = r"^20\d{2}-[12]V?$"


class Materia(models.Model):
    """Una materia de un plan, con sus horas a la semana."""

    plan = models.ForeignKey(
        PlanEstudios, on_delete=models.PROTECT, related_name="materias"
    )
    clave = models.CharField(max_length=20)
    nombre = models.CharField(max_length=160)
    semestre = models.PositiveSmallIntegerField()
    horas_teoria = models.PositiveSmallIntegerField("horas de teoría (HT)", default=0)
    horas_practica = models.PositiveSmallIntegerField(
        "horas de práctica (HP)", default=0
    )
    optativa = models.BooleanField(default=False)
    # La comparten las que son la misma en otros planes: una de cada plan.
    equivalencia = models.UUIDField(null=True, db_index=True)
    # Una persona ya vio las que se llaman igual en otro plan y dijo si son la misma.
    revisada = models.BooleanField(default=False)
    # Dónde puede ser su práctica; vacío, en cualquier aula, como la teoría.
    laboratorios = models.ManyToManyField("Salon", blank=True, related_name="+")
    # Lo más que puede ir seguida; vacío, según sus horas (``lo_mas_seguidas``).
    seguidas = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["semestre", "clave"]
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "clave"], name="materia_unica_por_plan"
            ),
            models.UniqueConstraint(
                fields=["plan", "equivalencia"], name="una_equivalente_por_plan"
            ),
        ]

    def __str__(self):
        return f"{self.clave} {self.nombre}"

    @property
    def horas(self) -> int:
        """Las que se dan a la semana."""
        return self.horas_teoria + self.horas_practica

    @property
    def lo_mas_seguidas(self) -> int:
        """Las que pueden ir juntas un día: 2 o 3, o más si es de muchas horas."""
        return self.seguidas or max(2, -(-self.horas // 2))


class Turno(models.Model):
    """De qué clase a qué clase del día va un turno; pueden encimarse un rato."""

    nombre = models.CharField(max_length=30)
    desde = models.PositiveSmallIntegerField()
    hasta = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["desde", "hasta"]
        constraints = [
            models.UniqueConstraint(Upper("nombre"), name="turno_una_sola_vez"),
        ]

    def __str__(self):
        return self.nombre


class Grupo(models.Model):
    """Un grupo de un semestre; las materias que lleva son sus clases."""

    periodo = models.CharField(max_length=7, validators=[RegexValidator(PERIODO)])
    plan = models.ForeignKey(PlanEstudios, on_delete=models.PROTECT, related_name="+")
    semestre = models.PositiveSmallIntegerField()
    nombre = models.CharField(max_length=30)
    # Es de una sola materia con costo, y la toman juntos los de todas sus carreras.
    # shortcut: un grupo por materia; si se necesitan dos, hay que repartir alumnos.
    encuesta = models.ForeignKey(
        "Encuesta", on_delete=models.PROTECT, null=True, related_name="grupos"
    )
    # Los que se esperan, para que quepan en el salón.
    alumnos = models.PositiveSmallIntegerField(null=True, blank=True)
    # Vacío: al armar el horario se pone en el que mejor acomode.
    turno = models.ForeignKey(
        Turno, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["plan__carrera__nombre", "plan__clave", "semestre", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["periodo", "plan", "semestre", "nombre"],
                name="grupo_unico_por_semestre",
            ),
        ]

    def __str__(self):
        siglas = self.plan.carrera.siglas or self.plan.carrera.nombre
        return f"{siglas} {self.semestre}.º {self.nombre}"


class Clase(models.Model):
    """Una materia que lleva un grupo, y quién la da; vacío, nadie todavía."""

    grupo = models.ForeignKey(Grupo, on_delete=models.PROTECT, related_name="clases")
    materia = models.ForeignKey(
        Materia, on_delete=models.PROTECT, related_name="clases"
    )
    docente = models.ForeignKey(
        Empleado,
        on_delete=models.PROTECT,
        related_name="clases",
        null=True,
        blank=True,
    )
    # Lo eligió el sistema: al volver a armar puede cambiarlo.
    docente_automatico = models.BooleanField(default=False)

    class Meta:
        ordering = ["materia__optativa", "materia__semestre", "materia__clave"]
        constraints = [
            models.UniqueConstraint(
                fields=["grupo", "materia"], name="un_docente_por_materia_y_grupo"
            ),
        ]

    def __str__(self):
        return f"{self.materia} en {self.grupo}"


class Salon(models.Model):
    """Dónde se da una clase. El que ya tuvo clases no se borra: se deja de usar."""

    class Tipo(models.TextChoices):
        """Los de su sistema de horarios."""

        AULA = "aula", "Aula"
        LABORATORIO = "laboratorio", "Laboratorio"
        COMPUTO = "computo", "Cómputo"

    nombre = models.CharField(max_length=60)
    tipo = models.CharField(max_length=12, choices=Tipo, default=Tipo.AULA)
    lugares = models.PositiveSmallIntegerField(null=True, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "nombre"]
        constraints = [
            models.UniqueConstraint(Upper("nombre"), name="salon_una_sola_vez"),
        ]

    def __str__(self):
        return self.nombre


class Hora(models.Model):
    """Una hora de clase (50 minutos) a la semana; el salón puede ir después."""

    class Dia(models.IntegerChoices):
        """De lunes a sábado."""

        LUNES = 1, "Lunes"
        MARTES = 2, "Martes"
        MIERCOLES = 3, "Miércoles"
        JUEVES = 4, "Jueves"
        VIERNES = 5, "Viernes"
        SABADO = 6, "Sábado"

    clase = models.ForeignKey(Clase, on_delete=models.PROTECT, related_name="horas")
    dia = models.PositiveSmallIntegerField(choices=Dia)
    numero = models.PositiveSmallIntegerField(
        "qué clase del día es",
        validators=[MinValueValidator(1), MaxValueValidator(CLASES_AL_DIA)],
    )
    salon = models.ForeignKey(
        Salon, on_delete=models.PROTECT, related_name="horas", null=True, blank=True
    )
    # La puso el sistema: al volver a armar puede moverla. Lo hecho a mano se respeta.
    automatica = models.BooleanField(default=False)

    class Meta:
        ordering = ["dia", "numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["clase", "dia", "numero"], name="una_vez_a_esa_hora"
            ),
        ]

    def __str__(self):
        return f"{self.clase}, {self.get_dia_display()} de {tramo(self.numero)}"


class Docencia(models.Model):
    """Lo que hace falta de un docente para armar el horario.

    Cada hora de la semana se guarda como ``dia * 100 + numero``: 103 es el lunes, la
    tercera clase del día.
    """

    empleado = models.OneToOneField(
        Empleado, on_delete=models.CASCADE, related_name="docencia"
    )
    horas_maximas = models.PositiveSmallIntegerField(null=True, blank=True)
    no_puede = models.JSONField(default=list, blank=True)
    prefiere = models.JSONField(default=list, blank=True)  # se busca, no se obliga

    def __str__(self):
        return f"Docencia de {self.empleado}"


class MateriaDeDocente(models.Model):
    """Una materia que da un docente; también da sus equivalentes."""

    docencia = models.ForeignKey(
        Docencia, on_delete=models.CASCADE, related_name="materias"
    )
    materia = models.ForeignKey(Materia, on_delete=models.CASCADE, related_name="+")
    # De cuántas horas seguidas la quiere; vacío, como mejor acomode. No se obliga.
    de_a = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["materia__nombre", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["docencia", "materia"], name="materia_una_vez_por_docente"
            ),
        ]

    def __str__(self):
        return f"{self.docencia.empleado} da {self.materia}"


class Armado(models.Model):
    """Cómo va el horario de un semestre: si se está armando y si ya se publicó."""

    periodo = models.CharField(
        max_length=6, unique=True, validators=[RegexValidator(SEMESTRE)]
    )
    sabado = models.BooleanField(default=False)
    empezo = models.DateTimeField(null=True, blank=True)
    termino = models.DateTimeField(null=True, blank=True)
    resultado = models.JSONField(default=dict, blank=True)
    publicado = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Horario de {self.periodo}"


class Encuesta(models.Model):
    """Aviso de que se abrirán materias con costo, y cuáles llevaría cada alumno."""

    class Tipo(models.TextChoices):
        """Durante el semestre, o al terminar: en verano o en invierno."""

        INTRASEMESTRAL = "intrasemestral", "Materias intrasemestrales"
        INTERSEMESTRAL = "intersemestral", "Materias intersemestrales"

    # Las intersemestrales son del semestre que acaba de terminar.
    periodo = models.CharField(max_length=6, validators=[RegexValidator(SEMESTRE)])
    tipo = models.CharField(max_length=14, choices=Tipo.choices)
    hasta = models.DateField()  # el último día para contestar
    # Para apuntarse a las que ya es seguro que se abren; vacío, todo el semestre.
    apuntarse_hasta = models.DateField(null=True, blank=True)
    empiezan = models.DateField(null=True, blank=True)  # el primer día de clases
    # Con qué se cobra cada materia; vacío, todavía no se sabe cuánto.
    concepto = models.ForeignKey(
        "pagos.Concepto",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Ya es seguro que se abren: van con todas sus equivalentes.
    se_abren = models.ManyToManyField(Materia, blank=True, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["periodo", "tipo"], name="encuesta_unica_por_semestre"
            ),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()}, {texto_de(self.van_en).lower()}"

    @property
    def van_en(self) -> str:
        """El semestre de sus clases o, en las intersemestrales, sus vacaciones."""
        entre = self.tipo == self.Tipo.INTERSEMESTRAL
        return f"{self.periodo}V" if entre else self.periodo


class Respuesta(models.Model):
    """Una materia que un alumno llevaría y, si ya se apuntó, lo que debe por ella."""

    encuesta = models.ForeignKey(
        Encuesta, on_delete=models.CASCADE, related_name="respuestas"
    )
    alumno = models.ForeignKey(
        Alumno, on_delete=models.PROTECT, related_name="materias_que_llevaria"
    )
    materia = models.ForeignKey(Materia, on_delete=models.PROTECT, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)
    # Vacío: solo dijo que la llevaría.
    adeudo = models.OneToOneField(
        "pagos.Adeudo", on_delete=models.PROTECT, null=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["encuesta", "alumno", "materia"], name="una_vez_por_materia"
            ),
        ]

    def __str__(self):
        return f"{self.alumno} llevaría {self.materia}"

    @property
    def situacion(self) -> str:
        """Cómo va su lugar, según su pago; vacío si no está apuntado."""
        a = self.adeudo
        if a is None or a.situacion == "cancelado":
            return ""
        if a.situacion in ("pagado", "condonado"):
            return "pagada"
        if a.ficha is None:
            return "por_pagar"
        por_validar = a.ficha.situacion == "por_rastrear"
        return "en_revision" if por_validar else "en_ficha"


def tramo(numero: int) -> str:
    """De qué hora a qué hora es esa clase del día: «7:50 a 8:40»."""
    empieza = ENTRADA + (numero - 1) * MINUTOS
    return " a ".join(f"{m // 60}:{m % 60:02}" for m in (empieza, empieza + MINUTOS))


def rango(desde: int, hasta: int) -> str:
    """De la entrada de una clase a la salida de otra: «7:00 a 12:50»."""
    return f"{tramo(desde).split(' a ')[0]} a {tramo(hasta).split(' a ')[1]}"


class Academia(models.Model):
    """Los docentes que se reúnen por área en un semestre, y quién los convoca.

    Cada semestre tiene la suya, porque sus miembros cambian: así se conserva quiénes
    eran en los anteriores.
    """

    periodo = models.CharField(max_length=6, validators=[RegexValidator(SEMESTRE)])
    nombre = models.CharField(max_length=120)
    coordina = models.ForeignKey(
        Empleado, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    miembros = models.ManyToManyField(Empleado, blank=True, related_name="academias")

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                "periodo", Upper("nombre"), name="academia_una_por_semestre"
            ),
        ]

    def __str__(self):
        return self.nombre


class Reunion(models.Model):
    """Una reunión de academia. Al pasar lista nace su minuta, con folio."""

    academia = models.ForeignKey(
        Academia, on_delete=models.PROTECT, related_name="reuniones"
    )
    fecha = models.DateField()
    desde = models.TimeField()
    hasta = models.TimeField()
    lugar = models.CharField(max_length=120)
    asunto = models.TextField(max_length=2000)
    cancelada = models.BooleanField(default=False)
    minuta = models.OneToOneField(
        "oficios.Minuta",
        on_delete=models.SET_NULL,
        null=True,
        related_name="reunion",
    )

    class Meta:
        ordering = ["fecha", "desde", "pk"]

    def __str__(self):
        return f"{self.academia}, {self.fecha}"

    @property
    def acta(self):
        """Su minuta; si la cancelaron en Oficios, es como si no hubiera."""
        cancelada = self.minuta and self.minuta.estado == "cancelada"
        return None if cancelada else self.minuta


class Asistente(models.Model):
    """Lo que dijo un docente de una reunión, y si al final fue."""

    reunion = models.ForeignKey(
        Reunion, on_delete=models.CASCADE, related_name="asistentes"
    )
    docente = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="+")
    va = models.BooleanField(null=True)  # vacío: no ha contestado
    fue = models.BooleanField(default=False)

    class Meta:
        ordering = ["docente__nombre", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["reunion", "docente"], name="una_respuesta_por_reunion"
            ),
        ]

    def __str__(self):
        return f"{self.docente} en {self.reunion}"


class PlazoDePlaneacion(models.Model):
    """Hasta cuándo se piden a los docentes las planeaciones de un semestre."""

    periodo = models.CharField(
        max_length=7, unique=True, validators=[RegexValidator(PERIODO)]
    )
    hasta = models.DateField()
    # Por las horas a la semana de cada materia, dan las que hay que planear.
    semanas = models.PositiveSmallIntegerField(
        default=SEMANAS, validators=[MinValueValidator(1), MaxValueValidator(30)]
    )

    def __str__(self):
        return self.periodo


class Planeacion(models.Model):
    """La carta descriptiva de una materia que da un docente, y su planeación."""

    docente = models.ForeignKey(
        Empleado, on_delete=models.PROTECT, related_name="planeaciones"
    )
    periodo = models.CharField(max_length=7, validators=[RegexValidator(PERIODO)])
    materia = models.ForeignKey(Materia, on_delete=models.PROTECT, related_name="+")
    objetivo = models.TextField(blank=True, max_length=3000)
    metodologia = models.TextField(blank=True, max_length=3000)
    evaluacion = models.JSONField(default=list)  # [{"que": "Tareas", "porciento": 20}]
    recursos = models.TextField(blank=True, max_length=3000)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["docente", "periodo", "materia"],
                name="una_planeacion_por_materia",
            ),
        ]

    def __str__(self):
        return f"{self.materia} de {self.docente}"


class HoraPlaneada(models.Model):
    """Lo que se hará en una hora de clase del semestre, contadas desde la primera."""

    planeacion = models.ForeignKey(
        Planeacion, on_delete=models.CASCADE, related_name="horas"
    )
    numero = models.PositiveSmallIntegerField()
    tema = models.TextField(blank=True, max_length=1000)
    objetivo = models.TextField(blank=True, max_length=1000)
    metodologia = models.TextField(blank=True, max_length=1000)
    evaluacion = models.TextField(blank=True, max_length=1000)
    recursos = models.TextField(blank=True, max_length=1000)

    class Meta:
        ordering = ["numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["planeacion", "numero"], name="una_vez_cada_hora_planeada"
            ),
        ]

    def __str__(self):
        return f"Hora {self.numero} de {self.planeacion}"


class DiasDeClase(models.Model):
    """De cuándo a cuándo se lleva la asistencia, y con cuánta tolerancia."""

    periodo = models.CharField(
        max_length=7, unique=True, validators=[RegexValidator(PERIODO)]
    )
    desde = models.DateField()
    hasta = models.DateField()
    tolerancia = models.PositiveSmallIntegerField(
        "minutos para llegar a tiempo",
        default=10,
        validators=[MaxValueValidator(MINUTOS)],
    )

    class Meta:
        ordering = ["-desde"]

    def __str__(self):
        return f"Clases de {self.periodo}"


class DiaDeClases(models.Model):
    """Un día que ya pasó, con las clases que tocaban según el horario de entonces.

    Así, si a medio semestre cambia el horario o el docente, lo anterior no se mueve.
    """

    curso = models.ForeignKey(
        DiasDeClase, on_delete=models.CASCADE, related_name="dias"
    )
    fecha = models.DateField(db_index=True)

    class Meta:
        ordering = ["fecha"]
        constraints = [
            models.UniqueConstraint(fields=["curso", "fecha"], name="un_dia_una_vez"),
        ]

    def __str__(self):
        return f"{self.fecha}"


class ClaseDelDia(models.Model):
    """La clase que un docente tenía que dar ese día."""

    dia = models.ForeignKey(
        DiaDeClases, on_delete=models.CASCADE, related_name="clases"
    )
    docente = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="+")
    inicio = models.TimeField()
    fin = models.TimeField()
    materia = models.CharField(max_length=200)
    grupos = models.CharField(max_length=300)
    salon = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["dia__fecha", "inicio", "docente__nombre", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["dia", "docente", "inicio"], name="una_clase_a_la_vez"
            ),
        ]

    def __str__(self):
        return f"{self.docente}, {self.materia}"


class Checador(models.Model):
    """El aparato de red, con su número de serie, o una pantalla con su clave.

    El aparato manda solo cada registro; la pantalla muestra un código que cambia.
    """

    nombre = models.CharField(max_length=80, unique=True)
    serie = models.CharField(max_length=20, unique=True, null=True, blank=True)
    # Solo su huella (SHA-256).
    clave = models.CharField(max_length=64, unique=True, null=True, blank=True)
    visto = models.DateTimeField(null=True, blank=True)
    desconocidos = models.JSONField(default=list)  # números que no son de nadie
    adelantado = models.BooleanField(default=False)  # mandó horas que no han llegado

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Celular(models.Model):
    """El celular con que checa cada quien: uno por persona, y solo sirve para eso."""

    empleado = models.OneToOneField(
        Empleado, on_delete=models.CASCADE, related_name="celular"
    )
    clave = models.CharField(max_length=64, unique=True)  # solo su huella (SHA-256)
    enlazado = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Celular de {self.empleado}"


class Registro(models.Model):
    """Alguien checó, y cómo se supo."""

    class Origen(models.TextChoices):
        """De dónde salió."""

        CELULAR = "celular", "Con su celular"
        RELOJ = "reloj", "Reloj checador"
        MANO = "mano", "Lo anotó otra persona"

    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="+")
    momento = models.DateTimeField(db_index=True)
    origen = models.CharField(max_length=8, choices=Origen)
    checador = models.ForeignKey(
        Checador, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    anoto = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ["momento"]
        constraints = [
            models.UniqueConstraint(
                fields=["empleado", "momento"], name="un_registro_a_la_vez"
            ),
        ]

    def __str__(self):
        return f"{self.empleado}, {self.momento}"


class Justificacion(models.Model):
    """Por qué no hay registro de esos días, y si se aceptó."""

    class Motivo(models.TextChoices):
        """Sin datos de salud: para eso basta «Permiso»."""

        OLVIDO = "olvido", "Di la clase, pero no me registré"
        COMISION = "comision", "Comisión de la Facultad"
        PERMISO = "permiso", "Permiso"
        REPUSE = "repuse", "La repuse otro día"
        OTRO = "otro", "Otro motivo"

    class Estado(models.TextChoices):
        """En qué va."""

        PENDIENTE = "pendiente", "Por revisar"
        ACEPTADA = "aceptada", "Aceptada"
        RECHAZADA = "rechazada", "No aceptada"

    docente = models.ForeignKey(
        Empleado, on_delete=models.PROTECT, related_name="justificaciones"
    )
    desde = models.DateField()
    hasta = models.DateField()
    motivo = models.CharField(max_length=8, choices=Motivo)
    nota = models.CharField(max_length=300, blank=True)
    estado = models.CharField(
        max_length=9, choices=Estado, default=Estado.PENDIENTE, db_index=True
    )
    respuesta = models.CharField(max_length=300, blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    resolvio = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ["-desde", "-pk"]

    def __str__(self):
        return f"{self.docente}, {self.desde}"
