"""Padrón de estudiantes: lee el archivo, lo compara con la base y lo carga.

El archivo es el «Padrón de Estudiantes» que exporta el sistema de la Universidad
(``.xls``; también se acepta ``.xlsx``): trae matrícula, nombre, correo, estatus y
grado. No trae carrera ni plan: esos los elige quien emite el documento.

Nada se borra: quien ya no aparece en el archivo queda como inactivo, porque sus
documentos ya emitidos dependen de él.
"""

import io
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field

import openpyxl
import xlrd
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from .models import Alumno, CargaPadron, Documento
from .pdf import caracteres_no_imprimibles

TAMANO_MAXIMO = 5 * 1024 * 1024
# Un Excel va comprimido: uno de pocos KB puede ser una trampa que se acabe la memoria.
DESCOMPRIMIDO_MAXIMO = 20 * 1024 * 1024
ETIQUETAS_MAXIMO = 500_000  # lo que tarda en leerse; uno de 1,200 alumnos trae 41 mil
CELDAS_MAXIMO = 2_000_000
ETIQUETA_ESTATUS = {"AR": "Regular", "AI": "Irregular", "NI": "Nuevo ingreso"}
LARGO_NOMBRE_SOSPECHOSO = 40  # la exportación parece cortar los nombres en 40
EJEMPLOS = 15  # cuántos alumnos se muestran de cada grupo en la vista previa
# Si se desactivan más de esto (y más de la cuarta parte de los activos) se pide
# confirmación: casi siempre es un archivo incompleto (p. ej. de una sola carrera).
BAJAS_SIN_CONFIRMAR = 20
BAJAS_FRACCION = 0.25
# Qué hacer con quien dejó de aparecer en el padrón (egresado o baja; el archivo no lo
# dice). «semestre»: de 9.º en adelante se supone egresado y el resto baja.
ESTRATEGIAS = ("despues", "egresados", "bajas", "semestre")
SEMESTRE_DE_EGRESO = 9
_MATRICULA = re.compile(r"\d{6,12}")
_CICLO = re.compile(r"ciclo\s*:\s*(\S+)", re.IGNORECASE)
_FECHA = re.compile(r"fecha\s*:\s*(.+)", re.IGNORECASE)
_FILAS_DE_ENCABEZADO = 60
_GRADO_MAXIMO = 20
_FIRMA_XLS = b"\xd0\xcf\x11\xe0"
_FIRMA_XLSX = b"PK"


class PadronInvalidoError(Exception):
    """El archivo no se pudo leer como padrón de estudiantes."""


class BajasMasivasError(Exception):
    """Se desactivarían muchos alumnos y falta que alguien lo confirme."""

    def __init__(self, bajas: int, activos: int):
        super().__init__(bajas, activos)
        self.bajas = bajas
        self.activos = activos


@dataclass
class FilaPadron:
    """Un alumno tal como viene en el archivo."""

    matricula: str
    nombre: str
    correo: str
    estatus: str
    semestre: int | None


@dataclass
class Padron:
    """Contenido ya leído del archivo."""

    filas: list[FilaPadron]
    ciclo: str = ""
    fecha: str = ""
    advertencias: list[str] = field(default_factory=list)


@dataclass
class Comparacion:
    """Qué cambiaría en la base al cargar el padrón."""

    nuevos: list[FilaPadron] = field(default_factory=list)
    cambios: list[tuple[Alumno, list[str]]] = field(default_factory=list)
    silenciosos: list[Alumno] = field(
        default_factory=list
    )  # solo guardan datos internos
    # Inactivos (egresado, baja, por clasificar) que vuelven a aparecer en el archivo,
    # con el estado en que estaban. NO se reactivan solos: quien carga decide a quién.
    reaparecen: list[tuple[Alumno, str]] = field(default_factory=list)
    reactivados: list[Alumno] = field(default_factory=list)  # los que sí se eligieron
    bajas: list[Alumno] = field(default_factory=list)
    sin_cambios: int = 0
    activos_actuales: int = 0

    @property
    def requiere_confirmar_bajas(self) -> bool:
        """Se desactivaría una parte grande de los activos."""
        return len(self.bajas) > max(
            BAJAS_SIN_CONFIRMAR, BAJAS_FRACCION * self.activos_actuales
        )


