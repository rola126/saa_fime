"""Lee el XML de una factura (CFDI): de ahí salen sus datos, sin capturarlos.

Hay dos formas de pagar una factura. ``PUE``: de una vez. ``PPD``: después o en partes;
se hace al entregar y, por cada pago, el proveedor manda su **complemento de pago**, que
dice de qué factura fue y cuánto. Si siguen vigentes solo lo dice el SAT, en su página.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import urlencode
from uuid import UUID

from defusedxml.ElementTree import fromstring

CENTAVO = Decimal("0.01")
SAT = "https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx"
MONTO_MAXIMO = Decimal("99999999.99")
NO_ES = "No es el XML de {}. Pídeselo al proveedor: lo manda junto con el PDF."
# Mal escrito, con una fecha o un monto imposibles, o con trampas para el servidor.
MAL_HECHO = (SyntaxError, ValueError, LookupError, ArithmeticError)


class CfdiInvalidoError(Exception):
    """El archivo no es el XML que se esperaba."""


@dataclass(frozen=True)
class Cfdi:
    """Lo que se guarda de una factura."""

    contenido: bytes
    folio: str
    folio_fiscal: str
    fecha: date
    total: Decimal
    metodo: str
    rfc: str
    emisor: str
    enlace_sat: str


@dataclass(frozen=True)
class Pagado:
    """Cuánto se pagó de una factura, según el complemento."""

    factura: str  # su folio fiscal
    fecha: date
    monto: Decimal


@dataclass(frozen=True)
class Complemento:
    """Lo que se guarda de un complemento de pago; puede ser de varias facturas."""

    contenido: bytes
    folio_fiscal: str
    pagados: list[Pagado]


def _fiscal(texto: str | None) -> str:
    return str(UUID(texto or "")).upper()


def _dia(texto: str | None) -> date:
    return datetime.fromisoformat(texto or "").date()


def _pesos(texto: str | None) -> Decimal:
    monto = Decimal(texto or "").quantize(CENTAVO)
    if monto.is_nan():
        raise ValueError
    return monto


def _abrir(contenido: bytes) -> tuple:
    """El comprobante y su folio fiscal, que solo lo tiene si ya está timbrado."""
    raiz = fromstring(contenido, forbid_dtd=True)
    timbre = raiz.find("{*}Complemento/{*}TimbreFiscalDigital")
    if not raiz.tag.endswith("}Comprobante") or timbre is None:
        raise ValueError
    return raiz, _fiscal(timbre.get("UUID"))


def leer(contenido: bytes) -> Cfdi:
    """Los datos de una factura."""
    msg = NO_ES.format("una factura")
    try:
        raiz, fiscal = _abrir(contenido)
        emisor, receptor = raiz.find("{*}Emisor"), raiz.find("{*}Receptor")
        if emisor is None or receptor is None:
            raise CfdiInvalidoError(msg)
        rfc, total = emisor.get("Rfc", "").strip().upper(), _pesos(raiz.get("Total"))
        serie_y_folio = "-".join(filter(None, (raiz.get("Serie"), raiz.get("Folio"))))
        cfdi = Cfdi(
            contenido=contenido,
            # Hay quien no les pone folio: se conocen por el fiscal.
            folio=(serie_y_folio or fiscal[:8])[:40],
            folio_fiscal=fiscal,
            fecha=_dia(raiz.get("Fecha")),
            total=total,
            metodo=raiz.get("MetodoPago", "")[:3],
            rfc=rfc,
            emisor=emisor.get("Nombre", "")[:200],
            # El mismo que lleva el código QR de la factura.
            enlace_sat=f"{SAT}?"
            + urlencode(
                {
                    "id": fiscal,
                    "re": rfc,
                    "rr": receptor.get("Rfc", "")[:13],
                    "tt": total,
                    "fe": raiz.get("Sello", "")[-8:],
                }
            ),
        )
    except MAL_HECHO as error:
        raise CfdiInvalidoError(msg) from error
    if raiz.get("TipoDeComprobante") != "I":
        msg = "Ese XML no es de una factura: es un complemento de pago u otra cosa."
        raise CfdiInvalidoError(msg)
    if raiz.get("Moneda", "MXN") != "MXN":
        msg = "Esa factura no está en pesos."
        raise CfdiInvalidoError(msg)
    if not 0 < cfdi.total <= MONTO_MAXIMO or not 12 <= len(cfdi.rfc) <= 13:
        msg = "Ese XML no trae bien el total o el RFC de quien lo hizo."
        raise CfdiInvalidoError(msg)
    return cfdi


def leer_complemento(contenido: bytes) -> Complemento:
    """De qué facturas es y cuánto se pagó de cada una."""
    msg = NO_ES.format("un complemento de pago")
    try:
        raiz, fiscal = _abrir(contenido)
        pagados = [
            Pagado(
                factura=_fiscal(docto.get("IdDocumento")),
                fecha=_dia(pago.get("FechaPago")),
                monto=_pesos(docto.get("ImpPagado")),
            )
            for pago in raiz.iterfind("{*}Complemento/{*}Pagos/{*}Pago")
            for docto in pago.iterfind("{*}DoctoRelacionado")
        ]
    except MAL_HECHO as error:
        raise CfdiInvalidoError(msg) from error
    if not pagados:
        raise CfdiInvalidoError(msg)
    return Complemento(contenido, fiscal, pagados)
