"""Quiénes son profesores de tiempo completo (PTC) y las evidencias que guardan."""

from django.db import models

from constancias.models import Empleado


class Ptc(models.Model):
    """Un empleado que es PTC: los de la lista arman aquí sus convocatorias."""

    empleado = models.OneToOneField(
        Empleado, on_delete=models.CASCADE, primary_key=True, related_name="ptc"
    )

    def __str__(self):
        return self.empleado.nombre


class Tipo(models.TextChoices):
    """Qué es cada evidencia, con las palabras de las convocatorias."""

    NOMBRAMIENTO = "nombramiento", "Nombramiento como PTC"
    MAESTRIA = "maestria", "Título o cédula de maestría"
    DOCTORADO = "doctorado", "Título o cédula de doctorado"
    INVESTIGA = "investiga", "Constancia de que haces investigación en la Universidad"
    HORAS = "horas", "Constancia de horas frente a grupo"
    PLANEACION = "planeacion", "Carta descriptiva y planeación de una materia"
    ACTAS = "actas", "Actas de evaluación de tus materias"
    OPINION = "opinion", "Evaluación que te hicieron los alumnos"
    CURSO = "curso", "Curso que tomaste para actualizarte"
    IMPARTIDO = "impartido", "Curso, taller o diplomado que diste"
    ARTICULO = "articulo", "Artículo arbitrado o indexado"
    LIBRO = "libro", "Libro"
    CAPITULO = "capitulo", "Capítulo de libro"
    MEMORIA = "memoria", "Memoria en extenso de un congreso"
    TECNOLOGIA = "tecnologia", "Prototipo, software o desarrollo tecnológico"
    PROPIEDAD = "propiedad", "Patente u otro registro de propiedad intelectual"
    TRANSFERENCIA = "transferencia", "Transferencia de tecnología"
    INFORME = "informe", "Informe técnico con el aval de quien lo recibió"
    DIDACTICO = "didactico", "Material didáctico, blog, pódcast o nota de difusión"
    TUTORIA = "tutoria", "Tutoría de alumnos"
    TESIS = "tesis", "Dirección o codirección de tesis"
    REVISOR = "revisor", "Revisión, asesoría o jurado de tesis"
    CONCURSO = "concurso", "Preparar alumnos para un evento o concurso"
    COLEGIADO = "colegiado", "Comité, consejo o academia"
    PLAN = "plan", "Diseño o actualización de un plan de estudios"
    PROYECTO = "proyecto", "Proyecto de investigación"
    VINCULACION = "vinculacion", "Vinculación o convenio con otra institución"
    EVENTO = "evento", "Organizar un evento, curso o seminario"
    COORDINACION = "coordinacion", "Coordinación u otro cargo académico"
    DICTAMEN = "dictamen", "Evaluar publicaciones, programas o proyectos"
    PONENCIA = "ponencia", "Ponencia en un congreso"
    DIVULGACION = "divulgacion", "Divulgación en medios, ferias o museos"


# Para elegirla sin leer las 32.
AREAS = (
    (
        "Tus documentos",
        (Tipo.NOMBRAMIENTO, Tipo.MAESTRIA, Tipo.DOCTORADO, Tipo.INVESTIGA),
    ),
    (
        "Docencia",
        (
            Tipo.HORAS,
            Tipo.PLANEACION,
            Tipo.ACTAS,
            Tipo.OPINION,
            Tipo.CURSO,
            Tipo.IMPARTIDO,
        ),
    ),
    (
        "Producción",
        (
            Tipo.ARTICULO,
            Tipo.LIBRO,
            Tipo.CAPITULO,
            Tipo.MEMORIA,
            Tipo.TECNOLOGIA,
            Tipo.PROPIEDAD,
            Tipo.TRANSFERENCIA,
            Tipo.INFORME,
            Tipo.DIDACTICO,
        ),
    ),
    ("Alumnos", (Tipo.TUTORIA, Tipo.TESIS, Tipo.REVISOR, Tipo.CONCURSO)),
    (
        "Gestión y vinculación",
        (
            Tipo.COLEGIADO,
            Tipo.PLAN,
            Tipo.PROYECTO,
            Tipo.VINCULACION,
            Tipo.EVENTO,
            Tipo.COORDINACION,
            Tipo.DICTAMEN,
        ),
    ),
    ("Divulgación", (Tipo.PONENCIA, Tipo.DIVULGACION)),
)
# Duran: tienen un día en que terminaron, o siguen.
DURAN = frozenset(
    {Tipo.INVESTIGA, Tipo.HORAS, Tipo.TUTORIA, Tipo.TESIS, Tipo.REVISOR, Tipo.CONCURSO}
    | set(AREAS[4][1])
)


class Evidencia(models.Model):
    """Un papel de un PTC: qué es, de cuándo y su PDF."""

    empleado = models.ForeignKey(
        Empleado, on_delete=models.PROTECT, related_name="evidencias"
    )
    tipo = models.CharField(max_length=15, choices=Tipo.choices)
    nombre = models.CharField(max_length=200)
    fecha = models.DateField()  # cuándo se publicó, se dio o empezó
    termino = models.DateField(null=True, blank=True)  # de las que duran: vacío, sigue
    # shortcut: el PDF va en la base y en cada respaldo; pasar los archivos a disco si
    # entre todos los PTC llegan a pesar varios GB.
    archivo = models.BinaryField()
    subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return self.nombre
