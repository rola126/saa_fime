"""Qué pide cada convocatoria a la que entra un PTC, y qué le falta a cada quien.

De dónde sale cada regla:

- Perfil Deseable: convocatoria 2026 de la SEP (PRODEP, tipo superior).
- SNII: convocatoria 2026 y Criterios Específicos de Evaluación del 21 de abril de 2026,
  Anexo 1, área «Ingenierías y Desarrollo Tecnológico», perfil de ciencia básica.
- Estímulo docente: guías 2024 y 2026 y convocatoria 2025 de la UAdeC. No se leyeron
  completas: por eso solo lo indispensable «falta» y lo demás «suma puntos».

shortcut: las reglas están en el código, se revisan cuando salga cada convocatoria; si
cambian mucho de un año a otro, pasarlas a una pantalla de configuración.
"""

import io
import re
import tempfile
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import openpyxl
from django.db.models import BooleanField, Case, Q, Value, When
from django.utils import timezone

from capacitacion.models import RegistroCapacitacion
from constancias.models import Empleado
from constancias.reportes import _agregar
from horarios import academias, planeaciones, syllabus
from horarios.models import Academia, Grupo, Planeacion

from .models import DURAN, Evidencia, Tipo

POSGRADO = (Tipo.DOCTORADO, Tipo.MAESTRIA)
# Cuánto vale cada una como «artículo» para el SNII (artículo 7 de sus Criterios).
PRODUCCION_SNII = {
    Tipo.ARTICULO: 1,
    Tipo.CAPITULO: 1,
    Tipo.LIBRO: 4,
    Tipo.TECNOLOGIA: 1,
    Tipo.PROPIEDAD: 4,
    Tipo.TRANSFERENCIA: 4,
    Tipo.INFORME: 0.5,
}
DOCENCIA_SNII = (Tipo.HORAS, Tipo.IMPARTIDO)
DESARROLLO = (Tipo.PROYECTO, Tipo.PLAN, Tipo.VINCULACION, Tipo.COORDINACION)
COMUNIDAD = (
    *DOCENCIA_SNII,
    Tipo.TUTORIA,
    Tipo.TESIS,
    Tipo.REVISOR,
    *DESARROLLO,
    Tipo.DICTAMEN,
)
DIVULGACION = (Tipo.PONENCIA, Tipo.DIVULGACION, Tipo.DIDACTICO)
ALUMNOS = (Tipo.TUTORIA, Tipo.TESIS, Tipo.REVISOR, Tipo.CONCURSO)
GESTION = (
    Tipo.COLEGIADO,
    Tipo.PLAN,
    Tipo.PROYECTO,
    Tipo.VINCULACION,
    Tipo.EVENTO,
    Tipo.COORDINACION,
    Tipo.DICTAMEN,
)


@dataclass(frozen=True)
class Papel:
    """Una evidencia, la haya subido él o salga de otra parte del sistema."""

    tipo: str
    nombre: str
    fecha: date
    termino: date | None = None
    pk: int | None = None  # nulo: no la subió, y no se cambia aquí
    de: str = ""  # de dónde salió: «Planeación», «Capacitación» o «Academias»
    de_pk: int = 0

    def hasta(self) -> date:
        """Lo que dura y no ha terminado, sigue hoy."""
        if self.tipo in DURAN:
            return self.termino or max(self.fecha, timezone.localdate())
        return self.fecha


@dataclass(frozen=True)
class Requisito:
    """Cuántas de qué se piden, y de qué años respecto al de la convocatoria."""

    que: str
    tipos: tuple | dict  # con un diccionario, cuánto vale cada una
    cuantas: int = 1
    empieza: tuple[int, int] | None = None  # (3, 1): en los tres años anteriores
    abarca: tuple[int, int] | None = None  # que en esos años estuviera en curso
    por_anio: bool = False  # se cuentan los años que cubren, no los papeles
    suma: bool = False  # no es indispensable: da puntos
    nota: str = ""

    def sirven(self, papeles: list[Papel], anio: int) -> list[Papel]:
        """Los que cuentan para esto."""

        def cuenta(p: Papel) -> bool:
            if p.tipo not in self.tipos:
                return False
            if self.empieza and not (
                anio - self.empieza[0] <= p.fecha.year <= anio - self.empieza[1]
            ):
                return False
            return not self.abarca or (
                p.fecha.year <= anio - self.abarca[1]
                and p.hasta().year >= anio - self.abarca[0]
            )

        return [p for p in papeles if cuenta(p)]

    def lleva(self, sirven: list[Papel], anio: int) -> float:
        """Cuánto junta con esos papeles."""
        if isinstance(self.tipos, dict):
            return sum(self.tipos[p.tipo] for p in sirven)
        if not self.por_anio:
            return len(sirven)
        primero, ultimo = anio - self.abarca[0], anio - self.abarca[1]
        return len(
            {
                a
                for p in sirven
                for a in range(
                    max(primero, p.fecha.year), min(ultimo, p.hasta().year) + 1
                )
            }
        )

    def espera(self, anio: int) -> bool:
        """Es de un año que no ha empezado: todavía no se puede juntar."""
        return (
            self.abarca is not None
            and anio - self.abarca[0] > timezone.localdate().year
        )


