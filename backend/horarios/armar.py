"""El horario de un semestre, armado por el sistema.

Va en tres pasos, porque decidirlo todo a la vez tardaría demasiado:

1. quién da cada materia y en qué turno va cada grupo;
2. qué día y a qué hora es cada clase, y en qué laboratorio las prácticas;
3. en qué aula: los grupos se mueven, y cada uno va a la más chica en que quepa.

Lo que una persona puso a mano no se toca. Que no choquen grupo, docente ni salón, y a
qué horas no puede el docente, se cumple siempre; lo que prefiere se busca, pero antes
que dejar una clase sin hora se le pone en otra. Lo que no cupo se dice.
"""

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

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
    MateriaDeDocente,
    Salon,
    Turno,
)

SEGUNDOS = 90  # lo más que se busca que quepan todas; en total, unos tres minutos
HILOS = 2  # con más no mejora, y cada uno pide unos 200 MB
SIN_LIMITE = 1000  # lugares de un salón que no los tiene anotados


class CambioMientrasError(Exception):
    """Alguien cambió algo a mano mientras se armaba."""


@dataclass
class _Curso:
    """Una clase por acomodar: lo que ya tiene a mano y lo que le falta."""

    clase: Clase
    docente: int | None
    a_mano: list[Hora]
    laboratorios: list[Salon]
    teoria: int = 0
    practica: int = 0  # la que va en laboratorio
    carga: int = 0  # lo que suma a su docente
    con: int | None = None  # quien ya la da a otro grupo con el que se toma junta
    de_a: int | None = None  # de cuántas horas seguidas la quiere su docente

    @property
    def grupo(self) -> Grupo:
        return self.clase.grupo

    @property
    def faltan(self) -> int:
        return self.teoria + self.practica

    @property
    def seguidas(self) -> int:
        """Lo más de un día; el límite de la materia va antes que lo que él quiera."""
        materia = self.clase.materia
        return materia.seguidas or max(materia.lo_mas_seguidas, self.de_a or 0)

    @property
    def sesiones(self) -> list[int]:
        """De cuántas horas puede ser una práctica: mínimo dos, por el montaje."""
        lo_mas = self.clase.materia.seguidas or max(3, self.seguidas)
        lo_mas = min(self.practica, lo_mas)
        de_a_una = lo_mas == 1 or (lo_mas == 2 and self.practica % 2)  # noqa: PLR2004
        return list(range(1 if de_a_una else 2, lo_mas + 1))


@dataclass
class _Bloque:
    """Una o más horas seguidas de un curso."""

    curso: _Curso
    empieza: int
    largo: int
    practica: bool
    va: object  # la variable
    salon: Salon | None = None

    @property
    def horas(self) -> range:
        return range(self.empieza, self.empieza + self.largo)


