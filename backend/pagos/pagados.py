"""Anotar de una vez a quienes ya pagaron, en el Excel de los que deben.

Mientras también se cobra por el camino de siempre, caja pone aquí quién ya pagó; si no,
saldría debiendo y no podría pedir otros servicios.
"""

from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.serializers import ValidationError

from constancias.empleados import MachoteInvalidoError, _fecha, machote, recortar, tabla
from constancias.padron import _sin_acentos, _texto
from constancias.periodos import leer_semestre

from . import conciliacion
from .adeudos import _monto, _por_matricula, hacer_ficha
from .models import Adeudo, Ficha, Pago
from .serializers import DepositadoSerializer
from .services import confirmar_pago

COLUMNAS = (
    ("Matrícula", "matricula", 14, "@"),
    ("Nombre", "nombre", 42, "General"),
    ("Concepto", "concepto", 34, "General"),
    ("Ciclo", "semestre", 12, "@"),
    ("Detalle", "detalle", 30, "General"),
    ("Monto", "monto", 12, "0.00"),
    ("Fecha del depósito", "fecha", 20, "dd/mm/yyyy"),
    ("Folio o clave de rastreo", "clave", 36, "@"),
)
OPCIONALES = ("nombre", "detalle", "monto")
DIGITOS_DE_EXCEL = 15  # de ahí en adelante, un número pierde los últimos


def los_que_deben() -> bytes:
    """El Excel con lo que falta de pagar; solo se le pone la fecha y el folio."""
    deben = (
        Adeudo.objects.por_cobrar()
        .select_related("alumno", "concepto")
        .order_by("alumno__nombre", "alumno_id", "semestre", "id")
    )
    filas = (
        (a.alumno.matricula, a.alumno.nombre, a.concepto.nombre, a.semestre, a.detalle,
         a.monto - a.cubierto)
        for a in deben
    )  # fmt: skip
    return machote("Pagos", COLUMNAS, filas)


def _deposito(crudo: dict) -> dict:
    """La fecha y el folio de ese renglón, escritos como en todo el módulo."""
    clave = _texto(crudo["clave"])
    if not isinstance(crudo["clave"], str) and len(clave) > DIGITOS_DE_EXCEL:
        msg = "Excel le cambió números al folio: escríbelo en una celda de texto."
        raise ValidationError({"clave": msg})
    try:
        fecha = _fecha(crudo["fecha"])
    except ValueError as error:
        raise ValidationError({"fecha": "Revisa la fecha del depósito."}) from error
    if not fecha or not clave:
        msg = "Falta la fecha del depósito o su folio."
        raise ValidationError({"fecha": msg})
    datos = DepositadoSerializer(data={"clave": clave, "fecha": fecha})
    datos.is_valid(raise_exception=True)
    return datos.validated_data


def _ficha_de(suyos: dict[Adeudo, Decimal | None], fecha: date, usuario) -> Ficha:
    """Una sola por depósito: la que ya tenía, si cobra justo eso, o una nueva."""
    pagar = {a: a.saldo if monto is None else monto for a, monto in suyos.items()}
    ya_tiene = {a.ficha for a in suyos if a.ficha}
    if not ya_tiene:
        montos = {str(a.pk): monto for a, monto in pagar.items()}
        alumno = next(iter(suyos)).alumno
        return hacer_ficha(alumno, [a.pk for a in suyos], usuario, montos=montos)
    ficha = ya_tiene.pop()
    cobra = {r.adeudo_id: r.precio for r in ficha.renglones.all()}
    justo = not ya_tiene and cobra == {a.pk: monto for a, monto in pagar.items()}
    if not justo or fecha > timezone.localdate(ficha.vence):
        msg = f"Ya tiene la ficha {ficha} y no cuadra con esto: valídala ahí."
        raise ValidationError({"ficha": msg})
    return ficha


