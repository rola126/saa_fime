"""El horario de un semestre, armado por el sistema.

Quién da cada materia ya está dicho y no se cambia. Va en tres pasos, porque decidirlo
todo a la vez tardaría demasiado:

1. en qué turno va cada grupo y qué materias equivalentes toman juntos;
2. qué día y a qué hora es cada clase, y en qué laboratorio las prácticas;
3. en qué aula: los grupos se mueven, y cada uno va a la más chica en que quepa.

Lo que una persona puso a mano no se toca. Que no choquen grupo, docente ni salón, y a
qué horas no puede el docente, se cumple siempre. Después, que ninguna materia se quede
sin hora: por eso un grupo puede salirse un poco de su turno. Al final, lo que se
prefiere: las horas del docente, y que a los grupos les quede un rato para comer. Lo que
de plano no se pudo, se dice por qué.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from random import Random
from time import monotonic

from django.db import transaction
from ortools.sat.python import cp_model

from constancias.models import Empleado

from .horario import quitar_lo_automatico
from .models import (
    CLASES_AL_DIA,
    Clase,
    Docencia,
    Grupo,
    Hora,
    Salon,
    Turno,
    rango,
)

SEGUNDOS = 90  # lo más que se busca el día y la hora; en total, unos dos minutos
HILOS = 2  # con más no mejora, y así no frena a los demás
SIN_COMER = 5  # las clases que un grupo lleva seguidas antes de una hora libre
CERCA = 2  # clases que un grupo puede empezar antes, o acabar después, de su turno
PARTIDO = 2  # lo que cuenta, en horas muertas, el turno partido de un docente
A_LA_VEZ = 6  # grupos que se acomodan de una vez, sin mover a los demás
UN_RATO = 3  # segundos que se buscan mejoras a esos grupos
UNA_FALTA = 1000  # lo que pesa una hora sin poner, contra cualquier preferencia
SIN_LIMITE = 1000  # lugares de un salón que no los tiene anotados


class CambioMientrasError(Exception):
    """Alguien cambió algo a mano mientras se armaba."""


@dataclass(eq=False)
class _Curso:
    """Una clase por acomodar: lo que ya tiene a mano y lo que le falta."""

    clase: Clase
    docente: int | None
    a_mano: list[Hora]
    laboratorios: list[Salon]
    teoria: int = 0
    practica: int = 0  # la que va en laboratorio
    de_a: int | None = None  # de cuántas horas seguidas la quiere su docente
    siguen: list["_Curso"] = field(default_factory=list)  # quienes la toman con él
    practica_junta: bool = False  # caben todos en el laboratorio

    @property
    def grupo(self) -> Grupo:
        return self.clase.grupo

    @property
    def faltan(self) -> int:
        return self.teoria + self.practica

    @property
    def todos(self) -> list["_Curso"]:
        """Él y los que la toman con él."""
        return [self, *self.siguen]

    @property
    def alumnos(self) -> int:
        """Los de todos los grupos que la toman."""
        return sum(c.grupo.alumnos or 0 for c in self.todos)

    @property
    def limite(self) -> int | None:
        """Lo más que puede ir seguida, si alguna de las equivalentes lo dice."""
        dicen = [c.clase.materia.seguidas for c in self.todos]
        return min(filter(None, dicen), default=None)

    @property
    def seguidas(self) -> int:
        """Lo más de un día; el límite de la materia va antes que lo que él quiera."""
        return self.limite or max(self.clase.materia.lo_mas_seguidas, self.de_a or 0)

    @property
    def sesiones(self) -> list[int]:
        """De cuántas horas puede ser una práctica: mínimo dos, por el montaje."""
        lo_mas = self.limite or max(3, self.seguidas)
        lo_mas = min(self.practica, lo_mas)
        de_a_una = lo_mas == 1 or (lo_mas == 2 and self.practica % 2)  # noqa: PLR2004
        return list(range(1 if de_a_una else 2, lo_mas + 1))


@dataclass(eq=False)
class _Bloque:
    """Una o más horas seguidas de un curso, o de varios que la toman juntos."""

    cursos: list[_Curso]
    empieza: int
    largo: int
    practica: bool
    va: object  # la variable
    salon: Salon | None = None

    @property
    def horas(self) -> range:
        return range(self.empieza, self.empieza + self.largo)

    @property
    def alumnos(self) -> int:
        return sum(c.grupo.alumnos or 0 for c in self.cursos)

    @property
    def cual(self) -> tuple:
        """Para reconocerlo en otro planteamiento."""
        pk, salon = self.cursos[0].clase.pk, self.salon and self.salon.pk
        return pk, self.empieza, self.largo, self.practica, salon


def lugares(salon: Salon) -> int:
    """Cuántos caben; si no se sabe, que no estorbe."""
    return salon.lugares or SIN_LIMITE


def cabida(salones: list[Salon]) -> int:
    """El más grande de los que sí dicen cuántos caben: para juntar hay que saberlo."""
    return max((s.lugares or 0 for s in salones), default=0)


def de_mano(periodo: str) -> tuple[set, set]:
    """Lo que puso una persona; si cambia mientras se arma, no se guarda lo armado."""
    clases = Clase.objects.filter(grupo__periodo=periodo)
    horas = Hora.objects.filter(clase__grupo__periodo=periodo, automatica=False)
    return (
        {
            (pk, None if solo else docente)
            for pk, docente, solo in clases.values_list(
                "pk", "docente", "docente_automatico"
            )
        },
        set(horas.values_list("clase", "dia", "numero", "salon")),
    )


def _cabe(curso: _Curso, libres: set[int]) -> bool:
    """¿Alcanzan esos ratos libres? Cada día, un rato de teoría o una práctica."""
    seguidas: dict[int, int] = defaultdict(int)  # por día, lo más largo que cabe
    van = {}
    for h in sorted(libres):
        van[h] = van.get(h - 1, 0) + 1
        seguidas[h // 100] = max(seguidas[h // 100], van[h])
    faltan = {(curso.teoria, curso.practica)}  # lo que puede faltar tras cada día
    for rato in seguidas.values():
        de_teoria = min(curso.seguidas, rato)
        faltan |= {(max(0, t - de_teoria), p) for t, p in faltan} | {
            (t, p - n) for t, p in faltan for n in curso.sesiones if n <= min(rato, p)
        }
    return (0, 0) in faltan


class Armador:
    """Los datos de un semestre y los tres pasos."""

    def __init__(self, periodo: str, *, sabado: bool = False, segundos=SEGUNDOS):
        self.periodo, self.segundos = periodo, segundos
        self.dias = range(1, 7 if sabado else 6)
        self.turnos = list(Turno.objects.all()) or [
            Turno(nombre="Todo el día", desde=1, hasta=CLASES_AL_DIA)
        ]
        self.antes = de_mano(periodo)
        salones = list(Salon.objects.filter(activo=True))
        self.aulas = [s for s in salones if s.tipo == Salon.Tipo.AULA]
        self._leer_docentes()
        self._leer_cursos({s.pk for s in salones})

    # --- Lo que hay ---------------------------------------------------------------

    def _leer_docentes(self) -> None:
        self.no_puede, self.prefiere = defaultdict(set), defaultdict(set)
        # Materia o equivalencia: {docente: de a cuántas horas la quiere}
        self.dan = defaultdict(dict)
        for d in Docencia.objects.prefetch_related("materias__materia"):
            quien = d.empleado_id
            self.no_puede[quien] = set(d.no_puede)
            self.prefiere[quien] = set(d.prefiere) - self.no_puede[quien]
            for m in d.materias.all():
                de = m.materia.equivalencia or m.materia_id
                self.dan[de][quien] = m.de_a

    def _leer_cursos(self, activos: set[int]) -> None:
        self.ocupado = defaultdict(set)  # ("grupo" | "docente" | "salon", id): horas
        self.cursos: list[_Curso] = []
        clases = (
            Clase.objects.filter(grupo__periodo=self.periodo)
            .select_related("materia", "grupo__plan__carrera", "grupo__turno")
            .prefetch_related("materia__laboratorios", "horas")
            .order_by("grupo", "pk")
        )
        for c in clases:
            a_mano = [h for h in c.horas.all() if not h.automatica]
            labs = [s for s in c.materia.laboratorios.all() if s.pk in activos]
            curso = _Curso(
                clase=c,
                docente=None if c.docente_automatico else c.docente_id,
                a_mano=a_mano,
                laboratorios=labs,
            )
            faltan = max(0, c.materia.horas - len(a_mano))
            if labs:
                hechas = sum(h.salon_id in {s.pk for s in labs} for h in a_mano)
                practica = min(faltan, max(0, c.materia.horas_practica - hechas))
                curso.practica = practica
                faltan -= practica
            curso.teoria = faltan
            for h in a_mano:
                hora = h.dia * 100 + h.numero
                self.ocupado["grupo", c.grupo_id].add(hora)
                if h.salon_id:
                    self.ocupado["salon", h.salon_id].add(hora)
            self.cursos.append(curso)
        self._quien_la_da()
        self.grupos = {c.clase.grupo_id: c.grupo for c in self.cursos}
        self.del_grupo, iguales = defaultdict(list), defaultdict(list)
        for c in self.cursos:
            self.del_grupo[c.clase.grupo_id].append(c)
            iguales[c.clase.materia.equivalencia or c.clase.materia_id].append(c)
        # De cada una, dónde más la podría tomar un alumno, con otro docente.
        self.opciones: dict[_Curso, list[_Curso]] = {}
        for suyas in iguales.values():
            for c in suyas:
                otras = [x for x in suyas if x.docente and x.docente != c.docente]
                if c.docente and otras:
                    self.opciones[c] = otras

    def _quien_la_da(self) -> None:
        """Quien se dijo en el grupo o, si nadie, el único que tiene anotada la materia.

        No se busca a otro: si la dan varios, una persona dice en cada grupo quién.
        """
        self.sin_docente: dict[int, str] = {}  # por qué
        donde = defaultdict(dict)  # docente: {hora: salón} de lo puesto a mano
        for c in sorted(self.cursos, key=lambda c: not c.docente):
            materia = c.clase.materia
            la_dan = self.dan.get(materia.equivalencia or materia.pk, {})
            suyas = {h.dia * 100 + h.numero: h.salon_id for h in c.a_mano}
            if not c.docente and len(la_dan) == 1:
                [unico] = la_dan
                ya = donde[unico]
                if self.no_puede[unico].isdisjoint(suyas) and all(
                    s and s == ya.get(h, s) for h, s in suyas.items() if h in ya
                ):
                    c.docente = unico
                else:
                    por = "Quien la da no puede a las horas que le pusiste a mano."
                    self.sin_docente[c.clase.pk] = por
            elif not c.docente:
                self.sin_docente[c.clase.pk] = (
                    "La dan varios: di en el grupo quién."
                    if la_dan
                    else "Falta decir quién la da."
                )
            if c.docente:
                donde[c.docente] |= suyas
                self.ocupado["docente", c.docente].update(suyas)

    def _parejas(self) -> list[tuple[_Curso, _Curso]]:
        """Las que se podrían tomar juntas.

        Equivalentes, de carreras distintas, con el mismo docente y las mismas horas.
        """
        por_materia = defaultdict(list)
        for c in self.cursos:
            comun = c.clase.materia.equivalencia
            if comun and c.docente and c.grupo.alumnos and not c.a_mano:
                por_materia[comun, c.docente, c.teoria, c.practica].append(c)
        lo_mas = cabida(self.aulas)
        return [
            (a, b)
            for suyas in por_materia.values()
            for a, b in combinations(suyas, 2)
            if a.grupo.plan.carrera_id != b.grupo.plan.carrera_id
            and a.grupo.alumnos + b.grupo.alumnos <= lo_mas
        ]

    def _del_turno(self, *turnos: Turno, de_mas: int = 0) -> set[int]:
        """Sus horas de la semana y, si se piden, unas antes y otras después."""
        return {
            dia * 100 + n
            for dia in self.dias
            for t in turnos
            for n in range(
                max(1, t.desde - de_mas), min(CLASES_AL_DIA, t.hasta + de_mas) + 1
            )
        }

    def _libres(self, cursos: list[_Curso], turno: Turno, ocupado: dict) -> set[int]:
        """A qué horas pueden ir, cerca del turno de sus grupos."""
        no = set().union(*(ocupado["grupo", c.clase.grupo_id] for c in cursos))
        if d := cursos[0].docente:
            no |= self.no_puede[d] | ocupado["docente", d]
        return self._del_turno(turno, de_mas=CERCA) - no

    @staticmethod
    def _caben_en(alumnos: int, salones: list[Salon]) -> list[Salon]:
        """Los que alcanzan; si no hay, los más grandes: peor es quedarse sin clase."""
        if not salones:
            return []
        hace_falta = min(alumnos, max(map(lugares, salones)))
        return [s for s in salones if lugares(s) >= hace_falta]

    @staticmethod
    def _resolver(modelo, segundos: float) -> cp_model.CpSolver | None:
        """La mejor respuesta que dé tiempo de encontrar, si encontró alguna."""
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = segundos
        solver.parameters.num_workers = HILOS
        hay = solver.solve(modelo) in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        return solver if hay else None

    # --- 1. En qué turno, y cuáles juntas -------------------------------------------

    def repartir(self) -> None:
        """Llena ``turno_de`` y ``van``: cada materia una vez, con quienes la toman."""
        m = cp_model.CpModel()
        costo = []
        t = {}
        for pk, g in self.grupos.items():
            opciones = [k for k, x in enumerate(self.turnos) if g.turno in (None, x)]
            for k in opciones or range(len(self.turnos)):
                t[pk, k] = m.new_bool_var("")
            m.add_exactly_one(v for (x, _k), v in t.items() if x == pk)
        # Los turnos, parejos: así las aulas se aprovechan todo el día.
        for k in range(len(self.turnos)):
            suyos = [(1, v) for (_pk, x), v in t.items() if x == k]
            self._tope(m, costo, 30, -(-len(self.grupos) // len(self.turnos)), suyos)
        for (pk, k), v in t.items():
            suyas = [c for c in self.cursos if c.clase.grupo_id == pk]
            costo.append(sum(self._le_cuesta(c, self.turnos[k]) for c in suyas) * v)
            lleva = sum(c.faltan for c in suyas)
            for de_mas, peso in ((0, 5), (CERCA, 300)):
                caben = self._del_turno(self.turnos[k], de_mas=de_mas)
                caben -= self.ocupado["grupo", pk]
                costo.append(peso * max(0, lleva - len(caben)) * v)
        sigue = {ab: m.new_bool_var("") for ab in self._parejas()}
        self._sin_pasarse(m, t, costo, self._juntar(m, t, costo, sigue))
        m.minimize(sum(costo))
        s = self._resolver(m, self.segundos / 9)
        self.turno_de = {pk: self.turnos[k] for (pk, k), v in t.items() if s.value(v)}
        for (a, b), v in sigue.items():
            if s.value(v):
                a.siguen.append(b)
        siguen = {b for a in self.cursos for b in a.siguen}
        self.van = [c for c in self.cursos if c not in siguen]
        for c in self.van:
            iguales = all(x.laboratorios == c.laboratorios for x in c.siguen)
            c.practica_junta = iguales and (
                not c.siguen or c.alumnos <= cabida(c.laboratorios)
            )

    def _le_cuesta(self, c: _Curso, turno: Turno) -> int:
        """Que su docente pueda en ese turno y, si se puede, a la hora que prefiere."""
        libres = self._libres([c], turno, self.ocupado)
        costo = 0 if _cabe(c, libres) else UNA_FALTA * c.faltan
        if quiere := self.prefiere[c.docente]:
            costo -= 4 * min(c.faltan, len(quiere & self._del_turno(turno)))
        return costo

    def _juntar(self, m, t, costo, sigue) -> list[tuple]:
        """Las equivalentes, juntas si caben y los grupos van en el mismo turno.

        Si no caben en el laboratorio, toman junta la teoría y cada grupo su práctica.
        Devuelve las horas que así se ahorran en cada turno.
        """
        ahorro = []  # (los dos, turno, horas de teoría, horas de práctica, variable)
        for a in {a: None for a, _b in sigue}:
            con = {b: v for (x, b), v in sigue.items() if x is a}
            van = a.grupo.alumnos + sum(b.grupo.alumnos * v for b, v in con.items())
            m.add(van <= cabida(self.aulas))
            aparte = m.new_bool_var("")
            m.add(van <= cabida(a.laboratorios) + SIN_LIMITE * aparte)
            # A quien otros siguen, no sigue a nadie; y de cada carrera, un grupo.
            for (_x, y), otra in sigue.items():
                if y is a:
                    m.add(sum(con.values()) == 0).only_enforce_if(otra)
            de_carrera = defaultdict(list)
            for b, v in con.items():
                de_carrera[b.grupo.plan.carrera_id].append(v)
                costo.append(-100 * a.faltan * v)
                if b.laboratorios != a.laboratorios:
                    m.add_implication(v, aparte)
                for k in range(len(self.turnos)):
                    uno, otro = (t.get((x.clase.grupo_id, k), 0) for x in (a, b))
                    m.add(uno == otro).only_enforce_if(v)
                    for teoria, practica in ((a.teoria, 0), (0, a.practica)):
                        ahi = m.new_bool_var("")
                        m.add(ahi <= v)
                        m.add(ahi <= uno)
                        if practica:
                            m.add(ahi + aparte <= 1)
                        ahorro.append((a, b, k, teoria, practica, ahi))
            for vs in de_carrera.values():
                m.add_at_most_one(vs)
        for b in {b: None for _a, b in sigue}:
            m.add_at_most_one(v for (_a, y), v in sigue.items() if y is b)
        return ahorro

    def _sin_pasarse(self, m, t, costo, ahorro) -> None:
        """Que a cada docente, aula y laboratorio le quepan sus horas en esos turnos."""
        n = range(len(self.turnos))
        # Lo ideal es caber en el turno; lo caro, pasarse de lo que hay cerca.
        ventanas = [
            (de_mas, peso, [self.turnos[k] for k in ks], set(ks))
            for de_mas, peso in ((0, 1), (CERCA, 100))
            for r in n
            for ks in combinations(n, r + 1)
        ]
        exigen = []  # (cuántos hay, horas en que no, {grupo: horas}, [(turno, ahorro)])
        for d in {c.docente for c in self.cursos} - {None}:
            horas = defaultdict(int)
            for c in self.cursos:
                if c.docente == d:
                    horas[c.clase.grupo_id] += c.faltan
            juntas = [(k, x + y, v) for a, _b, k, x, y, v in ahorro if a.docente == d]
            no = self.no_puede[d] | self.ocupado["docente", d]
            exigen.append((1, 15, no, horas, juntas))
        for cupo in sorted({lugares(s) for s in self.aulas}):
            horas = defaultdict(int)
            for c in self.cursos:
                if self._cupo(c.grupo.alumnos or 0) >= cupo:
                    horas[c.clase.grupo_id] += c.teoria
            # Juntos usan una sola, pero puede que más grande.
            juntas = [
                (
                    k,
                    x * sum(self._cupo(c.grupo.alumnos) >= cupo for c in (a, b))
                    - x * (self._cupo(a.grupo.alumnos + b.grupo.alumnos) >= cupo),
                    v,
                )
                for a, b, k, x, _y, v in ahorro
            ]
            hay = sum(lugares(s) >= cupo for s in self.aulas)
            exigen.append((hay, 10, set(), horas, juntas))
        practica = defaultdict(int)
        for c in self.cursos:
            if c.practica:
                donde = self._caben_en(c.grupo.alumnos or 0, c.laboratorios)
                practica[frozenset(s.pk for s in donde), c.clase.grupo_id] += c.practica
        for donde in {de for de, _pk in practica}:
            horas = defaultdict(int)
            for (de, pk), h in practica.items():
                horas[pk] += h if de <= donde else 0
            exigen.append((len(donde), 10, set(), horas, []))
        for hay, base, no, horas, juntas in exigen:
            for de_mas, peso, turnos, ks in ventanas:
                caben = hay * len(self._del_turno(*turnos, de_mas=de_mas) - no)
                van = [(horas[pk], v) for (pk, k), v in t.items() if k in ks]
                van += [(-h, v) for k, h, v in juntas if k in ks and h]
                # De las aulas se deja un poco: así hay cómo acomodarlas.
                tope = caben if hay == 1 else caben * 9 // 10
                self._tope(m, costo, base * peso, tope, van)

    def _cupo(self, alumnos: int) -> int:
        """De cuántos lugares es el aula más chica en que caben."""
        return min(map(lugares, self._caben_en(alumnos, self.aulas)))

    @staticmethod
    def _tope(m, costo, peso: int, tope: int, horas: list[tuple]) -> None:
        """Pasarse se puede, pero cuesta: así siempre hay respuesta."""
        lo_mas = sum(h for h, _v in horas if h > 0)
        if lo_mas <= tope:
            return
        de_mas = m.new_int_var(0, lo_mas, "")
        m.add(sum(h * v for h, v in horas) <= tope + de_mas)
        costo.append(peso * de_mas)

    # --- 2. Qué día y a qué hora ----------------------------------------------------

    def acomodar(self) -> None:
        """Llena ``bloques``: los que van, con el laboratorio de las prácticas.

        De unos cuantos grupos a la vez, sin mover lo de los demás: primero todos, y
        luego se mejoran por partes mientras haya tiempo y algo que ganar.
        """
        limite = monotonic() + self.segundos
        self.bloques: list[_Bloque] = []
        # Los del mismo turno y semestre, juntos: comparten horas y materias.
        grupos = sorted(
            self.grupos, key=lambda g: (self.turno_de[g].desde, self.grupos[g].semestre)
        )
        for i in range(0, len(grupos), A_LA_VEZ):
            self._mejorar(set(grupos[i : i + A_LA_VEZ]), primero=True)
        azar = Random(0)  # noqa: S311  # nosec B311
        en_vano, aguanta = 0, len(grupos) if len(grupos) > A_LA_VEZ else 0
        while en_vano <= aguanta and monotonic() < limite:
            mejoro = self._mejorar(self._vecinos(azar, grupos))
            en_vano = 0 if mejoro else en_vano + 1

    def _vecinos(self, azar: Random, grupos: list[int]) -> set[int]:
        """Cuáles mover: a veces donde falte algo, y con ellos los de su docente."""
        faltan = [c.clase.grupo_id for c in self.van if self._falta(c)]
        uno = azar.choice(faltan if faltan and azar.random() < 1 / 2 else grupos)
        suyos = {c.docente for c in self.van if self._es_de(c, {uno})}
        otros = [
            g
            for c in self.van
            if c.docente in suyos - {None}
            for g in (x.clase.grupo_id for x in c.todos)
        ]
        if azar.random() < 1 / 2 or not otros:
            otros = [g for g in grupos if self.turno_de[g] == self.turno_de[uno]]
        azar.shuffle(otros)
        return {uno, *otros[: A_LA_VEZ - 1]}

    @staticmethod
    def _es_de(c: _Curso, grupos: set[int]) -> bool:
        return any(x.clase.grupo_id in grupos for x in c.todos)

    def _mejorar(self, grupos: set[int], *, primero: bool = False) -> bool:
        """Vuelve a acomodar esos grupos, si queda mejor que como están."""
        suyos = [c for c in self.van if self._es_de(c, grupos)]
        se_mueven = {x for c in suyos for x in c.todos}
        quietos = [b for b in self.bloques if b.cursos[0] not in se_mueven]
        ya = {b.cual for b in self.bloques}
        m, posibles = self._plantear(suyos, quietos, ya)
        costo = sum(peso * v for peso, v in self.costo)
        antes = sum(peso * self.pista[v.index] for peso, v in self.costo)
        # Primero, que quepan todas: así es rápido. Luego, el mejor acomodo.
        faltas = sum(v for peso, v in self.costo if peso == UNA_FALTA)
        if any(map(self._falta, suyos)):
            m.minimize(faltas)
            s = self._resolver(m, UN_RATO)
            if s and s.objective_value < sum(map(self._falta, suyos)):
                self._partir_de(m, s)
                self.bloques = quietos + [b for b in posibles if s.value(b.va)]
                antes = s.value(costo)
        if primero:
            return True
        m.minimize(costo)
        s = self._resolver(m, UN_RATO)
        if not s or s.objective_value >= antes:
            return False
        self.bloques = quietos + [b for b in posibles if s.value(b.va)]
        return True

    @staticmethod
    def _horas_de(bloques: list[_Bloque]) -> dict[tuple, set[int]]:
        """Lo que ocupan, por grupo, docente y laboratorio."""
        horas = defaultdict(set)
        for b in bloques:
            for c in b.cursos:
                horas["grupo", c.clase.grupo_id].update(b.horas)
            horas["docente", b.cursos[0].docente].update(b.horas)
            if b.salon:
                horas["salon", b.salon.pk].update(b.horas)
        return horas

    def _falta(self, c: _Curso) -> int:
        """Cuántas horas suyas, y de quienes la toman con él, no se han puesto."""
        puestas = sum(b.largo for x in c.todos for b in self.bloques if x in b.cursos)
        return sum(x.faltan for x in c.todos) - puestas

    def _var(self, m, lo_mas: int, ahora: int, peso: int = 0):
        """Una variable de 0 a ``lo_mas``: lo que vale ahora y lo que cuesta."""
        v = m.new_int_var(0, lo_mas, "")
        m.add_hint(v, ahora)
        self.pista[v.index] = ahora
        if peso:
            self.costo.append((peso, v))
        return v

    def _va(self, vs: list) -> bool:
        """Si en el acomodo del que se parte alguna va."""
        return any(self.pista[v.index] for v in vs)

    def _plantear(self, cursos, quietos, ya: set) -> tuple:
        """El modelo para acomodar esos cursos sin mover los bloques ``quietos``.

        Parte de como están (``ya``): así no se empieza de cero.
        """
        m = cp_model.CpModel()
        self.costo, self.pista = [], {}
        self.usan = defaultdict(list)  # ("grupo", id, hora): variables
        ocupado = self._horas_de(quietos)
        for de, horas in self.ocupado.items():
            ocupado[de] |= horas
        posibles: list[_Bloque] = []
        for c in cursos:
            posibles += self._bloques(m, c, ocupado, ya)
        en_aula = defaultdict(list)
        for b in posibles:
            for h in b.horas:
                for c in b.cursos:
                    self.usan["grupo", c.clase.grupo_id, h].append(b.va)
                if d := b.cursos[0].docente:
                    self.usan["docente", d, h].append(b.va)
                if b.salon:
                    self.usan["salon", b.salon.pk, h].append(b.va)
        for vs in self.usan.values():
            m.add_at_most_one(vs)
        en_aulas = [(b, b.va) for b in posibles] + [(b, 1) for b in quietos]
        for b, va in en_aulas if self.aulas else []:
            for h in b.horas if not b.salon else []:
                en_aula[h].append((self._cupo(b.alumnos), va))
        for h, vs in en_aula.items():
            for cupo in {x for x, _v in vs}:
                libres = sum(
                    lugares(s) >= cupo and h not in self.ocupado["salon", s.pk]
                    for s in self.aulas
                )
                m.add(sum(v for x, v in vs if x >= cupo) <= libres)
        self._sin_huecos(m, "grupo", 3, ocupado)
        self._sin_huecos(m, "docente", 1, ocupado)
        self._con_otro_docente(m, posibles, quietos)
        return m, posibles

    def _bloques(self, m, c: _Curso, ocupado, ya) -> list[_Bloque]:
        """Dónde podría ir cada parte del curso, y cuánto cuesta."""
        turno = self.turno_de[c.clase.grupo_id]
        materia = c.clase.materia
        c.de_a = self.dan[materia.equivalencia or materia.pk].get(c.docente)
        prefiere = self.prefiere[c.docente]
        por_dia, bloques = defaultdict(list), []

        def poner(cursos, largo, salon=None):
            libres = self._libres(cursos, turno, ocupado)
            otros_dias = {h for h in libres if h // 100 not in usados}
            if _cabe(c, otros_dias):  # si no, se repite un día de los puestos a mano
                libres = otros_dias
            for h in sorted(libres):
                horas = set(range(h, h + largo))
                if not horas <= libres:
                    continue
                if salon and horas & ocupado["salon", salon.pk]:
                    continue
                b = _Bloque(cursos, h, largo, salon is not None, None, salon)
                peso = 3 * sum(
                    max(turno.desde - n % 100, n % 100 - turno.hasta, 0) for n in horas
                )
                if c.de_a:
                    peso += 3 * largo * abs(largo - c.de_a)
                elif largo > 2:  # noqa: PLR2004
                    peso += largo - 2
                if prefiere:
                    peso += 4 * len(horas - prefiere)
                if h >= 600:  # noqa: PLR2004 (sábado)
                    peso += 2 * largo
                b.va = self._var(m, 1, b.cual in ya, peso)
                for x in cursos:
                    por_dia[x.clase.pk, h // 100].append(b.va)
                bloques.append(b)

        usados = {h.dia for h in c.a_mano}
        for n in range(1, min(c.teoria, c.seguidas) + 1):
            poner(c.todos, n)
        for cursos in [c.todos] if c.practica_junta else [[x] for x in c.todos]:
            alumnos = sum(x.grupo.alumnos or 0 for x in cursos)
            for s in self._caben_en(alumnos, cursos[0].laboratorios):
                for n in c.sesiones:
                    poner(cursos, n, s)
        for x in c.todos:
            for practica, horas in ((False, x.teoria), (True, x.practica)):
                suyos = [b for b in bloques if x in b.cursos and b.practica == practica]
                puestas = sum(b.largo for b in suyos if self.pista[b.va.index])
                falta = self._var(m, horas, horas - puestas, UNA_FALTA)
                m.add(sum(b.largo * b.va for b in suyos) + falta == horas)
        for vs in por_dia.values():
            m.add_at_most_one(vs)
        return bloques

    def _con_otro_docente(self, m, posibles, quietos) -> None:
        """Que el alumno pueda tomar cada materia con otro docente.

        En otro grupo que la lleva, o una equivalente, sin que se le empalme con lo
        demás de su grupo. Se busca, pero si no se acomoda no pasa nada.
        """
        horas = defaultdict(lambda: defaultdict(list))  # clase: {hora: variables}
        fijas = defaultdict(set)  # clase: horas que aquí no se mueven
        for c in self.cursos:
            fijas[c.clase.pk] |= {h.dia * 100 + h.numero for h in c.a_mano}
        for b in quietos:
            for c in b.cursos:
                fijas[c.clase.pk].update(b.horas)
        for b in posibles:
            for c in b.cursos:
                for h in b.horas:
                    horas[c.clase.pk][h].append(b.va)
        se_mueven = set(horas)
        for c, otras in self.opciones.items():
            demas = {x.clase.pk for x in self.del_grupo[c.clase.grupo_id]} - {
                c.clase.pk
            }
            if se_mueven.isdisjoint(demas | {x.clase.pk for x in otras}):
                continue
            suyas = defaultdict(list)
            for pk in demas & se_mueven:
                for h, vs in horas[pk].items():
                    suyas[h] += vs
            ocupadas = set().union(*(fijas[pk] for pk in demas))
            ahora = ocupadas | {h for h, vs in suyas.items() if self._va(vs)}
            hay = []
            for otra in otras:
                fija, van = fijas[otra.clase.pk], horas[otra.clase.pk]
                if fija & ocupadas:
                    continue
                cabe = not any(h in fija or self._va(van.get(h, [])) for h in ahora)
                hay.append(self._var(m, 1, cabe))
                for h in {*van, *fija} & {*suyas, *ocupadas}:
                    una = 1 if h in fija else sum(van[h])
                    otro = 1 if h in ocupadas else sum(suyas[h])
                    m.add(una + otro + hay[-1] <= 2)  # noqa: PLR2004
            sin = self._var(m, 1, not self._va(hay), 2)
            m.add(sin + sum(hay) >= 1)

    def _sin_huecos(self, m, de: str, peso: int, ocupado: dict[tuple, set]) -> None:
        """Entre la primera y la última clase del día, las menos horas muertas.

        Los grupos pueden tener una, y no más de ``SIN_COMER`` clases seguidas, para que
        coman; y entran a la hora ideal de su turno. El turno partido de un docente no
        cuenta más que ``PARTIDO`` horas muertas.
        """
        dias = defaultdict(dict)
        for (que, pk, h), vs in self.usan.items():
            if que == de:
                dias[pk, h // 100][h % 100] = vs
        for (pk, dia), horas in dias.items():
            ya = {h % 100 for h in ocupado[de, pk] if h // 100 == dia}
            con = ya | {n for n, vs in horas.items() if self._va(vs)}
            lo_ultimo = max([*horas, *ya])
            primera = self._var(m, lo_ultimo + 1, min(con, default=1))
            ultima = self._var(m, lo_ultimo, max(con, default=0))
            for n, vs in horas.items():
                m.add(primera <= n + (lo_ultimo + 1 - n) * (1 - sum(vs)))
                m.add(ultima >= n * sum(vs))
            for n in ya:
                m.add(primera <= n)
                m.add(ultima >= n)
            dadas = sum(v for vs in horas.values() for v in vs) + len(ya)
            una = int(de == "grupo")
            son = max(con) - min(con) + 1 - len(con) - una if con else 0
            partido = 0
            if de == "docente":  # va en la mañana y regresa en la tarde: se vale
                partido = self._var(m, 1, son > PARTIDO, peso * PARTIDO)
                son = 0 if son > PARTIDO else son
            muertas = self._var(m, lo_ultimo, max(0, son), peso)
            m.add(muertas + lo_ultimo * partido >= ultima - primera + 1 - dadas - una)
            if de == "grupo":
                hay = {n: 1 if n in ya else sum(vs) for n, vs in horas.items()}
                hay |= dict.fromkeys(ya, 1)
                entra = self.turno_de[pk].desde
                for n in range(entra, min(entra + CERCA + 1, lo_ultimo)):
                    aun_no = self._var(m, 1, bool(con) and min(con) > n, 1)
                    antes = sum(v for x, v in hay.items() if x <= n)
                    for x, v in hay.items():
                        if x > n:
                            m.add(aun_no + antes >= v)
                for n in range(1, lo_ultimo - SIN_COMER + 1):
                    rato = set(range(n, n + SIN_COMER + 1))
                    vs = [v for x in rato for v in horas.get(x, [])]
                    pasa = self._var(m, 1, con >= rato, 2)
                    m.add(sum(vs) + len(ya & rato) <= SIN_COMER + pasa)

    @staticmethod
    def _partir_de(m: cp_model.CpModel, s: cp_model.CpSolver) -> None:
        """Lo que sigue se busca a partir de lo que ya se encontró."""
        m.clear_hints()
        for pk in range(len(m.proto.variables)):
            v = m.get_int_var_from_proto_index(pk)
            m.add_hint(v, s.value(v))

    # --- 3. En qué aula -------------------------------------------------------------

    def elegir_aulas(self) -> None:
        """La más chica en que quepan, y la misma toda la semana si se puede."""
        sin_salon = [b for b in self.bloques if not b.salon]
        if not self.aulas or not sin_salon:
            return
        m = cp_model.CpModel()
        costo, por_salon, misma = [], defaultdict(list), defaultdict(list)
        opciones, con_salon = [], []
        for b in sin_salon:
            alumnos = b.alumnos
            suyas = {}
            for s in self._caben_en(alumnos, self.aulas):
                if set(b.horas) & self.ocupado["salon", s.pk]:
                    continue
                suyas[s] = v = m.new_bool_var("")
                sobran = max(0, lugares(s) - alumnos) if s.lugares and alumnos else 0
                costo.append(sobran * b.largo * v)
                misma[b.cursos[0].clase.pk, s.pk].append(v)
                for h in b.horas:
                    por_salon[s.pk, h].append(v)
            m.add_at_most_one(suyas.values())
            con_salon.append(b.largo * len(b.cursos) * sum(suyas.values()))
            opciones.append((b, suyas))
        for vs in por_salon.values():
            m.add_at_most_one(vs)
        for vs in misma.values():
            m.add_max_equality(usa := m.new_bool_var(""), vs)
            costo.append(5 * usa)
        m.maximize(sum(con_salon))
        if s := self._resolver(m, self.segundos / 9):
            self._partir_de(m, s)
        m.minimize(sum(costo) - 10_000 * sum(con_salon))
        s = self._resolver(m, self.segundos / 9) or s
        if not s:
            return
        for b, suyas in opciones:
            b.salon = next((x for x, v in suyas.items() if s.value(v)), None)

    # --- Guardar y contar -------------------------------------------------------------

    @transaction.atomic
    def guardar(self) -> None:
        """Cambia lo que había puesto el sistema por lo nuevo."""
        grupos = Grupo.objects.filter(periodo=self.periodo).order_by("pk")
        list(grupos.select_for_update().values_list("pk"))
        if de_mano(self.periodo) != self.antes:
            raise CambioMientrasError
        quitar_lo_automatico(self.periodo)
        for c in self.cursos:
            # El único que la da: si ya lo había puesto el sistema, se acaba de quitar.
            if c.docente and (c.clase.docente_automatico or not c.clase.docente_id):
                c.clase.docente_id, c.clase.docente_automatico = c.docente, True
                c.clase.save(update_fields=["docente", "docente_automatico"])
        Hora.objects.bulk_create(
            Hora(
                clase=c.clase,
                dia=h // 100,
                numero=h % 100,
                salon=b.salon,
                automatica=True,
            )
            for b in self.bloques
            for c in b.cursos
            for h in b.horas
        )

    def armar(self) -> dict:
        """Los tres pasos; devuelve cómo quedó."""
        self.repartir()
        self.acomodar()
        self.elegir_aulas()
        self.guardar()
        return self.resumen()

    def resumen(self) -> dict:
        """Cuánto se logró y qué falta, para decidir qué corregir."""
        nombres = dict(
            Empleado.objects.filter(
                pk__in={c.docente for c in self.cursos} - {None}
            ).values_list("pk", "nombre")
        )
        puestas = defaultdict(int)
        for b in self.bloques:
            for c in b.cursos:
                puestas[c.clase.pk, b.practica] += b.largo
        sin_aula = defaultdict(int)
        for b in self.bloques if self.aulas else []:
            for c in b.cursos if not b.salon else []:
                sin_aula[c.clase.pk] += b.largo
        faltan, sin_docente = [], []
        for c in self.cursos:
            de = {
                "grupo": c.clase.grupo_id,
                "grupo_texto": str(c.grupo),
                "materia": c.clase.materia.nombre,
            }
            if por := self.sin_docente.get(c.clase.pk):
                sin_docente.append({**de, "por": por})
            if falta := sin_aula[c.clase.pk]:
                por = "Ya tiene día y hora, pero no quedó un aula libre."
                faltan.append({**de, "horas": falta, "por": por})
            for practica, horas in ((False, c.teoria), (True, c.practica)):
                if falta := horas - puestas[c.clase.pk, practica]:
                    por = self._por_que(c, nombres.get(c.docente, ""), practica, falta)
                    faltan.append({**de, "horas": falta, "por": por})
        return {
            "horas": sum(c.faltan + len(c.a_mano) for c in self.cursos),
            "puestas": sum(puestas.values()) + sum(len(c.a_mano) for c in self.cursos),
            "faltan": faltan,
            "sin_docente": sin_docente,
            "juntas": [
                {
                    "materia": c.clase.materia.nombre,
                    "grupos": [str(x.grupo) for x in c.todos],
                    "practica_aparte": bool(c.practica and not c.practica_junta),
                }
                for c in self.van
                if c.siguen
            ],
            "fuera_de_turno": self._fuera_de_turno(),
            "opciones": self._con_opcion(),
            **self._preferencias(nombres),
            **self._salones(),
        }

    def _por_que(self, c: _Curso, nombre: str, practica: bool, falta: int) -> str:
        """Lo primero que hay que revisar para que quepa."""
        if docente := c.docente:
            turno = self.turno_de[c.clase.grupo_id]
            suyas = self._horas_de(self.bloques)["docente", docente]
            suyas |= self.ocupado["docente", docente] | self.no_puede[docente]
            if len(self._del_turno(turno, de_mas=CERCA) - suyas) < falta:
                return f"{nombre} no tiene más horas cerca del turno {turno.nombre}."
        if practica:
            donde = ", ".join(s.nombre for s in c.laboratorios)
            return f"No quedó lugar en {donde} cuando pueden el grupo y su docente."
        return "No quedó una hora en que puedan el grupo, su docente y un aula."

    def _fuera_de_turno(self) -> list[dict]:
        """Los grupos que entran antes o salen después, y de qué hora a qué hora van."""
        horas = self._horas_de(self.bloques)
        fuera = []
        for pk, turno in self.turno_de.items():
            suyas = [h % 100 for h in horas["grupo", pk] | self.ocupado["grupo", pk]]
            entra, sale = min(suyas, default=turno.desde), max(suyas, default=0)
            if entra < turno.desde or sale > turno.hasta:
                que = {
                    "grupo": pk,
                    "grupo_texto": str(self.grupos[pk]),
                    "turno": turno.nombre,
                    "horas": rango(entra, sale),
                }
                fuera.append(que)
        return fuera

    def _con_opcion(self) -> dict:
        """Cuántas materias puede llevar el alumno con otro docente sin empalmarse."""
        horas = defaultdict(set)
        for c in self.cursos:
            horas[c] |= {h.dia * 100 + h.numero for h in c.a_mano}
        for b in self.bloques:
            for c in b.cursos:
                horas[c].update(b.horas)
        con = 0
        for c, otras in self.opciones.items():
            demas = [horas[x] for x in self.del_grupo[c.clase.grupo_id] if x is not c]
            ocupadas = set().union(*demas)
            con += any(horas[x] and ocupadas.isdisjoint(horas[x]) for x in otras)
        return {"con": con, "de": len(self.opciones)}

    def _preferencias(self, nombres: dict[int, str]) -> dict:
        """Cuántas horas quedaron como las quería cada docente que lo dijo."""
        bien, fuera = 0, defaultdict(int)
        for b in self.bloques:
            d = b.cursos[0].docente
            if self.prefiere[d]:
                mal = len(set(b.horas) - self.prefiere[d])
                bien += b.largo - mal
                fuera[d] += mal
        return {
            "preferidas": bien,
            "no_preferidas": [
                {"docente": nombres[d], "horas": n} for d, n in fuera.items() if n
            ],
        }

    def _salones(self) -> dict:
        """Qué tanto se usan las aulas en cada turno, y los grupos que no caben."""
        en_aula = defaultdict(int)
        for b in self.bloques:
            if b.salon and b.salon.tipo == Salon.Tipo.AULA:
                for h in b.horas:
                    en_aula[h] += 1
        for s in self.aulas:
            for h in self.ocupado["salon", s.pk]:
                en_aula[h] += 1
        no_caben = {
            (g.pk, s.pk): {
                "grupo": g.pk,
                "grupo_texto": str(g),
                "salon": s.nombre,
                "alumnos": b.alumnos,
                "lugares": s.lugares,
            }
            for b in self.bloques
            for g in (c.grupo for c in b.cursos)
            if (s := b.salon) and s.lugares and b.alumnos > s.lugares
        }
        return {
            "uso": [
                {
                    "turno": t.nombre,
                    "grupos": sum(x == t for x in self.turno_de.values()),
                    "aulas": round(
                        100
                        * sum(en_aula[h] for h in self._del_turno(t))
                        / (len(self.aulas) * len(self._del_turno(t)))
                    ),
                }
                for t in self.turnos
            ]
            if self.aulas
            else [],
            "no_caben": list(no_caben.values()),
        }