def _sin_acentos(texto: str) -> str:
    """Texto en mayúsculas, sin acentos (la Ñ se conserva) y con espacios simples."""
    base = unicodedata.normalize("NFD", texto.replace("Ñ", "\0").replace("ñ", "\0"))
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    return " ".join(base.replace("\0", "Ñ").upper().split())


def _texto(celda) -> str:
    """Valor de una celda como texto limpio (los enteros no llevan «.0»)."""
    if celda is None:
        return ""
    if isinstance(celda, float) and celda.is_integer():
        return str(int(celda))
    return " ".join(str(celda).split())


def _juntar(filas) -> list[list]:
    juntas, celdas = [], 0
    for fila in filas:
        celdas += len(fila) + 1
        if celdas > CELDAS_MAXIMO:
            raise ValueError
        juntas.append(list(fila))
    return juntas


def _filas_crudas(contenido: bytes) -> list[list]:
    """Filas de la primera hoja, de un ``.xls`` o un ``.xlsx`` (se ve por su firma)."""
    try:
        if contenido.startswith(_FIRMA_XLS):
            libro = xlrd.open_workbook(file_contents=contenido, ragged_rows=True)
            hoja = libro.sheet_by_index(0)
            return _juntar(hoja.row_values(i) for i in range(hoja.nrows))
        if contenido.startswith(_FIRMA_XLSX):
            with zipfile.ZipFile(io.BytesIO(contenido)) as partes:
                if sum(p.file_size for p in partes.infolist()) > DESCOMPRIMIDO_MAXIMO:
                    raise ValueError
                etiquetas = sum(partes.read(p).count(b"<") for p in partes.namelist())
            if etiquetas > ETIQUETAS_MAXIMO:
                raise ValueError
            libro = openpyxl.load_workbook(
                io.BytesIO(contenido), read_only=True, data_only=True
            )
            try:
                return _juntar(libro.worksheets[0].iter_rows(values_only=True))
            finally:
                libro.close()
    except Exception as error:  # noqa: BLE001 - los lectores lanzan de todo
        raise PadronInvalidoError(
            "No se pudo leer el archivo. Sube el padrón tal como lo exporta el "
            "sistema (.xls o .xlsx)."
        ) from error
    raise PadronInvalidoError(
        "El archivo no es un Excel. Sube el padrón tal como lo exporta el sistema "
        "(.xls o .xlsx)."
    )


def _columnas(encabezado: list[str]) -> dict[str, int]:
    """Posición de cada columna que nos interesa, según el título de la columna."""
    titulos = [_sin_acentos(t).lower() for t in encabezado]

    def buscar(*claves: str) -> int | None:
        for i, titulo in enumerate(titulos):
            if any(titulo.startswith(clave) for clave in claves):
                return i
        return None

    posiciones = {
        "matricula": buscar("matricula"),
        "nombre": buscar("nombre"),
        "correo": buscar("cuenta de correo", "correo"),
        "estatus": buscar("estatus"),
        "semestre": buscar("grado", "semestre"),
    }
    return {k: v for k, v in posiciones.items() if v is not None}


def _correo_valido(texto: str) -> str:
    """El correo en minúsculas, o vacío si falta (el padrón pone «-») o no es válido."""
    correo = texto.strip().lower()
    try:
        validate_email(correo)
    except ValidationError:
        return ""
    return correo