@dataclass(frozen=True)
class Convocatoria:
    """Una a la que puede entrar un PTC."""

    clave: str
    nombre: str
    cuando: str
    pagina: str
    requisitos: tuple[Requisito, ...]
    ademas: str = ""


def _snii(clave, nombre, produccion, *requisitos, divulgacion) -> Convocatoria:
    return Convocatoria(
        clave=clave,
        nombre=nombre,
        cuando="Suele abrir en abril y cerrar en mayo.",
        pagina="https://secihti.mx/snii/",
        requisitos=(
            Requisito("Doctorado", (Tipo.DOCTORADO,)),
            Requisito(
                "Constancia de que haces investigación",
                (Tipo.INVESTIGA,),
                nota="Membretada, con fecha y firmada por la Universidad.",
            ),
            Requisito(
                "Producción",
                PRODUCCION_SNII,
                produccion,
                nota="De toda tu trayectoria. Un libro, una patente o una "
                "transferencia valen como 4 artículos; un informe, como medio. "
                "Es la referencia del área de Ingenierías: pesa más la calidad.",
            ),
            Requisito("Docencia del año anterior", DOCENCIA_SNII, abarca=(1, 1)),
            *requisitos,
            Requisito(
                "Divulgación", DIVULGACION, divulgacion, nota="De toda tu trayectoria."
            ),
        ),
        ademas="Todo se captura en Rizoma, con PDF de hasta 10 MB y 140 como máximo.",
    )


CONVOCATORIAS = (
    Convocatoria(
        clave="perfil",
        nombre="Perfil Deseable (PRODEP)",
        cuando="Suele abrir en marzo y cerrar en abril.",
        pagina="https://dgesui.ses.sep.gob.mx/programas/programa-para-el-desarrollo-"
        "profesional-docente-para-el-tipo-superior-s247-prodep",
        requisitos=(
            Requisito(
                "Nombramiento como PTC",
                (Tipo.NOMBRAMIENTO,),
                empieza=(100, 1),
                nota="Con al menos un año antes de la convocatoria.",
            ),
            Requisito("Maestría o doctorado", POSGRADO),
            Requisito(
                "Horas frente a grupo de los tres años anteriores",
                (Tipo.HORAS,),
                3,
                abarca=(3, 1),
                por_anio=True,
                nota="Al menos 4 a la semana cada año, o desde que eres PTC.",
            ),
            Requisito(
                "Horas frente a grupo de este año",
                (Tipo.HORAS,),
                abarca=(0, 0),
                nota="Al menos 8 a la semana.",
            ),
            Requisito(
                "Syllabus de tus materias de este año",
                (Tipo.PLANEACION,),
                abarca=(0, 0),
                nota="Sale solo de «Mis planeaciones» cuando terminas cada una.",
            ),
            Requisito("Curso de actualización docente", (Tipo.CURSO,), empieza=(3, 1)),
            Requisito(
                "Un producto publicado",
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
                empieza=(3, 1),
                nota="De los tres años anteriores.",
            ),
            Requisito(
                "Actividades con alumnos",
                ALUMNOS,
                2,
                empieza=(3, 1),
                nota="Tutorías, tesis o preparar alumnos, que empezaran en los tres "
                "años anteriores.",
            ),
            Requisito(
                "Gestión o vinculación",
                GESTION,
                empieza=(3, 1),
                abarca=(1, 1),
                nota="En curso o terminada el año anterior. Dar un curso no cuenta; "
                "organizarlo, sí.",
            ),
        ),
        ademas="Ninguna de las cuatro actividades se puede cambiar por otra.",
    ),
    _snii(
        "candidatura",
        "SNII, Candidatura",
        3,
        Requisito(
            "Docencia, tesis, proyectos o evaluaciones",
            COMUNIDAD,
            2,
            nota="Contando la docencia del año anterior.",
        ),
        divulgacion=2,
    ),
    _snii(
        "nivel1",
        "SNII, Nivel 1",
        10,
        Requisito("Trabajo de titulación", (Tipo.TESIS, Tipo.REVISOR)),
        Requisito(
            "Desarrollo institucional",
            DESARROLLO,
            nota="Investigación, plan de estudios, convenio o coordinación.",
        ),
        Requisito(
            "Docencia, tesis, proyectos o evaluaciones",
            COMUNIDAD,
            5,
            nota="Contando las tres anteriores.",
        ),
        divulgacion=4,
    ),
    Convocatoria(
        clave="estimulo",
        nombre="Estímulo docente de la UAdeC",
        cuando="Suele abrir en enero y cerrar en febrero.",
        pagina="https://www.uadec.mx/ssa/estimulo-docente/",
        requisitos=(
            Requisito("Nombramiento como PTC", (Tipo.NOMBRAMIENTO,)),
            Requisito("Maestría o doctorado", POSGRADO),
            Requisito(
                "Carta descriptiva de tus materias",
                (Tipo.PLANEACION,),
                abarca=(1, 1),
                nota="Del año anterior, hasta 5. Sale sola de «Mis planeaciones».",
            ),
            Requisito(
                "Actas de evaluación de tus materias",
                (Tipo.ACTAS,),
                abarca=(1, 1),
                nota="Las oficiales, con su código QR.",
            ),
            Requisito(
                "Evaluación que te hicieron los alumnos",
                (Tipo.OPINION,),
                2,
                abarca=(1, 1),
                suma=True,
                nota="Una por semestre; la da el CEDEC.",
            ),
            Requisito(
                "Investigación",
                tuple(
                    set(PRODUCCION_SNII) | {Tipo.MEMORIA, Tipo.PROYECTO, Tipo.PONENCIA}
                ),
                abarca=(1, 1),
                suma=True,
                nota="Hasta 180 puntos.",
            ),
            Requisito(
                "Tutorías y tesis",
                (Tipo.TUTORIA, Tipo.TESIS, Tipo.REVISOR),
                abarca=(1, 1),
                suma=True,
                nota="Hasta 80 puntos.",
            ),
            Requisito(
                "Cuerpos colegiados",
                (Tipo.COLEGIADO, Tipo.PLAN),
                abarca=(1, 1),
                suma=True,
                nota="Hasta 100 puntos.",
            ),
        ),
        ademas="Solo cuenta lo del año anterior, y cada papel una vez. También piden "
        "su declaración de que no trabajas más de 10 horas a la semana fuera de "
        "la Universidad, y el material y los exámenes de cada materia: esos no los "
        "guardes aquí, para que no se filtren.",
    ),
)
POR_CLAVE = {c.clave: c for c in CONVOCATORIAS}


