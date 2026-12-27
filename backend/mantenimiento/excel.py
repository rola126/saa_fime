"""Machotes e importación desde Excel para equipo e insumos de mantenimiento."""

from decimal import Decimal, InvalidOperation

from django.db import transaction

from constancias.empleados import MachoteInvalidoError, machote, recortar, tabla
from constancias.padron import _sin_acentos, _texto
from pagos.models import Concepto

from .models import Equipo, Insumo, Movimiento

COLUMNAS_EQUIPOS = (
    ("Nombre", "nombre", 36, "General"),
    ("Taller o laboratorio", "lugar", 32, "General"),
    ("Número de inventario", "numero", 24, "@"),
    ("Marca, modelo y serie", "marca", 34, "General"),
    ("Materias que lo usan", "materias", 34, "General"),
)
OPCIONALES_EQUIPOS = ("numero", "marca", "materias")

COLUMNAS_INSUMOS = (
    ("Nombre", "nombre", 34, "General"),
    ("Tipo", "tipo", 18, "General"),
    ("Unidad", "unidad", 14, "General"),
    ("Almacén", "almacen", 26, "General"),
    ("Existencia inicial", "inicial", 18, "0.00"),
    ("Mínimo", "minimo", 14, "0.00"),
    ("Deseado", "deseado", 14, "0.00"),
    ("Número de parte", "numero", 22, "@"),
)
OPCIONALES_INSUMOS = ("inicial", "minimo", "deseado", "numero")


def machote_equipos() -> bytes:
    """Devuelve el Excel vacío para cargar equipo de talleres."""
    return machote("Equipos", COLUMNAS_EQUIPOS)


def machote_insumos() -> bytes:
    """Devuelve el Excel vacío para cargar insumos."""
    return machote("Insumos", COLUMNAS_INSUMOS)


def _decimal(valor, *, defecto: Decimal | None = Decimal(0)) -> Decimal:
    texto = _texto(valor).replace(",", "")
    if not texto:
        if defecto is None:
            raise ValueError
        return defecto
    try:
        numero = Decimal(texto)
    except InvalidOperation as error:
        raise ValueError from error
    if numero < 0 or numero > Decimal("999999.99"):
        raise ValueError
    return numero.quantize(Decimal("0.01"))


def _valor(fila: list, cols: dict[str, int], campo: str) -> str:
    idx = cols.get(campo)
    if idx is None or idx >= len(fila):
        return ""
    return _texto(fila[idx])


def _celda(fila: list, cols: dict[str, int], campo: str):
    idx = cols.get(campo)
    if idx is None or idx >= len(fila):
        return ""
    return fila[idx]


@transaction.atomic
def cargar_equipos(contenido: bytes) -> dict[str, int]:
    """Importa o actualiza equipos por número de inventario (si lo trae)."""
    filas, inicio, cols = tabla(contenido, COLUMNAS_EQUIPOS, OPCIONALES_EQUIPOS)
    errores: list[str] = []
    por_guardar: list[dict[str, str]] = []
    for num_fila, fila in enumerate(filas[inicio + 1 :], start=inicio + 2):
        nombre = _valor(fila, cols, "nombre")[:120]
        lugar = _valor(fila, cols, "lugar")[:120]
        numero = _valor(fila, cols, "numero")[:60]
        if not nombre and not lugar and not numero:
            continue
        if not nombre or not lugar:
            errores.append(f"Fila {num_fila}: faltan Nombre y Taller o laboratorio.")
            continue
        por_guardar.append(
            {
                "nombre": nombre,
                "lugar": lugar,
                "numero": numero,
                "marca": _valor(fila, cols, "marca")[:200],
                "materias": _valor(fila, cols, "materias")[:200],
            }
        )
    if errores:
        raise MachoteInvalidoError(recortar(errores))
    if not por_guardar:
        raise MachoteInvalidoError(["El archivo no trae renglones para cargar."])

    nuevos = actualizados = 0
    for datos in por_guardar:
        existente = (
            Equipo.objects.filter(numero__iexact=datos["numero"]).first()
            if datos["numero"]
            else None
        )
        if existente:
            existente.nombre = datos["nombre"]
            existente.lugar = datos["lugar"]
            if datos["marca"]:
                existente.marca = datos["marca"]
            if datos["materias"]:
                existente.materias = datos["materias"]
            existente.save()
            actualizados += 1
        else:
            Equipo.objects.create(**datos)
            nuevos += 1
    return {"nuevos": nuevos, "actualizados": actualizados}