def lugares(salon: Salon) -> int:
    """Cuántos caben; si no se sabe, que no estorbe."""
    return salon.lugares or SIN_LIMITE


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
        self.maximas: dict[int, int] = {}
        self.dan = defaultdict(dict)  # materia o equivalencia: {docente: cómo la da}
        for d in Docencia.objects.prefetch_related("materias__materia"):
            quien = d.empleado_id
            self.no_puede[quien] = set(d.no_puede)
            self.prefiere[quien] = set(d.prefiere) - self.no_puede[quien]
            if d.horas_maximas is not None:
                self.maximas[quien] = d.horas_maximas
            for m in d.materias.all():
                de = m.materia.equivalencia or m.materia_id
                self.dan[de][quien] = m

    def _leer_cursos(self, activos: set[int]) -> None:
        self.ocupado = defaultdict(set)  # ("grupo" | "docente" | "salon", id): horas
        self.cursos: list[_Curso] = []
        clases = (
            Clase.objects.filter(grupo__periodo=self.periodo)
            .select_related("materia", "grupo__plan__carrera", "grupo__turno")
            .prefetch_related("materia__laboratorios", "horas")
            .order_by("grupo", "pk")
        )
        ya_dadas: dict[tuple, _Curso] = {}  # las que se toman juntas se cuentan una vez
        self.juntos: list[tuple[_Curso, _Curso]] = []
        for c in clases:
            a_mano = [h for h in c.horas.all() if not h.automatica]
            labs = [s for s in c.materia.laboratorios.all() if s.pk in activos]
            curso = _Curso(
                clase=c,
                docente=None if c.docente_automatico else c.docente_id,
                a_mano=a_mano,
                laboratorios=labs,
                carga=c.materia.horas,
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
                    otro = ya_dadas.setdefault((h.salon_id, hora), curso)
                    if otro is not curso:
                        curso.carga -= 1
                        self.juntos.append((otro, curso))
            self.cursos.append(curso)
        for a, b in self.juntos:
            a.con, b.con = a.con or b.docente, b.con or a.docente
        self.grupos = {c.clase.grupo_id: c.grupo for c in self.cursos}

    def _candidatos(self, curso: _Curso) -> list[int]:
        """Quienes la pueden dar, si pueden a las horas que ya tiene a mano."""
        if ya_la_da := curso.docente or curso.con:
            return [ya_la_da]
        ya = {h.dia * 100 + h.numero for h in curso.a_mano}
        materia = curso.clase.materia
        quienes = self.dan.get(materia.equivalencia or materia.pk, {})
        return [d for d in quienes if not ya & self.no_puede[d]]

    def _como_la_da(
        self, curso: _Curso, docente: int | None
    ) -> MateriaDeDocente | None:
        materia = curso.clase.materia
        return self.dan.get(materia.equivalencia or materia.pk, {}).get(docente)

    def _del_turno(self, *turnos: Turno) -> set[int]:
        return {
            dia * 100 + n
            for dia in self.dias
            for t in turnos
            for n in range(t.desde, t.hasta + 1)
        }

    def _caben_en(self, alumnos: int | None, salones: list[Salon]) -> list[Salon]:
        """Los que alcanzan; si no hay, los más grandes: peor es quedarse sin clase."""
        if not salones:
            return []
        hace_falta = min(alumnos or 0, max(map(lugares, salones)))
        return [s for s in salones if lugares(s) >= hace_falta]

    @staticmethod
    def _resolver(modelo, segundos: float) -> cp_model.CpSolver | None:
        """La mejor respuesta que dé tiempo de encontrar, si encontró alguna."""
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = segundos
        solver.parameters.num_workers = HILOS
        hay = solver.solve(modelo) in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        return solver if hay else None

    # --- 1. Quién la da y en qué turno ----------------------------------------------

    def repartir(self) -> None:
        """Llena ``turno_de`` y el docente de cada curso que no lo tiene."""
        m = cp_model.CpModel()
        costo = []
        t = {}
        for pk, g in self.grupos.items():
            opciones = [k for k, x in enumerate(self.turnos) if g.turno in (None, x)]
            opciones = opciones or list(range(len(self.turnos)))
            for k in opciones:
                t[pk, k] = m.new_bool_var("")
            m.add_exactly_one(t[pk, k] for k in opciones)
        # Los turnos, parejos: así las aulas se aprovechan todo el día.
        for k in range(len(self.turnos)):
            suyos = [(1, v) for (_pk, x), v in t.items() if x == k]
            self._tope(m, costo, 30, -(-len(self.grupos) // len(self.turnos)), suyos)
        w = {}
        self.sin_candidato: dict[int, str] = {}  # por qué no tiene a nadie
        for i, c in enumerate(self.cursos):
            quienes = self._candidatos(c)
            suyas = []
            for d in quienes:
                for k in range(len(self.turnos)):
                    if (c.clase.grupo_id, k) not in t:
                        continue
                    libres = self._del_turno(self.turnos[k]) - self.no_puede[d]
                    if not c.docente and not _cabe(c, libres):
                        continue
                    w[i, d, k] = v = m.new_bool_var("")
                    suyas.append(v)
                    m.add_implication(v, t[c.clase.grupo_id, k])
                    costo.append(-self._gusto(c, d, k) * v)
            if not suyas:
                self.sin_candidato[c.clase.pk] = (
                    "Quienes la dan no pueden a esas horas."
                    if quienes
                    else "Nadie la tiene anotada entre las que da."
                )
            else:
                va = sum(suyas)
                m.add(va == 1) if c.docente else m.add(va <= 1)
                costo.append(-1000 * c.clase.materia.horas * va)
        self._sin_pasarse(m, t, w, costo)
        self._los_que_van_juntos(m, w)
        m.minimize(sum(costo))
        s = self._resolver(m, self.segundos / 9)
        self.turno_de = {pk: self.turnos[k] for (pk, k), v in t.items() if s.value(v)}
        self.quien = {
            self.cursos[i].clase.pk: c.docente for i, c in enumerate(self.cursos)
        }
        for (i, d, _k), v in w.items():
            if s.value(v):
                self.quien[self.cursos[i].clase.pk] = d

    def _gusto(self, curso: _Curso, docente: int, turno: int) -> int:
        """Qué tanto le acomoda: la materia que prefiere y las horas que prefiere."""
        como = self._como_la_da(curso, docente)
        gusto = 20 * bool(como and como.prefiere)
        if quiere := self.prefiere[docente]:
            suyas = len(quiere & self._del_turno(self.turnos[turno]))
            gusto += 20 * min(suyas, curso.carga) // max(1, curso.carga)
        return gusto

    def _sin_pasarse(self, m, t, w, costo) -> None:
        """Que a cada docente, aula y laboratorio le quepan sus horas en esos turnos."""
        n = range(len(self.turnos))
        juntas = [ks for r in n for ks in combinations(n, r + 1)]
        de_docente = defaultdict(list)
        for (i, d, k), v in w.items():
            de_docente[d].append((self.cursos[i], k, v))
        for d, suyas in de_docente.items():
            total = sum(c.carga * v for c, _k, v in suyas)
            if d in self.maximas:
                fijas = sum(c.carga for c in self.cursos if c.docente == d)
                m.add(total <= max(fijas, self.maximas[d]))
            for ks in juntas:
                puede = self._del_turno(*(self.turnos[k] for k in ks))
                puede -= self.no_puede[d]
                # Más de lo que vale darla: mejor decir que falta docente que ponerle a
                # uno que no puede, y dejar al grupo sin esas horas.
                self._tope(
                    m, costo, 1500, len(puede),
                    [(c.faltan, v) for c, k, v in suyas if k in ks],
                )  # fmt: skip
            # Reparto parejo: lo que pasa de 15 y de 25 horas pesa más.
            for tope in (15, 25):
                self._tope(m, costo, 2, tope, [(c.carga, v) for c, _k, v in suyas])
        teoria, practica = defaultdict(int), defaultdict(int)
        for c in self.cursos:
            pk = c.clase.grupo_id
            if self.aulas:
                teoria[pk] += c.teoria
            if c.practica:
                donde = frozenset(
                    s.pk for s in self._caben_en(c.grupo.alumnos, c.laboratorios)
                )
                practica[donde, pk] += c.practica
        exigen = [
            (
                sum(lugares(s) >= cupo for s in self.aulas),
                {
                    pk: h
                    for pk, h in teoria.items()
                    if cupo <= min(lugares(s) for s in self._aulas_de(pk))
                },
            )
            for cupo in sorted({lugares(s) for s in self.aulas})
        ]
        exigen += [
            (len(donde), {pk: h for (de, pk), h in practica.items() if de <= donde})
            for donde in {de for de, _pk in practica}
        ]
        for cuantos, horas in exigen:
            for ks in juntas:
                cupo = cuantos * len(self._del_turno(*(self.turnos[k] for k in ks)))
                van = [(horas.get(pk, 0), v) for (pk, k), v in t.items() if k in ks]
                self._tope(m, costo, 1000, cupo * 9 // 10, van)
        for (pk, k), v in t.items():
            caben = self._del_turno(self.turnos[k]) - self.ocupado["grupo", pk]
            lleva = sum(c.faltan for c in self.cursos if c.clase.grupo_id == pk)
            costo.append(300 * max(0, lleva - len(caben)) * v)

    def _aulas_de(self, grupo: int) -> list[Salon]:
        return self._caben_en(self.grupos[grupo].alumnos, self.aulas)

    @staticmethod
    def _tope(m, costo, peso: int, tope: int, horas: list[tuple]) -> None:
        """Pasarse se puede, pero cuesta: así siempre hay respuesta."""
        lo_mas = sum(h for h, _v in horas)
        if lo_mas <= tope:
            return
        de_mas = m.new_int_var(0, lo_mas, "")
        m.add(sum(h * v for h, v in horas) <= tope + de_mas)
        costo.append(peso * de_mas)

    def _los_que_van_juntos(self, m, w) -> None:
        """Dos grupos que toman juntos una clase tienen al mismo docente."""
        lugar = {id(c): i for i, c in enumerate(self.cursos)}
        for a, b in self.juntos:
            i, j = lugar[id(a)], lugar[id(b)]
            if a.docente or b.docente:
                continue
            for d in {d for (x, d, _k) in w if x in (i, j)}:
                uno = sum(v for (x, e, _k), v in w.items() if (x, e) == (i, d))
                otro = sum(v for (x, e, _k), v in w.items() if (x, e) == (j, d))
                m.add(uno == otro)
        # A la misma hora, un docente solo está en una clase de las puestas a mano.
        a_esa_hora = defaultdict(list)
        for i, c in enumerate(self.cursos):
            if not c.docente:
                for h in c.a_mano:
                    a_esa_hora[h.dia * 100 + h.numero, h.salon_id].append(i)
        fijas = defaultdict(set)
        for c in self.cursos:
            if c.docente:
                for h in c.a_mano:
                    fijas[c.docente].add((h.dia * 100 + h.numero, h.salon_id))
        for (hora, salon), quienes in a_esa_hora.items():
            otros = [
                j
                for (h, s), js in a_esa_hora.items()
                if h == hora and (s != salon or not s)
                for j in js
            ]
            for (i, d, _k), v in w.items():
                if i not in quienes:
                    continue
                if any(h == hora and (s != salon or not s) for h, s in fijas[d]):
                    m.add(v == 0)
                for j in otros:
                    if j > i:
                        m.add(
                            v + sum(x for (y, e, _), x in w.items() if (y, e) == (j, d))
                            <= 1
                        )

    # --- 2. Qué día y a qué hora ----------------------------------------------------

    def acomodar(self) -> None:
        """Llena ``bloques``: los que van, con el laboratorio de las prácticas."""
        m = cp_model.CpModel()
        for c in self.cursos:
            if d := self.quien[c.clase.pk]:
                self.ocupado["docente", d] |= {h.dia * 100 + h.numero for h in c.a_mano}
        self.faltas, self.costo = [], []
        self.usan = defaultdict(list)  # ("grupo", id, hora): variables
        posibles: list[_Bloque] = []
        for c in self.cursos:
            posibles += self._bloques(m, c)
        en_aula = defaultdict(list)
        for b in posibles:
            pk, d = b.curso.clase.grupo_id, self.quien[b.curso.clase.pk]
            for h in b.horas:
                self.usan["grupo", pk, h].append(b.va)
                if d:
                    self.usan["docente", d, h].append(b.va)
                if b.salon:
                    self.usan["salon", b.salon.pk, h].append(b.va)
                elif self.aulas:
                    en_aula[h].append((min(map(lugares, self._aulas_de(pk))), b.va))
        for vs in self.usan.values():
            m.add_at_most_one(vs)
        for h, vs in en_aula.items():
            for cupo in {x for x, _v in vs}:
                libres = sum(
                    lugares(s) >= cupo and h not in self.ocupado["salon", s.pk]
                    for s in self.aulas
                )
                m.add(sum(v for x, v in vs if x >= cupo) <= libres)
        # Primero, que quepan todas; con eso ya seguro, el mejor acomodo.
        m.minimize(sum(self.faltas))
        s = self._resolver(m, self.segundos)
        m.add(sum(self.faltas) <= round(s.objective_value))
        for v in [*(b.va for b in posibles), *self.faltas]:
            m.add_hint(v, s.value(v))
        self._sin_huecos(m, "grupo", 3, s)
        self._sin_huecos(m, "docente", 1, s)
        m.minimize(sum(self.costo))
        s = self._resolver(m, self.segundos / 2) or s
        self.bloques = [b for b in posibles if s.value(b.va)]

    def _bloques(self, m, c: _Curso) -> list[_Bloque]:
        """Dónde podría ir cada parte del curso, y cuánto cuesta."""
        pk, d = c.clase.grupo_id, self.quien[c.clase.pk]
        libres = self._del_turno(self.turno_de[pk]) - self.ocupado["grupo", pk]
        libres -= self.no_puede[d] | self.ocupado["docente", d] if d else set()
        como = self._como_la_da(c, d)
        c.de_a = como and como.de_a
        usados = {h.dia for h in c.a_mano}
        otros_dias = {h for h in libres if h // 100 not in usados}
        if _cabe(c, otros_dias):  # si no, se repite un día de los puestos a mano
            libres = otros_dias
        labs = self._caben_en(c.grupo.alumnos, c.laboratorios)
        por_dia, bloques = defaultdict(list), []

        def poner(largo, practica, salon=None):
            suyos = []
            for h in sorted(libres):
                horas = set(range(h, h + largo))
                if not horas <= libres:
                    continue
                if salon and horas & self.ocupado["salon", salon.pk]:
                    continue
                b = _Bloque(c, h, largo, practica, m.new_bool_var(""), salon)
                por_dia[h // 100].append(b.va)
                if c.de_a:
                    self.costo.append(3 * largo * abs(largo - c.de_a) * b.va)
                elif largo > 2:  # noqa: PLR2004
                    self.costo.append((largo - 2) * b.va)
                if d and self.prefiere[d]:
                    self.costo.append(4 * len(horas - self.prefiere[d]) * b.va)
                if h >= 600:  # noqa: PLR2004 (sábado)
                    self.costo.append(2 * largo * b.va)
                suyos.append(b)
            bloques.extend(suyos)
            return suyos

        def completar(vs, horas):
            falta = m.new_int_var(0, horas, "")
            m.add(sum(vs) + falta == horas)
            self.faltas.append(falta)

        if c.teoria:
            largos = range(1, min(c.teoria, c.seguidas) + 1)
            teoria = [b for n in largos for b in poner(n, False)]
            completar([b.largo * b.va for b in teoria], c.teoria)
        if c.practica:
            en_lab = [b for s in labs for n in c.sesiones for b in poner(n, True, s)]
            completar([b.largo * b.va for b in en_lab], c.practica)
        for vs in por_dia.values():
            m.add_at_most_one(vs)
        return bloques

    def _sin_huecos(self, m, de: str, peso: int, antes: cp_model.CpSolver) -> None:
        """Entre la primera y la última clase del día, las menos horas muertas.

        ``antes`` es el acomodo del que se parte: con él no se empieza de cero.
        """
        dias = defaultdict(dict)
        for (que, pk, h), vs in self.usan.items():
            if que == de:
                dias[pk, h // 100][h % 100] = vs
        for (pk, dia), horas in dias.items():
            ya = {h % 100 for h in self.ocupado[de, pk] if h // 100 == dia}
            lo_ultimo = max([*horas, *ya])
            primera = m.new_int_var(1, lo_ultimo + 1, "")
            ultima = m.new_int_var(0, lo_ultimo, "")
            for n, vs in horas.items():
                m.add(primera <= n + (lo_ultimo + 1 - n) * (1 - sum(vs)))
                m.add(ultima >= n * sum(vs))
            for n in ya:
                m.add(primera <= n)
                m.add(ultima >= n)
            muertas = m.new_int_var(0, lo_ultimo, "")
            dadas = sum(v for vs in horas.values() for v in vs) + len(ya)
            m.add(muertas >= ultima - primera + 1 - dadas)
            con = ya | {n for n, vs in horas.items() if any(map(antes.value, vs))}
            m.add_hint(primera, min(con, default=lo_ultimo + 1))
            m.add_hint(ultima, max(con, default=0))
            m.add_hint(muertas, max(con) - min(con) + 1 - len(con) if con else 0)
            self.costo.append(peso * muertas)

    # --- 3. En qué aula -------------------------------------------------------------

    def elegir_aulas(self) -> None:
        """La más chica en que quepan, y la misma toda la semana si se puede."""
        sin_salon = [b for b in self.bloques if not b.salon]
        if not self.aulas or not sin_salon:
            return
        m = cp_model.CpModel()
        costo, por_salon, misma = [], defaultdict(list), defaultdict(list)
        opciones = []
        for b in sin_salon:
            alumnos = b.curso.grupo.alumnos or 0
            suyas = {}
            for s in self._aulas_de(b.curso.clase.grupo_id):
                if set(b.horas) & self.ocupado["salon", s.pk]:
                    continue
                suyas[s] = v = m.new_bool_var("")
                sobran = max(0, lugares(s) - alumnos) if s.lugares and alumnos else 0
                costo.append(sobran * b.largo * v)
                misma[b.curso.clase.pk, s.pk].append(v)
                for h in b.horas:
                    por_salon[s.pk, h].append(v)
            m.add_at_most_one(suyas.values())
            costo.append(-10_000 * b.largo * sum(suyas.values()))
            opciones.append((b, suyas))
        for vs in por_salon.values():
            m.add_at_most_one(vs)
        for vs in misma.values():
            m.add_max_equality(usa := m.new_bool_var(""), vs)
            costo.append(5 * usa)
        m.minimize(sum(costo))
        s = self._resolver(m, self.segundos / 9)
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
            if not c.docente and (d := self.quien[c.clase.pk]):
                c.clase.docente_id, c.clase.docente_automatico = d, True
                c.clase.save(update_fields=["docente", "docente_automatico"])
        Hora.objects.bulk_create(
            Hora(
                clase=b.curso.clase,
                dia=h // 100,
                numero=h % 100,
                salon=b.salon,
                automatica=True,
            )
            for b in self.bloques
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
                pk__in=set(self.quien.values()) - {None}
            ).values_list("pk", "nombre")
        )
        puestas = defaultdict(int)
        for b in self.bloques:
            puestas[b.curso.clase.pk, b.practica] += b.largo
        faltan, sin_docente = [], []
        for c in self.cursos:
            de = {
                "grupo": c.clase.grupo_id,
                "grupo_texto": str(c.grupo),
                "materia": c.clase.materia.nombre,
            }
            if not (d := self.quien[c.clase.pk]):
                llenos = "A quienes la dan ya no les caben más horas."
                por = self.sin_candidato.get(c.clase.pk, llenos)
                sin_docente.append({**de, "por": por})
            for practica, horas in ((False, c.teoria), (True, c.practica)):
                if falta := horas - puestas[c.clase.pk, practica]:
                    por = self._por_que(c, d, nombres.get(d, ""), practica, falta)
                    faltan.append({**de, "horas": falta, "por": por})
        return {
            "horas": sum(c.faltan + len(c.a_mano) for c in self.cursos),
            "puestas": sum(b.largo for b in self.bloques)
            + sum(len(c.a_mano) for c in self.cursos),
            "faltan": faltan,
            "sin_docente": sin_docente,
            **self._preferencias(nombres),
            **self._salones(),
        }

    def _por_que(self, c: _Curso, docente, nombre: str, practica: bool, falta: int):
        """Lo primero que hay que revisar para que quepa."""
        turno = self.turno_de[c.clase.grupo_id]
        del_turno = self._del_turno(turno)
        if docente:
            puede = del_turno - self.no_puede[docente]
            suyas = {
                h
                for b in self.bloques
                for h in b.horas
                if self.quien[b.curso.clase.pk] == docente
            }
            if len(puede - suyas) < falta:
                return f"{nombre} ya no tiene horas en el turno {turno.nombre}."
        if practica:
            donde = ", ".join(s.nombre for s in c.laboratorios)
            return f"No quedó lugar en {donde} cuando pueden el grupo y su docente."
        lleva = sum(
            x.faltan for x in self.cursos if x.clase.grupo_id == c.clase.grupo_id
        )
        if lleva > len(del_turno - self.ocupado["grupo", c.clase.grupo_id]):
            return f"El grupo lleva más horas de las que tiene el turno {turno.nombre}."
        return "No quedó una hora en que puedan el grupo, su docente y un aula."

    def _preferencias(self, nombres: dict[int, str]) -> dict:
        """Cuántas horas quedaron como las quería cada docente que lo dijo."""
        bien, fuera = 0, defaultdict(int)
        for b in self.bloques:
            d = self.quien[b.curso.clase.pk]
            if d and self.prefiere[d]:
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
        horas = [
            (s, h, b.curso.grupo)
            for b in self.bloques
            if (s := b.salon)
            for h in b.horas
        ]
        en_aula = defaultdict(int)
        for s, h, _g in horas:
            if s.tipo == Salon.Tipo.AULA:
                en_aula[h] += 1
        for s in self.aulas:
            for h in self.ocupado["salon", s.pk]:
                en_aula[h] += 1
        no_caben = {
            (g.pk, s.pk): {
                "grupo": g.pk,
                "grupo_texto": str(g),
                "salon": s.nombre,
                "alumnos": g.alumnos,
                "lugares": s.lugares,
            }
            for s, _h, g in horas
            if s.lugares and g.alumnos and g.alumnos > s.lugares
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
