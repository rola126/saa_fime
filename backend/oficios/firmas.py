"""Validación y saneado de firmas digitales en PNG transparente."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

FIRMA_MAX_BYTES = 2 * 1024 * 1024
FIRMA_MAX_PIXELES = 10_000_000
FIRMA_MIN_ANCHO = 40
FIRMA_MIN_ALTO = 20
FIRMA_MAX_DIM = (600, 220)
MARGEN_RECORTE_PX = 6
FORMATOS_FIRMA = ("PNG", "JPEG")


class FirmaInvalidaError(ValueError):
    """La imagen de firma no es válida o no cumple los límites permitidos."""


def _quitar_fondo_blanco(imagen: Image.Image) -> Image.Image:
    """Hace transparentes los píxeles casi blancos preservando los trazos."""
    pixeles = []
    for r, g, b, a in imagen.getdata():
        if a == 0:
            pixeles.append((r, g, b, 0))
            continue
        brillo_min = min(r, g, b)
        if brillo_min > 235:
            pixeles.append((r, g, b, 0))
        elif brillo_min > 215:
            factor = (235 - brillo_min) / 20
            pixeles.append((r, g, b, int(a * factor)))
        else:
            pixeles.append((r, g, b, a))
    limpia = Image.new("RGBA", imagen.size)
    limpia.putdata(pixeles)
    return limpia


def procesar_firma(contenido: bytes, *, quitar_fondo: bool = True) -> bytes:
    """Valida, limpia fondo blanco opcional, recorta bordes y reencoda a PNG."""
    if not contenido:
        raise FirmaInvalidaError("El archivo está vacío.")
    if len(contenido) > FIRMA_MAX_BYTES:
        raise FirmaInvalidaError("La imagen de firma pesa más de 2 MB.")
    mensaje_invalida = "La firma debe ser una imagen PNG o JPG válida."
    try:
        with Image.open(io.BytesIO(contenido), formats=FORMATOS_FIRMA) as original:
            ancho, alto = original.size
            if ancho * alto > FIRMA_MAX_PIXELES:
                raise FirmaInvalidaError(
                    "La imagen de firma es demasiado grande; redúcela primero."
                )
            if ancho < FIRMA_MIN_ANCHO or alto < FIRMA_MIN_ALTO:
                raise FirmaInvalidaError(
                    f"La firma es muy pequeña (mínimo {FIRMA_MIN_ANCHO}×"
                    f"{FIRMA_MIN_ALTO} px)."
                )
            imagen = ImageOps.exif_transpose(original).convert("RGBA")
    except FirmaInvalidaError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
    ) as error:
        raise FirmaInvalidaError(mensaje_invalida) from error

    if quitar_fondo:
        imagen = _quitar_fondo_blanco(imagen)

    caja = imagen.getchannel("A").getbbox()
    if caja is None:
        raise FirmaInvalidaError(
            "La imagen quedó completamente transparente; revisa que tenga trazos "
            "visibles o desactiva la opción de quitar fondo blanco."
        )
    izq = max(0, caja[0] - MARGEN_RECORTE_PX)
    arr = max(0, caja[1] - MARGEN_RECORTE_PX)
    der = min(imagen.width, caja[2] + MARGEN_RECORTE_PX)
    aba = min(imagen.height, caja[3] + MARGEN_RECORTE_PX)
    imagen = imagen.crop((izq, arr, der, aba))
    imagen.thumbnail(FIRMA_MAX_DIM, Image.LANCZOS)

    salida = io.BytesIO()
    imagen.save(salida, "PNG", optimize=True)
    return salida.getvalue()
