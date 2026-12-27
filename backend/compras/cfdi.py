"""Lee el XML de una factura (CFDI): de ahí salen sus datos, sin capturarlos.

No pregunta al SAT si la factura sigue vigente.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from defusedxml.ElementTree import fromstring

MONTO_MAXIMO = Decimal("99999999.99")


class CfdiInvalidoError(Exception):
    """El archivo no es el XML de una factura que se pueda pagar."""


@dataclass(frozen=True)
class Cfdi:
    """Lo que se guarda de una factura."""

    contenido: bytes
    folio: str
    folio_fiscal: str
    fecha: date
    total: Decimal
    rfc: str
    emisor: str


def leer(contenido: bytes) -> Cfdi:
    """Los datos de la factura, ya timbrada."""
    msg = (
        "No es el XML de una factura. Pídeselo al proveedor: lo manda junto con el PDF."
    )
    try:
        raiz = fromstring(contenido, forbid_dtd=True)
        timbre = raiz.find("{*}Complemento/{*}TimbreFiscalDigital")
        emisor = raiz.find("{*}Emisor")
        if not raiz.tag.endswith("}Comprobante") or timbre is None or emisor is None:
            raise CfdiInvalidoError(msg)
        fiscal = str(UUID(timbre.get("UUID", ""))).upper()
        serie_y_folio = "-".join(filter(None, (raiz.get("Serie"), raiz.get("Folio"))))
        cfdi = Cfdi(
            contenido=contenido,
            # Hay quien no les pone folio: se conocen por el fiscal.
            folio=(serie_y_folio or fiscal[:8])[:40],
            folio_fiscal=fiscal,
            fecha=datetime.fromisoformat(raiz.get("Fecha", "")).date(),
            total=Decimal(raiz.get("Total", "")).quantize(Decimal("0.01")),
            rfc=emisor.get("Rfc", "").strip().upper(),
            emisor=emisor.get("Nombre", "")[:200],
        )
    # Mal escrito, con una fecha o un monto imposibles, o con trampas para el servidor.
    except (SyntaxError, ValueError, LookupError, ArithmeticError) as error:
        raise CfdiInvalidoError(msg) from error
    if raiz.get("TipoDeComprobante") != "I":
        msg = "Ese XML no es de una factura: es una nota de crédito u otro comprobante."
        raise CfdiInvalidoError(msg)
    if raiz.get("Moneda", "MXN") != "MXN":
        msg = "Esa factura no está en pesos."
        raise CfdiInvalidoError(msg)
    monto_bien = not cfdi.total.is_nan() and 0 < cfdi.total <= MONTO_MAXIMO
    if not monto_bien or not 12 <= len(cfdi.rfc) <= 13:
        msg = "Ese XML no trae bien el total o el RFC de quien lo hizo."
        raise CfdiInvalidoError(msg)
    return cfdi