def leer(contenido: bytes) -> Padron:
    """Lee el archivo y devuelve sus alumnos; si no sirve, ``PadronInvalidoError``."""
    if len(contenido) > TAMANO_MAXIMO:
        raise PadronInvalidoError("El archivo es demasiado grande (máximo 5 MB).")
    crudas = _filas_crudas(contenido)
    padron = Padron(filas=[])
    inicio, columnas = None, {}
    for numero, fila in enumerate(crudas[:_FILAS_DE_ENCABEZADO]):
        celdas = [_texto(c) for c in fila]
        for celda in celdas:
            if ciclo := _CICLO.fullmatch(celda):
                padron.ciclo = ciclo.group(1)
            elif fecha := _FECHA.fullmatch(celda):
                padron.fecha = fecha.group(1).strip()
        encontradas = _columnas(celdas)
        if {"matricula", "nombre"} <= encontradas.keys():
            inicio, columnas = numero + 1, encontradas
            break
    if inicio is None:
        raise PadronInvalidoError(
            "No se encontraron las columnas «Matrícula» y «Nombre». ¿Es el padrón de "
            "estudiantes tal como lo exporta el sistema?"
        )
    for faltante, titulo in (("estatus", "Estatus"), ("semestre", "Grado")):
        if faltante not in columnas:
            padron.advertencias.append(f"El archivo no trae la columna «{titulo}».")

    def dato(fila: list, clave: str) -> str:
        posicion = columnas.get(clave)
        if posicion is None or posicion >= len(fila):
            return ""
        return _texto(fila[posicion])

    vistas: set[str] = set()
    invalidas, repetidas, no_imprimibles, cortos = [], [], 0, 0
    for fila in crudas[inicio:]:
        matricula = dato(fila, "matricula")
        if not matricula:
            continue
        nombre = dato(fila, "nombre").upper()
        if not _MATRICULA.fullmatch(matricula) or not nombre or len(nombre) > 200:  # noqa: PLR2004
            invalidas.append(matricula)
            continue
        if matricula in vistas:
            repetidas.append(matricula)
            continue
        vistas.add(matricula)
        if caracteres_no_imprimibles(nombre):
            no_imprimibles += 1
        if len(nombre) >= LARGO_NOMBRE_SOSPECHOSO:
            cortos += 1
        try:
            grado = int(float(dato(fila, "semestre")))
        except (ValueError, OverflowError):
            grado = None
        padron.filas.append(
            FilaPadron(
                matricula=matricula,
                nombre=nombre,
                correo=_correo_valido(dato(fila, "correo")),
                estatus=dato(fila, "estatus").upper(),
                semestre=grado if grado and 1 <= grado <= _GRADO_MAXIMO else None,
            )
        )
    if not padron.filas:
        raise PadronInvalidoError("El archivo no trae ningún alumno.")
    if invalidas:
        padron.advertencias.append(
            f"{len(invalidas)} fila(s) no se leyeron por tener una matrícula o un "
            f"nombre inválidos (p. ej. {', '.join(invalidas[:3])})."
        )
    if repetidas:
        padron.advertencias.append(
            f"{len(repetidas)} matrícula(s) venían repetidas; se usó la primera "
            f"(p. ej. {', '.join(repetidas[:3])})."
        )
    if no_imprimibles:
        padron.advertencias.append(
            f"{no_imprimibles} nombre(s) tienen caracteres que el PDF no puede "
            "imprimir; habrá que corregirlos al emitir."
        )
    if cortos:
        padron.advertencias.append(
            f"{cortos} nombre(s) miden {LARGO_NOMBRE_SOSPECHOSO} caracteres o más: "
            "la exportación puede haberlos cortado; corrígelos en el panel avanzado."
        )
    desconocidos = Counter(
        f.estatus for f in padron.filas if f.estatus not in ETIQUETA_ESTATUS
    )
    if desconocidos:
        lista = ", ".join(f"«{c or 'vacío'}» ({n})" for c, n in desconocidos.items())
        padron.advertencias.append(
            f"Estatus que no conozco: {lista}. Se guardan tal cual y no llenan la "
            "situación académica."
        )
    return padron


def comparar(padron: Padron, reactivar: Collection[str] = ()) -> Comparacion:
    """Qué se crearía, cambiaría o desactivaría en la base con este padrón.

    Los alumnos que ya existen quedan modificados **en memoria** (no se guardan hasta
    ``cargar``), de modo que la vista previa y la carga usan la misma cuenta.

    Quien estaba inactivo y vuelve a aparecer **sigue inactivo** (sus datos sí se
    actualizan) a menos que su matrícula esté en ``reactivar``.
    """
    reactivar = set(reactivar)
    ultima = CargaPadron.objects.first()
    if ultima and padron.ciclo and ultima.ciclo and padron.ciclo < ultima.ciclo:
        aviso = (
            f"Este padrón es del ciclo {padron.ciclo}, anterior al último que se "
            f"cargó ({ultima.ciclo}). ¿Es el archivo correcto?"
        )
        if aviso not in padron.advertencias:
            padron.advertencias.append(aviso)
    existentes = {a.matricula: a for a in Alumno.objects.all()}
    comparacion = Comparacion(
        activos_actuales=sum(1 for a in existentes.values() if a.activo)
    )
    vistas = set()
    for fila in padron.filas:
        vistas.add(fila.matricula)
        alumno = existentes.get(fila.matricula)
        if alumno is None:
            comparacion.nuevos.append(fila)
            continue
        antes = {c: getattr(alumno, c) for c in _VISIBLES}
        nombre_anotado = alumno.nombre_padron
        visibles = _aplicar(alumno, fila)
        reactivado = False
        if not alumno.activo:
            comparacion.reaparecen.append((alumno, alumno.estado))
            if fila.matricula in reactivar:
                alumno.estado = Alumno.Estado.ACTIVO
                alumno.cambio = timezone.localdate()
                comparacion.reactivados.append(alumno)
                reactivado = True
        if visibles or reactivado:
            detalle = [_describir(c, antes[c], getattr(alumno, c)) for c in visibles]
            if reactivado:
                detalle.append("vuelve a estar activo")
            comparacion.cambios.append((alumno, detalle))
        elif alumno.nombre_padron != nombre_anotado:
            comparacion.silenciosos.append(alumno)
        else:
            comparacion.sin_cambios += 1
    comparacion.bajas = [
        a for m, a in existentes.items() if a.activo and m not in vistas
    ]
    return comparacion