def anio_de_convocatoria() -> int:
    """Todas abren en la primera mitad del año: después se prepara la que sigue."""
    hoy = timezone.localdate()
    return hoy.year + (hoy.month > 6)  # noqa: PLR2004


def de_cada_quien(empleados: list[Empleado]) -> dict[int, tuple[list[Papel], int]]:
    """De cada PTC, sus papeles y cuántas materias da en el año de la convocatoria."""
    papeles, materias = defaultdict(list), defaultdict(int)
    suyas = {"empleado__in": empleados}
    for e in Evidencia.objects.filter(**suyas).defer("archivo"):
        papeles[e.empleado_id].append(
            Papel(e.tipo, e.nombre, e.fecha, e.termino, pk=e.pk)
        )
    cursos = RegistroCapacitacion.objects.filter(
        **suyas, tipo__in=("curso", "diplomado", "certificacion")
    )
    # Con su constancia en PDF: sin ella no es evidencia.
    con_pdf = Case(
        When(constancia_pdf__isnull=False, then=Value(True)),
        default=Value(False),
        output_field=BooleanField(),
    )
    for r in (
        cursos.annotate(con_pdf=con_pdf).filter(con_pdf=True).defer("constancia_pdf")
    ):
        papeles[r.empleado_id].append(
            Papel(Tipo.CURSO, r.nombre, r.fecha, de="Capacitación", de_pk=r.pk)
        )
    for docente, pk, nombre, desde, hasta in academias.participaciones(empleados):
        nombre = f"Academia de {nombre}"
        papeles[docente].append(
            Papel(Tipo.COLEGIADO, nombre, desde, hasta, de="Academias", de_pk=pk)
        )
    anio = anio_de_convocatoria()
    for periodo in _periodos(anio):
        solo = {"docente__in": empleados}
        for docente in planeaciones.de_cada_quien(periodo, **solo):
            for m in docente["materias"]:
                if m["completa"]:
                    papeles[docente["id"]].append(_de_planeacion(m, periodo))
                if m["grupos"] and periodo.startswith(str(anio)):
                    materias[docente["id"]] += 1
    return {e.pk: (papeles[e.pk], materias[e.pk]) for e in empleados}


def _periodos(anio: int) -> list[str]:
    """Los semestres de los que alguna convocatoria pide la planeación."""
    de = Q()
    for a in (anio, anio - 1):
        de |= Q(periodo__startswith=str(a))
    return sorted(
        {
            *Grupo.objects.filter(de).values_list("periodo", flat=True),
            *Planeacion.objects.filter(de).values_list("periodo", flat=True),
        }
    )