def _por_deposito(contenido: bytes) -> tuple[dict, int, list[str]]:
    """Lo que pagó cada depósito, y en qué fila; cuántos ya estaban y qué está mal."""
    filas, titulos, columnas = tabla(contenido, COLUMNAS, OPCIONALES)
    renglones = []
    for numero, fila in enumerate(filas[titulos + 1 :], start=titulos + 2):
        crudo = {c: fila[i] if i < len(fila) else None for c, i in columnas.items()}
        # Quien no ha pagado se queda con las dos vacías.
        if _texto(crudo["fecha"]) or _texto(crudo["clave"]):
            renglones.append((numero, crudo))
    alumnos = _por_matricula()
    quienes = {alumnos.get(_texto(crudo["matricula"])) for _, crudo in renglones}
    deben = {
        (a.alumno_id, _sin_acentos(a.concepto.nombre), a.semestre, a.detalle.upper()): a
        for a in Adeudo.objects.filter(alumno__in=quienes - {None}, cancelado=None)
        .select_related("alumno", "concepto")
        .prefetch_related("renglones__ficha__pagos", "renglones__ficha__renglones")
    }
    depositos, ya_estaban, errores = {}, 0, []
    for numero, crudo in renglones:
        alumno = alumnos.get(_texto(crudo["matricula"]))
        adeudo = deben.get(
            (
                alumno,
                _sin_acentos(_texto(crudo["concepto"])),
                leer_semestre(crudo["semestre"]),
                _texto(crudo.get("detalle")).upper(),
            )
        )
        try:
            if alumno is None:
                msg = "No hay ningún alumno con esa matrícula."
                raise ValidationError({"matricula": msg})
            if adeudo is None:
                msg = "No tiene cargado eso: revisa el concepto, el ciclo y el detalle."
                raise ValidationError({"concepto": msg})
            pago = _deposito(crudo)
            monto = None
            if _texto(crudo.get("monto")):
                monto = _monto(crudo["monto"], adeudo.concepto)
                if monto is None:
                    raise ValidationError({"monto": "Revisa el monto."})
            hechos = [(r.ficha.pago.fecha, r.ficha.pago.clave) for r in adeudo.abonos]
            if (pago["fecha"], pago["clave"]) in hechos:
                ya_estaban += 1
                continue
            if adeudo.saldo <= 0:
                msg = f"Ya estaba pagado, con la ficha {adeudo.ficha}."
                raise ValidationError({"concepto": msg})
        except ValidationError as error:
            errores.append(_en_fila(numero, error))
            continue
        # Con un mismo depósito pudo pagar varias cosas.
        deposito = alumno, pago["fecha"], pago["clave"]
        depositos.setdefault(deposito, (numero, {}))[1][adeudo] = monto
    return depositos, ya_estaban, errores


def _en_fila(numero: int, error: ValidationError) -> str:
    """Qué está mal, y dónde."""
    motivos = " ".join(
        str(motivo)
        for suyos in error.detail.values()
        for motivo in (suyos if isinstance(suyos, list) else [suyos])
    )
    return f"Fila {numero}: {motivos}"


@transaction.atomic
def importar(usuario, contenido: bytes) -> tuple[list[Pago], int]:
    """Los valida quien sube el archivo; si alguno está mal no se guarda ninguno."""
    depositos, ya_estaban, errores = _por_deposito(contenido)
    pagos = []
    for (_, fecha, clave), (numero, suyos) in depositos.items():
        try:
            ficha = _ficha_de(suyos, fecha, usuario)
            pago = confirmar_pago(
                ficha, usuario, fecha=fecha, monto=ficha.monto, clave=clave, motivo=""
            )
        except ValidationError as error:
            errores.append(_en_fila(numero, error))
            continue
        conciliacion.ligar(pago)
        pagos.append(pago)
    if errores:
        raise MachoteInvalidoError(recortar(errores))
    if not pagos and not ya_estaban:
        msg = "Ningún renglón trae la fecha del depósito y su folio."
        raise MachoteInvalidoError([msg])
    return pagos, ya_estaban