_VISIBLES = ("nombre", "correo", "semestre", "estatus")


def _aplicar(alumno: Alumno, fila: FilaPadron) -> list[str]:
    """Pone en ``alumno`` los datos del padrón y dice qué campos cambiaron a la vista.

    El nombre solo se pisa si el padrón lo cambió desde la última carga y no es el
    mismo con otros acentos: así no se pierde una corrección del administrador.
    El correo
    no se borra si el padrón no lo trae (viene «-»).
    """
    cambios = []
    if alumno.nombre_padron != fila.nombre:
        if _sin_acentos(alumno.nombre) != _sin_acentos(fila.nombre):
            cambios.append("nombre")
            alumno.nombre = fila.nombre
        alumno.nombre_padron = fila.nombre
    if fila.correo and fila.correo != alumno.correo:
        cambios.append("correo")
        alumno.correo = fila.correo
    if fila.semestre != alumno.semestre:
        cambios.append("semestre")
        alumno.semestre = fila.semestre
    if fila.estatus != alumno.estatus:
        cambios.append("estatus")
        alumno.estatus = fila.estatus
    return cambios


def _describir(campo: str, antes, despues) -> str:
    """«semestre: 3 → 4», sin mostrar correos."""
    if campo == "correo":
        return "correo"
    if campo == "estatus":
        antes, despues = (ETIQUETA_ESTATUS.get(v, v or "") for v in (antes, despues))
    return f"{campo}: {antes or '—'} → {despues or '—'}"


def _con_terminacion() -> set[int]:
    """Alumnos con un documento de egresados emitido y no cancelado."""
    return set(
        Documento.objects.filter(tipo__acepta_planes_inactivos=True, cancelado=False)
        .values_list("alumno_id", flat=True)
        .distinct()
    )


def destino_de(alumno: Alumno, estrategia: str, con_terminacion: set[int]) -> str:
    """Estado en que queda un alumno que dejó de aparecer en el padrón."""
    estado = Alumno.Estado
    if estrategia == "egresados":
        return estado.EGRESADO
    if estrategia == "bajas":
        return estado.BAJA
    if alumno.pk in con_terminacion:
        return estado.EGRESADO  # ya recibió su constancia de terminación
    if estrategia == "semestre":
        egreso = (alumno.semestre or 0) >= SEMESTRE_DE_EGRESO
        return estado.EGRESADO if egreso else estado.BAJA
    return estado.POR_CLASIFICAR


def _al_irse(bajas: list[Alumno]) -> dict[str, dict[str, int]]:
    """Cuántos quedarían como egresados, bajas o por clasificar con cada estrategia."""
    con_terminacion = _con_terminacion()
    salida = {}
    for estrategia in ESTRATEGIAS:
        cuenta = Counter(destino_de(a, estrategia, con_terminacion) for a in bajas)
        salida[estrategia] = {
            "egresados": cuenta[Alumno.Estado.EGRESADO],
            "bajas": cuenta[Alumno.Estado.BAJA],
            "por_clasificar": cuenta[Alumno.Estado.POR_CLASIFICAR],
        }
    return salida


