"""La asistencia de los docentes: qué clases tocaban y con qué se registraron.

Cada quien checa al llegar, con su celular, escaneando el código de un checador; también
cuentan el archivo del reloj y lo que anota una persona. Nada se guarda como falta: se
ve qué clases no tienen registro, y una persona decide si se justifican.
"""

import hashlib
import secrets
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core import signing
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from constancias.empleados import machote
from constancias.models import Empleado, permisos_de
from constancias.periodos import es_inhabil, recesos

from . import horario
from .models import (
    ENTRADA,
    MINUTOS,
    Celular,
    Checador,
    ClaseDelDia,
    DiaDeClases,
    DiasDeClase,
    Hora,
    Justificacion,
    Registro,
)

CAMBIA = 15  # segundos que dura cada código en la pantalla…
SIRVE = 45  # …y los que sirve, para que alcance a abrirse
OTRA_VEZ = timedelta(minutes=2)  # si se escanea dos veces, es la misma
LIBRE = 60  # minutos sin clase que no piden checar otra vez
ANTES = 120  # minutos antes de la clase desde los que cuenta haber llegado
A_TIEMPO, TARDE, SIN_REGISTRO, JUSTIFICADA, POR_DAR = (
    "a_tiempo",
    "tarde",
    "sin_registro",
    "justificada",
    "por_dar",
)
COLUMNAS = (
    ("Fecha", "fecha", 12, "dd/mm/yyyy"),
    ("Expediente", "expediente", 12, "@"),
    ("Docente", "docente", 40, "General"),
    ("Empieza", "inicio", 9, "@"),
    ("Termina", "fin", 9, "@"),
    ("Materia", "materia", 40, "General"),
    ("Grupos", "grupos", 24, "General"),
    ("Salón", "salon", 18, "General"),
    ("Cómo quedó", "estado", 16, "General"),
    ("Minutos tarde", "minutos", 13, "0"),
    ("Se registró", "registro", 12, "@"),
    ("Cómo se registró", "origen", 22, "General"),
    ("Justificación", "justificacion", 34, "General"),
)
EN_TEXTO = {
    A_TIEMPO: "A tiempo",
    TARDE: "Tarde",
    SIN_REGISTRO: "Sin registro",
    JUSTIFICADA: "Justificada",
    POR_DAR: "Por dar",
}


def _no(mensaje: str) -> ValidationError:
    return ValidationError({"non_field_errors": [mensaje]})