def _tipo_insumo(texto: str) -> str:
    limpio = _sin_acentos(texto).lower()
    if limpio == "limpieza":
        return Insumo.Tipo.LIMPIEZA
    if limpio == "mantenimiento":
        return Insumo.Tipo.MANTENIMIENTO
    return ""


@transaction.atomic
def cargar_insumos(contenido: bytes, usuario) -> dict[str, int]:
    """Importa o actualiza insumos y anota su existencia inicial si son nuevos."""
    filas, inicio, cols = tabla(contenido, COLUMNAS_INSUMOS, OPCIONALES_INSUMOS)
    errores: list[str] = []
    por_guardar: list[dict] = []
    for num_fila, fila in enumerate(filas[inicio + 1 :], start=inicio + 2):
        nombre = _valor(fila, cols, "nombre")[:120]
        tipo_txt = _valor(fila, cols, "tipo")
        unidad = _valor(fila, cols, "unidad")[:20]
        almacen = _valor(fila, cols, "almacen")[:120]
        if not nombre and not tipo_txt and not unidad and not almacen:
            continue
        tipo = _tipo_insumo(tipo_txt)
        if not nombre or not unidad or not almacen:
            errores.append(f"Fila {num_fila}: faltan Nombre, Unidad o Almacén.")
            continue
        if not tipo:
            errores.append(
                f"Fila {num_fila}: Tipo debe ser «limpieza» o «mantenimiento»."
            )
            continue
        try:
            inicial = _decimal(_celda(fila, cols, "inicial"))
            minimo = _decimal(_celda(fila, cols, "minimo"))
            deseado = _decimal(_celda(fila, cols, "deseado"))
        except ValueError:
            errores.append(
                f"Fila {num_fila}: Existencia inicial, Mínimo y Deseado deben ser "
                "números no negativos."
            )
            continue
        if deseado < minimo:
            deseado = minimo
        por_guardar.append(
            {
                "nombre": nombre,
                "tipo": tipo,
                "unidad": unidad,
                "almacen": almacen,
                "inicial": inicial,
                "minimo": minimo,
                "deseado": deseado,
                "numero": _valor(fila, cols, "numero")[:40],
            }
        )
    if errores:
        raise MachoteInvalidoError(recortar(errores))
    if not por_guardar:
        raise MachoteInvalidoError(["El archivo no trae renglones para cargar."])

    nuevos = actualizados = 0
    for datos in por_guardar:
        producto = None
        if datos["numero"]:
            producto = Concepto.objects.filter(numero__iexact=datos["numero"]).first()
        if producto is None:
            producto = Concepto.objects.filter(nombre__iexact=datos["nombre"]).first()
        if producto is None:
            producto = Concepto.objects.create(
                nombre=datos["nombre"],
                numero=datos["numero"],
                unidad=datos["unidad"],
                activo=False,
                se_compra=True,
            )
        else:
            cambios = []
            if not producto.se_compra:
                producto.se_compra = True
                cambios.append("se_compra")
            if datos["numero"] and not producto.numero:
                producto.numero = datos["numero"]
                cambios.append("numero")
            if cambios:
                producto.save(update_fields=cambios)

        insumo, creado = Insumo.objects.update_or_create(
            producto=producto,
            defaults={
                "tipo": datos["tipo"],
                "unidad": datos["unidad"],
                "almacen": datos["almacen"],
                "minimo": datos["minimo"],
                "deseado": datos["deseado"],
                "activo": True,
            },
        )
        if creado:
            nuevos += 1
            if datos["inicial"] > 0:
                Movimiento.objects.create(
                    insumo=insumo,
                    tipo=Movimiento.Tipo.ENTRADA,
                    cantidad=datos["inicial"],
                    almacen=datos["almacen"],
                    nota="Carga inicial desde Excel",
                    usuario=usuario,
                )
        else:
            actualizados += 1
    return {"nuevos": nuevos, "actualizados": actualizados}