def resumen(padron: Padron, comparacion: Comparacion) -> dict:
    """Lo que se muestra antes de confirmar la carga."""

    def persona(a: Alumno | FilaPadron) -> dict:
        return {"matricula": a.matricula, "nombre": a.nombre}

    estatus = Counter(f.estatus for f in padron.filas)
    return {
        "ciclo": padron.ciclo,
        "fecha": padron.fecha,
        "total": len(padron.filas),
        "nuevos": len(comparacion.nuevos),
        "cambian": len(comparacion.cambios),
        "sin_cambios": comparacion.sin_cambios + len(comparacion.silenciosos),
        "reaparecen": len(comparacion.reaparecen),
        "bajas": len(comparacion.bajas),
        "al_irse": _al_irse(comparacion.bajas),
        "sin_correo": sum(1 for f in padron.filas if not f.correo),
        "por_estatus": [
            {
                "codigo": c,
                "etiqueta": ETIQUETA_ESTATUS.get(c, c or "Sin estatus"),
                "total": n,
            }
            for c, n in sorted(estatus.items(), key=lambda par: -par[1])
        ],
        # Todos, no solo ejemplos: de esta lista se elige a quién reactivar.
        "reaparecidos": [
            {
                **persona(a),
                "estado": estado,
                "estado_etiqueta": Alumno.Estado(estado).label,
            }
            for a, estado in sorted(comparacion.reaparecen, key=lambda r: r[0].nombre)
        ],
        "ejemplos": {
            "nuevos": [persona(f) for f in comparacion.nuevos[:EJEMPLOS]],
            "cambian": [
                {**persona(a), "cambios": c} for a, c in comparacion.cambios[:EJEMPLOS]
            ],
            "bajas": [persona(a) for a in comparacion.bajas[:EJEMPLOS]],
        },
        "advertencias": padron.advertencias,
        "requiere_confirmar_bajas": comparacion.requiere_confirmar_bajas,
        "activos_actuales": comparacion.activos_actuales,
    }


@transaction.atomic
def cargar(
    padron: Padron,
    *,
    usuario,
    archivo: str,
    confirmar_bajas: bool = False,
    al_irse: str = "despues",
    reactivar: Collection[str] = (),
) -> CargaPadron:
    """Crea y actualiza a los alumnos del padrón y desactiva a quien ya no aparece.

    ``al_irse`` dice en qué queda quien dejó de aparecer (ver ``ESTRATEGIAS``).
    ``reactivar`` son las matrículas de inactivos que vuelven a aparecer y que sí deben
    volver a ser activos; los demás reaparecidos siguen como estaban.

    Lanza ``BajasMasivasError`` (sin tocar nada) si se desactivarían muchos y no se
    confirmó.
    """
    comparacion = comparar(padron, reactivar)
    if comparacion.requiere_confirmar_bajas and not confirmar_bajas:
        raise BajasMasivasError(len(comparacion.bajas), comparacion.activos_actuales)
    Alumno.objects.bulk_create(
        [
            Alumno(
                matricula=f.matricula,
                nombre=f.nombre,
                nombre_padron=f.nombre,
                carrera="",
                plan="",
                correo=f.correo,
                semestre=f.semestre,
                estatus=f.estatus,
            )
            for f in comparacion.nuevos
        ],
        batch_size=500,
    )
    cambiados = [a for a, _ in comparacion.cambios] + comparacion.silenciosos
    Alumno.objects.bulk_update(
        cambiados,
        [
            "nombre",
            "nombre_padron",
            "correo",
            "semestre",
            "estatus",
            "estado",
            "cambio",
        ],
        batch_size=500,
    )
    con_terminacion = _con_terminacion()
    destinos: dict[str, list[int]] = {}
    for alumno in comparacion.bajas:
        destino = destino_de(alumno, al_irse, con_terminacion)
        destinos.setdefault(destino, []).append(alumno.pk)
    for destino, ids in destinos.items():
        for i in range(0, len(ids), 500):
            Alumno.objects.filter(pk__in=ids[i : i + 500]).update(
                estado=destino, cambio=timezone.localdate()
            )
    return CargaPadron.objects.create(
        usuario=usuario,
        archivo=archivo[:200],
        ciclo=padron.ciclo[:30],
        fecha_del_padron=padron.fecha[:40],
        nuevos=len(comparacion.nuevos),
        actualizados=len(comparacion.cambios),
        sin_cambios=comparacion.sin_cambios + len(comparacion.silenciosos),
        reactivados=len(comparacion.reactivados),
        desactivados=len(comparacion.bajas),
    )