def _de_planeacion(materia: dict, periodo: str) -> Papel:
    mes = 1 if periodo[5] == "1" else 8
    return Papel(
        Tipo.PLANEACION,
        materia["nombre"],
        date(int(periodo[:4]), mes, 1),
        de="Planeación",
        de_pk=materia["planeacion"],
    )


def _cuantas(r: Requisito, papeles: list[Papel], materias: int, anio: int) -> int:
    """Las que se le piden a él."""
    if r.tipos == (Tipo.PLANEACION,) and r.abarca == (0, 0):
        return max(1, materias)  # el syllabus, de todas las que da
    if r.por_anio:  # quien tiene menos de tres años de PTC, desde su nombramiento
        desde = [p.fecha.year for p in papeles if p.tipo == Tipo.NOMBRAMIENTO]
        if desde:
            return min(r.cuantas, max(1, anio - min(desde)))
    return r.cuantas


def como_va(papeles: list[Papel], materias: int) -> list[dict]:
    """De cada convocatoria, qué ya tiene y qué le falta."""
    anio = anio_de_convocatoria()
    salida = []
    for c in CONVOCATORIAS:
        requisitos = []
        for r in c.requisitos:
            sirven = r.sirven(papeles, anio)
            lleva = r.lleva(sirven, anio)
            cuantas = _cuantas(r, papeles, materias, anio)
            if lleva >= cuantas:
                estado = "listo"
            elif r.espera(anio):
                estado = "espera"
            else:
                estado = "suma" if r.suma else "falta"
            requisitos.append(
                {
                    "que": r.que,
                    "nota": r.nota,
                    "tipos": sorted(r.tipos),
                    "cuantas": cuantas,
                    "lleva": lleva,
                    "estado": estado,
                }
            )
        salida.append(
            {
                "clave": c.clave,
                "nombre": c.nombre,
                "anio": anio,
                "cuando": c.cuando,
                "pagina": c.pagina,
                "ademas": c.ademas,
                "requisitos": requisitos,
                "faltan": sum(r["estado"] == "falta" for r in requisitos),
            }
        )
    return salida


def _seguro(texto: str) -> str:
    """Un nombre que sirve en cualquier computadora."""
    return re.sub(r"[^\w .-]+", "", texto).strip(" .")[:80] or "evidencia"


def _pdf(p: Papel, de_quien: Empleado) -> bytes:
    if p.pk:
        return bytes(Evidencia.objects.get(pk=p.pk).archivo)
    if p.de == "Capacitación":
        return bytes(RegistroCapacitacion.objects.get(pk=p.de_pk).constancia_pdf)
    if p.de == "Academias":
        academia = Academia.objects.get(pk=p.de_pk)
        return academias.constancia(de_quien, academia, p.fecha.year)
    planeacion = Planeacion.objects.select_related("docente", "materia__plan__carrera")
    suya = planeacion.get(pk=p.de_pk)
    horas = list(suya.horas.all())
    return syllabus.generar(suya, horas, planeaciones.programas(suya), terminada=True)


def carpeta(empleado: Empleado, convocatoria: Convocatoria):
    """Un ZIP con una carpeta por requisito y la lista de lo que lleva y le falta."""
    anio = anio_de_convocatoria()
    papeles, materias = de_cada_quien([empleado])[empleado.pk]
    [va] = [c for c in como_va(papeles, materias) if c["clave"] == convocatoria.clave]
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "Índice"
    hoja.append(["Requisito", "Lleva", "Se piden", "Archivo"])
    # En disco: 140 archivos no caben en la memoria.
    archivo = tempfile.TemporaryFile()  # noqa: SIM115 - lo cierra la respuesta
    puestos = set()
    with zipfile.ZipFile(archivo, "w", zipfile.ZIP_DEFLATED) as z:
        for n, (r, suyo) in enumerate(
            zip(convocatoria.requisitos, va["requisitos"], strict=True), start=1
        ):
            nombres = []
            for p in r.sirven(papeles, anio):
                if p in puestos:  # cada papel, una sola vez: en lo primero que se pide
                    continue
                puestos.add(p)
                nombre = (
                    f"{n:02d} {_seguro(r.que)}/{len(nombres) + 1:02d} {p.fecha.year} "
                    f"{_seguro(p.nombre)}.pdf"
                )
                z.writestr(nombre, _pdf(p, empleado))
                nombres.append(nombre)
            for nombre in nombres or [""]:
                _agregar(hoja, [r.que, suyo["lleva"], suyo["cuantas"], nombre])
        salida = io.BytesIO()
        libro.save(salida)
        z.writestr("indice.xlsx", salida.getvalue())
    archivo.seek(0)
    return archivo
