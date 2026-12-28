"""Imágenes PNG de insignias: validación, emblema FIME automático y PNG horneado."""

import io
import re
import textwrap
from pathlib import Path

from PIL import (
    Image,
    ImageDraw,
    ImageFont,
    ImageOps,
    PngImagePlugin,
    UnidentifiedImageError,
)

MAX_IMAGEN_BYTES = 2 * 1024 * 1024
MAX_VERIFICAR_BYTES = 4 * 1024 * 1024
MAX_LADO_ORIGINAL = 4096
LIENZO = 512

_FUENTES_BOLD = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
_FUENTES_REG = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _cargar_fuente(rutas: tuple[str, ...], tamano: int):
    for ruta in rutas:
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tamano)
    return ImageFont.load_default()


def _hex_a_rgb(valor: str, respaldo: tuple[int, int, int]) -> tuple[int, int, int]:
    if not _HEX_RE.match(valor or ""):
        return respaldo
    return (int(valor[1:3], 16), int(valor[3:5], 16), int(valor[5:7], 16))


def validar_y_normalizar_png(archivo) -> bytes:
    """Valida una imagen subida, la limpia de metadatos y la ajusta a 512×512 PNG."""
    if archivo.size > MAX_IMAGEN_BYTES:
        raise ValueError("La imagen no debe pesar más de 2 MB.")
    crudo = archivo.read()
    try:
        with Image.open(io.BytesIO(crudo)) as img:
            ancho, alto = img.size
            if ancho <= 0 or alto <= 0:
                raise ValueError("La imagen no es válida.")
            if ancho > MAX_LADO_ORIGINAL or alto > MAX_LADO_ORIGINAL:
                raise ValueError("La imagen no debe exceder 4096 × 4096 píxeles.")
            convertida = ImageOps.exif_transpose(img).convert("RGBA")
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("Sube una imagen PNG, JPG o WebP válida.") from error

    convertida.thumbnail((LIENZO - 16, LIENZO - 16), Image.Resampling.LANCZOS)
    lienzo = Image.new("RGBA", (LIENZO, LIENZO), (0, 0, 0, 0))
    px = (LIENZO - convertida.width) // 2
    py = (LIENZO - convertida.height) // 2
    lienzo.paste(convertida, (px, py), convertida)

    salida = io.BytesIO()
    lienzo.save(salida, format="PNG", optimize=True)
    return salida.getvalue()


def generar_emblema_fime(
    nombre: str,
    tipo_texto: str,
    color_acento: str = "#d9b44f",
) -> bytes:
    """Genera un emblema PNG 512×512 con estética de circuito FIME."""
    azul = (29, 58, 95, 255)
    azul_osc = (19, 39, 66, 255)
    acento = (*_hex_a_rgb(color_acento, (217, 180, 79)), 255)
    blanco = (244, 246, 248, 255)
    gris = (197, 206, 217, 255)

    img = Image.new("RGBA", (LIENZO, LIENZO), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    corte = 78
    puntos = [
        (corte, 18),
        (LIENZO - corte, 18),
        (LIENZO - 18, corte),
        (LIENZO - 18, LIENZO - corte),
        (LIENZO - corte, LIENZO - 18),
        (corte, LIENZO - 18),
        (18, LIENZO - corte),
        (18, corte),
    ]
    draw.polygon(puntos, fill=azul, outline=acento, width=10)

    corte_int = 92
    puntos_int = [
        (corte_int, 40),
        (LIENZO - corte_int, 40),
        (LIENZO - 40, corte_int),
        (LIENZO - 40, LIENZO - corte_int),
        (LIENZO - corte_int, LIENZO - 40),
        (corte_int, LIENZO - 40),
        (40, LIENZO - corte_int),
        (40, corte_int),
    ]
    draw.polygon(puntos_int, fill=azul_osc, outline=(*acento[:3], 170), width=3)

    # Trazos decorativos de circuito eléctrico en esquinas
    for sx, sy in (
        (84, 84),
        (LIENZO - 84, 84),
        (84, LIENZO - 84),
        (LIENZO - 84, LIENZO - 84),
    ):
        draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=acento)
    draw.line([(90, 84), (156, 84)], fill=acento, width=3)
    draw.line([(LIENZO - 156, 84), (LIENZO - 90, 84)], fill=acento, width=3)
    draw.line([(90, LIENZO - 84), (156, LIENZO - 84)], fill=acento, width=3)
    draw.line(
        [(LIENZO - 156, LIENZO - 84), (LIENZO - 90, LIENZO - 84)], fill=acento, width=3
    )

    f_sup = _cargar_fuente(_FUENTES_BOLD, 22)
    f_tit = _cargar_fuente(_FUENTES_BOLD, 34)
    f_inf = _cargar_fuente(_FUENTES_REG, 18)
    f_ob = _cargar_fuente(_FUENTES_BOLD, 16)

    draw.text((LIENZO // 2, 108), "FIME · UAdeC", fill=acento, font=f_sup, anchor="mm")
    draw.line([(126, 134), (LIENZO - 126, 134)], fill=acento, width=2)

    lineas = textwrap.wrap(nombre.strip() or "Insignia FIME", width=18)[:3]
    if len(lineas) == 3 and len(nombre.strip()) > sum(len(x) for x in lineas) + 4:
        lineas[2] = lineas[2][:15].rstrip() + "…"
    alto_total = len(lineas) * 44
    y = (LIENZO // 2) - (alto_total // 2) + 8
    for linea in lineas:
        draw.text((LIENZO // 2, y), linea, fill=blanco, font=f_tit, anchor="mm")
        y += 44

    draw.line([(126, 364), (LIENZO - 126, 364)], fill=acento, width=2)
    draw.text(
        (LIENZO // 2, 392),
        (tipo_texto or "Insignia").upper(),
        fill=gris,
        font=f_inf,
        anchor="mm",
    )
    draw.rounded_rectangle(
        (146, 418, LIENZO - 146, 452),
        radius=6,
        fill=acento,
    )
    draw.text(
        (LIENZO // 2, 435),
        "OPEN BADGES 3.0",
        fill=azul_osc,
        font=f_ob,
        anchor="mm",
    )

    salida = io.BytesIO()
    img.save(salida, format="PNG", optimize=True)
    return salida.getvalue()


def imagen_base_insignia(insignia) -> bytes:
    """Devuelve el PNG personalizado de la insignia o genera uno FIME."""
    if insignia.imagen_png:
        return bytes(insignia.imagen_png)
    return generar_emblema_fime(
        insignia.nombre,
        insignia.get_tipo_display(),
        insignia.color_acento,
    )


def hornear_png(png_bytes: bytes, credencial_json_str: str) -> bytes:
    """Incrusta ``openbadgecredential`` en un chunk PNG ``iTXt`` (OB 3.0 Baked)."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        rgba = img.convert("RGBA")
        info = PngImagePlugin.PngInfo()
        info.add_itxt("openbadgecredential", credencial_json_str)
        salida = io.BytesIO()
        rgba.save(salida, format="PNG", pnginfo=info)
        return salida.getvalue()


def extraer_de_png(png_bytes: bytes) -> str | None:
    """Extrae el texto ``openbadgecredential`` de un PNG horneado."""
    try:
        with Image.open(io.BytesIO(png_bytes)) as img:
            valor = img.info.get("openbadgecredential")
    except (UnidentifiedImageError, OSError):
        return None
    return valor if isinstance(valor, str) and valor.strip() else None