# --- Qué clases tocaban ------------------------------------------------------
def _hora(numero: int) -> time:
    """La del reloj en que empieza esa clase del día."""
    minutos = ENTRADA + (numero - 1) * MINUTOS
    return time(minutos // 60, minutos % 60)


def _del_horario(curso: DiasDeClase) -> dict[int, list[dict]]:
    """Por día de la semana, las clases de cada docente; lo seguido va junto."""
    horas = (
        Hora.objects.filter(
            horario.a_la_vista(),
            clase__grupo__periodo=curso.periodo,
            clase__docente__isnull=False,
        )
        .select_related("clase__materia", "clase__grupo__plan__carrera", "salon")
        .order_by("dia", "clase__docente", "numero", "clase__grupo", "pk")
    )
    ratos: dict[tuple, list[Hora]] = defaultdict(list)
    for h in horas:  # dos grupos juntos son una sola clase
        ratos[h.dia, h.clase.docente_id, h.numero].append(h)
    semana, antes = defaultdict(list), None
    for (dia, docente, numero), juntas in ratos.items():
        de = {
            "docente_id": docente,
            "materia": juntas[0].clase.materia.nombre[:200],
            "grupos": ", ".join(str(h.clase.grupo) for h in juntas)[:300],
            "salon": ", ".join(sorted({h.salon.nombre for h in juntas if h.salon})),
        }
        if antes == (dia, numero - 1, de):
            semana[dia][-1]["fin"] = _hora(numero + 1)
        else:
            semana[dia].append(
                {**de, "inicio": _hora(numero), "fin": _hora(numero + 1)}
            )
        antes = (dia, numero, de)
    return semana


def _faltan(curso: DiasDeClase) -> list[date]:
    """Los días que ya pasaron y de los que no se ha tomado el horario."""
    hasta = min(curso.hasta, timezone.localdate() - timedelta(days=1))
    ya = set(curso.dias.values_list("fecha", flat=True))
    dias = (curso.desde + timedelta(n) for n in range((hasta - curso.desde).days + 1))
    return [d for d in dias if d not in ya]


def poner_al_dia() -> None:
    """Toma el horario de los días que ya pasaron, antes de que pueda cambiar."""
    for curso in DiasDeClase.objects.all():
        if not _faltan(curso):
            continue
        with transaction.atomic():
            DiasDeClase.objects.select_for_update().get(pk=curso.pk)
            semana = _del_horario(curso)
            if not semana:  # todavía no se publica: se espera
                continue
            dias = DiaDeClases.objects.bulk_create(
                DiaDeClases(curso=curso, fecha=d) for d in _faltan(curso)
            )
            ClaseDelDia.objects.bulk_create(
                ClaseDelDia(dia=d, **clase)
                for d in dias
                for clase in semana[d.fecha.isoweekday()]
            )


@transaction.atomic
def poner_dias(datos: dict) -> DiasDeClase:
    """De cuándo a cuándo; lo que queda fuera se quita y lo nuevo se toma después."""
    curso, _ = DiasDeClase.objects.update_or_create(
        periodo=datos.pop("periodo"), defaults=datos
    )
    curso.dias.exclude(fecha__range=(curso.desde, curso.hasta)).delete()
    return curso


def _clases(desde: date, hasta: date, docentes: dict) -> list[ClaseDelDia]:
    """Las guardadas de los días que pasaron, y las de hoy según el horario."""
    poner_al_dia()
    clases = list(
        ClaseDelDia.objects.filter(
            dia__fecha__range=(desde, hasta), **docentes
        ).select_related("dia__curso", "docente")
    )
    hoy = timezone.localdate()
    if desde <= hoy <= hasta:
        de_hoy = [
            ClaseDelDia(dia=DiaDeClases(curso=curso, fecha=hoy), **clase)
            for curso in DiasDeClase.objects.filter(desde__lte=hoy, hasta__gte=hoy)
            for clase in _del_horario(curso)[hoy.isoweekday()]
        ]
        quienes = Empleado.objects.in_bulk({c.docente_id for c in de_hoy})
        for c in de_hoy:
            c.docente = quienes[c.docente_id]
        ellos = docentes.get("docente")
        clases += [c for c in de_hoy if ellos is None or c.docente == ellos]
    libres = recesos()
    return [c for c in clases if not es_inhabil(c.dia.fecha, libres)]


# --- Cómo quedó cada una -----------------------------------------------------
def _minutos(hora: time) -> int:
    return hora.hour * 60 + hora.minute


def _bloques(clases: list[ClaseDelDia]) -> list[list[ClaseDelDia]]:
    """Las clases de un docente en un día, juntas mientras no haya un hueco largo."""
    bloques: list[list[ClaseDelDia]] = []
    for c in sorted(clases, key=lambda c: c.inicio):
        if bloques and _minutos(c.inicio) - _minutos(bloques[-1][-1].fin) <= LIBRE:
            bloques[-1].append(c)
        else:
            bloques.append([c])
    return bloques


def _llegadas(bloques: list, registros: list[Registro]) -> dict[int, Registro]:
    """El primer registro de cada bloque; cada uno cuenta para el que le queda cerca.

    El de mucho antes no cuenta: pudo venir a otra cosa e irse.
    """
    llegadas: dict[int, Registro] = {}

    def lejos(n: int, minuto: int) -> int:
        inicio, fin = _minutos(bloques[n][0].inicio), _minutos(bloques[n][-1].fin)
        return max(inicio - minuto, minuto - fin, 0)

    for r in registros:
        minuto = _minutos(timezone.localtime(r.momento).time())
        cerca = min(range(len(bloques)), key=lambda n: (lejos(n, minuto), -n))
        if minuto >= _minutos(bloques[cerca][0].inicio) - ANTES:
            llegadas.setdefault(cerca, r)
    return llegadas


def _estado(c: ClaseDelDia, llego: Registro | None, ahora: datetime) -> tuple[str, int]:
    """Cómo quedó esa clase y, si llegó tarde, con cuántos minutos."""
    limite = _minutos(c.inicio) + c.dia.curso.tolerancia
    if llego:
        minuto = _minutos(timezone.localtime(llego.momento).time())
        if minuto <= limite:
            return A_TIEMPO, 0
        if minuto < _minutos(c.fin):
            return TARDE, minuto - _minutos(c.inicio)
    por_dar = c.dia.fecha == ahora.date() and _minutos(ahora.time()) <= limite
    return (POR_DAR if por_dar else SIN_REGISTRO), 0


def de_rango(desde: date, hasta: date, docente: Empleado | None = None) -> list[dict]:
    """Cada clase que tocaba en esos días y cómo quedó."""
    de = {"docente": docente} if docente else {}
    grupos: dict[tuple, list[ClaseDelDia]] = defaultdict(list)
    for c in _clases(desde, hasta, de):
        grupos[c.docente_id, c.dia.fecha].append(c)
    inicio = timezone.make_aware(datetime.combine(desde, time.min))
    fin = timezone.make_aware(datetime.combine(hasta + timedelta(days=1), time.min))
    registros: dict[tuple, list[Registro]] = defaultdict(list)
    suyos = {"empleado": docente} if docente else {}
    for r in Registro.objects.filter(momento__gte=inicio, momento__lt=fin, **suyos):
        registros[r.empleado_id, timezone.localtime(r.momento).date()].append(r)
    motivos: dict[int, list[Justificacion]] = defaultdict(list)
    for j in Justificacion.objects.filter(desde__lte=hasta, hasta__gte=desde, **de):
        motivos[j.docente_id].append(j)
    ahora = timezone.localtime()
    salida = []
    for (quien, fecha), clases in grupos.items():
        del_dia = [j for j in motivos[quien] if j.desde <= fecha <= j.hasta]
        aceptada = next((j for j in del_dia if j.estado == j.Estado.ACEPTADA), None)
        pendiente = any(j.estado == j.Estado.PENDIENTE for j in del_dia)
        bloques = _bloques(clases)
        llegadas = _llegadas(bloques, registros[quien, fecha])
        for n, bloque in enumerate(bloques):
            llego = llegadas.get(n)
            for c in bloque:
                estado, minutos = _estado(c, llego, ahora)
                falta = estado in (TARDE, SIN_REGISTRO)
                justificada = aceptada if falta else None
                salida.append(
                    {
                        "docente": quien,
                        "docente_nombre": c.docente.nombre,
                        "expediente": c.docente.expediente,
                        "fecha": fecha,
                        "inicio": f"{c.inicio:%H:%M}",
                        "fin": f"{c.fin:%H:%M}",
                        "materia": c.materia,
                        "grupos": c.grupos,
                        "salon": c.salon,
                        "estado": JUSTIFICADA if justificada else estado,
                        "minutos": minutos,
                        "registro": llego
                        and {
                            "id": llego.pk,
                            "hora": f"{timezone.localtime(llego.momento):%H:%M}",
                            "origen": llego.origen,
                            "origen_texto": llego.get_origen_display(),
                        },
                        "justificacion": justificada.get_motivo_display()
                        if justificada
                        else "",
                        "por_revisar": falta and not justificada and pendiente,
                    }
                )
    return sorted(
        salida, key=lambda c: (c["fecha"], c["inicio"], c["docente_nombre"], c["fin"])
    )


def contar(clases: list[dict]) -> dict[str, int]:
    """Cuántas hay de cada una, sin contar las que faltan de dar."""
    cuenta = dict.fromkeys((A_TIEMPO, TARDE, SIN_REGISTRO, JUSTIFICADA), 0)
    for c in clases:
        if c["estado"] != POR_DAR:
            cuenta[c["estado"]] += 1
    return {"clases": sum(cuenta.values()), **cuenta}


def por_docente(desde: date, hasta: date) -> list[dict]:
    """Cuántas clases dio cada quien; primero, a quienes más les faltan."""
    suyas = defaultdict(list)
    for c in de_rango(desde, hasta):
        suyas[c["docente"], c["docente_nombre"]].append(c)
    filas = [
        {"id": pk, "nombre": nombre, **contar(clases)}
        for (pk, nombre), clases in suyas.items()
    ]
    return sorted(filas, key=lambda f: (-f[SIN_REGISTRO], -f[TARDE], f["nombre"]))


def en_excel(desde: date, hasta: date) -> bytes:
    """Un renglón por clase."""
    filas = (
        (
            c["fecha"],
            c["expediente"],
            c["docente_nombre"],
            c["inicio"],
            c["fin"],
            c["materia"],
            c["grupos"],
            c["salon"],
            EN_TEXTO[c["estado"]],
            c["minutos"] or None,
            c["registro"]["hora"] if c["registro"] else "",
            c["registro"]["origen_texto"] if c["registro"] else "",
            c["justificacion"],
        )
        for c in de_rango(desde, hasta)
    )
    return machote("Asistencia", COLUMNAS, filas)


# --- El checador y los celulares ---------------------------------------------
def _huella(clave: str) -> str:
    """Lo que se guarda: con la base de datos nadie puede checar por otro."""
    return hashlib.sha256(clave.encode()).hexdigest()


def nueva_clave() -> tuple[str, str]:
    """La que se queda en el aparato y su huella."""
    clave = secrets.token_urlsafe(32)
    return clave, _huella(clave)


def _firma() -> signing.TimestampSigner:
    return signing.TimestampSigner(salt="checador")


def codigo_para(clave: str) -> tuple[Checador, str] | None:
    """El código que muestra ese checador en este momento."""
    checador = Checador.objects.filter(clave=_huella(clave)).first()
    if not checador:
        return None
    Checador.objects.filter(pk=checador.pk).update(visto=timezone.now())
    return checador, _firma().sign(str(checador.pk))


def enlazar(empleado: Empleado) -> str:
    """Este celular es ya el suyo; el que tenía deja de servir."""
    clave, huella = nueva_clave()
    Celular.objects.update_or_create(empleado=empleado, defaults={"clave": huella})
    return clave


def de_quien(clave: str) -> Celular | None:
    """De quién es ese celular, si su cuenta sigue activa y con permiso."""
    celular = (
        Celular.objects.select_related("empleado").filter(clave=_huella(clave)).first()
    )
    if not celular:
        return None
    cuenta = (
        get_user_model()
        .objects.filter(username__iexact=celular.empleado.expediente, is_active=True)
        .first()
    )
    return celular if cuenta and permisos_de(cuenta).usa_horarios else None


@transaction.atomic
def checar(codigo: str, celular: Celular) -> Registro:
    """Anota que llegó, si el código es el que está ahora en la pantalla."""
    try:
        pk = _firma().unsign(codigo, max_age=SIRVE)
    except signing.BadSignature:
        pk = None
    checador = Checador.objects.filter(pk=pk).first() if pk else None
    if not checador:
        msg = "Ese código ya venció: escanea el que está ahora en la pantalla."
        raise _no(msg)
    Celular.objects.select_for_update().get(pk=celular.pk)
    ahora = timezone.now()
    suyos = Registro.objects.filter(empleado=celular.empleado)
    reciente = suyos.filter(momento__gte=ahora - OTRA_VEZ).last()
    return reciente or suyos.create(
        empleado=celular.empleado,
        momento=ahora,
        origen=Registro.Origen.CELULAR,
        checador=checador,
    )


# --- Lo que hace una persona -------------------------------------------------
def anotar(docente: Empleado, fecha: date, inicio: time, usuario) -> None:
    """Sí dio esa clase, aunque no se haya registrado."""
    clave = f"{inicio:%H:%M}"
    suyas = {c["inicio"]: c for c in de_rango(fecha, fecha, docente)}
    if clave not in suyas:
        msg = "Ese docente no tenía clase a esa hora."
        raise _no(msg)
    momento = timezone.make_aware(datetime.combine(fecha, inicio))
    if momento > timezone.now():
        msg = "Esa clase todavía no empieza."
        raise _no(msg)
    Registro.objects.get_or_create(
        empleado=docente,
        momento=momento,
        defaults={"origen": Registro.Origen.MANO, "anoto": usuario},
    )


@transaction.atomic
def resolver(j: Justificacion, usuario, *, acepta: bool, respuesta: str) -> None:
    """La acepta o no; si no, dice por qué."""
    j = Justificacion.objects.select_for_update().get(pk=j.pk)
    if j.estado != j.Estado.PENDIENTE:
        msg = "Ya la revisó otra persona."
        raise _no(msg)
    j.estado = j.Estado.ACEPTADA if acepta else j.Estado.RECHAZADA
    j.respuesta, j.resolvio = respuesta, usuario
    j.save(update_fields=["estado", "respuesta", "resolvio"])
