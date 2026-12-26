"""Fotografía del interesado: se valida, se recorta a tamaño infantil y se recodifica.

La secretaria sube la foto al emitir (el navegador ya la reduce). Aquí se revisa
que de verdad sea una imagen JPG o PNG de tamaño razonable y se deja siempre igual:
recorte vertical 5:6 (tamaño infantil, 2.5 × 3 cm), RGB y JPEG. Al recodificarla se
pierden los metadatos (ubicación GPS, modelo de cámara…), que no deben viajar en un
documento que se entrega a terceros.
"""

import base64
import binascii
import io

from PIL import Image, ImageOps, UnidentifiedImageError

FOTO_PX = (400, 480)  # 5:6, tamaño infantil a ~400 ppp: nítida y de ~40 KB
FOTO_CENTRADO = (0.5, 0.35)  # al recortar se conserva más arriba: ahí está el rostro
FOTO_MAX_BYTES = 2 * 1024 * 1024  # tope del servidor; el navegador manda ~200 KB
FOTO_MAX_TEXTO = FOTO_MAX_BYTES * 4 // 3 + 200  # largo máximo del texto en base64
FOTO_MAX_PIXELES = 25_000_000  # evita archivos chicos que al abrirse son enormes
FOTO_MIN_LADO = 240  # px: menos se vería borrosa en la hoja
FORMATOS = ("JPEG", "PNG")
CALIDAD_JPEG = 88
TICKET_LADO = 1600  # px del lado mayor: se leen el folio y lo escrito a mano


class FotoInvalidaError(ValueError):
    """La fotografía no se puede usar; el mensaje se muestra a la secretaria."""


def decodificar(texto: str) -> bytes:
    """Bytes de una imagen enviada como ``data:image/...;base64,XXXX`` o solo base64."""
    texto = texto.strip()
    if texto.startswith("data:"):
        _, _, texto = texto.partition(",")
    try:
        contenido = base64.b64decode(texto, validate=True)
    except (binascii.Error, ValueError) as error:
        msg = "La fotografía no es una imagen válida (use JPG o PNG)."
        raise FotoInvalidaError(msg) from error
    if len(contenido) > FOTO_MAX_BYTES:
        msg = "La fotografía pesa demasiado (máximo 2 MB)."
        raise FotoInvalidaError(msg)
    return contenido


def _abrir(contenido: bytes) -> Image.Image:
    """La imagen derecha y sin transparencia, o ``FotoInvalidaError`` si no sirve."""
    no_es_imagen = "La fotografía no es una imagen válida (use JPG o PNG)."
    try:
        with Image.open(io.BytesIO(contenido), formats=FORMATOS) as original:
            ancho, alto = original.size
            if ancho * alto > FOTO_MAX_PIXELES:
                msg = "La fotografía es demasiado grande; redúcela y vuelve a intentar."
                raise FotoInvalidaError(msg)
            if min(ancho, alto) < FOTO_MIN_LADO:
                msg = f"La fotografía es muy pequeña (mínimo {FOTO_MIN_LADO} px)."
                raise FotoInvalidaError(msg)
            imagen = ImageOps.exif_transpose(original).convert("RGBA")
    except FotoInvalidaError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
    ) as error:
        raise FotoInvalidaError(no_es_imagen) from error

    fondo = Image.new("RGB", imagen.size, "white")  # lo transparente queda en blanco
    fondo.paste(imagen, mask=imagen.getchannel("A"))
    return fondo


def _jpeg(imagen: Image.Image) -> bytes:
    """La imagen en JPEG, ya sin metadatos."""
    salida = io.BytesIO()
    imagen.save(salida, "JPEG", quality=CALIDAD_JPEG, optimize=True)
    return salida.getvalue()


def procesar(contenido: bytes) -> bytes:
    """JPEG de ``FOTO_PX`` recortado a 5:6; lanza ``FotoInvalidaError`` si no sirve."""
    fondo = _abrir(contenido)
    return _jpeg(ImageOps.fit(fondo, FOTO_PX, Image.LANCZOS, centering=FOTO_CENTRADO))


def ticket(texto: str) -> bytes:
    """La foto de un ticket, completa."""
    return completa(decodificar(texto))


def completa(contenido: bytes) -> bytes:
    """La foto de un papel, sin recortar: solo se reduce si es muy grande."""
    imagen = _abrir(contenido)
    imagen.thumbnail((TICKET_LADO, TICKET_LADO), Image.LANCZOS)
    return _jpeg(imagen)


def desde_texto(texto: str) -> bytes:
    """Atajo para la API: decodifica el texto recibido y lo deja listo para guardar."""
    return procesar(decodificar(texto))
