import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from reportlab.lib.units import cm
from reportlab.platypus import Table

from constancias import integridad
from constancias.models import Alumno, Documento, TipoDocumento
from constancias.pdf import (
    ANCHO,
    FRANJA_MEMBRETE_CM,
    LOGO_FACULTAD_ALTO_CM,
    LOGO_FACULTAD_ANCHO_CM,
    LOGO_FACULTAD_ARRIBA_CM,
    LOGO_UNIVERSIDAD_ALTO_CM,
    LOGO_UNIVERSIDAD_ANCHO_CM,
    LOGO_UNIVERSIDAD_ARRIBA_CM,
    _contenido,
    _destacados,
    _dibujar,
    _estilos,
    _imagen,
    _sin_huerfana,
    _y,
    caracteres_no_imprimibles,
    fecha_larga,
    generar_pdf,
    rango_de_fechas,
    render_cuerpo,
)


def _extremos_visibles_cm(ruta, arriba_cm, ancho_caja_cm, alto_caja_cm):
    """Dónde empieza y termina lo visible de un logo (cm desde el borde superior)."""
    with Image.open(ruta) as original:
        logo = original.convert("RGBA")
    visible = logo.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox()
    escala = min(ancho_caja_cm / logo.width, alto_caja_cm / logo.height)
    return arriba_cm + visible[1] * escala, arriba_cm + visible[3] * escala


class _Lienzo:
    """Lienzo de mentiras: solo anota dónde y de qué tamaño se dibuja cada imagen."""

    def __init__(self):
        self.imagenes = []

    def drawImage(self, imagen, x, y, w, h, mask=None):  # noqa: N802
        self.imagenes.append((x, y, w, h))


class PdfTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD",
            nombre="Constancia",
            cuerpo="Se hace constar que <b>{nombre}</b> ({folio}).",
        )
        usuario = User.objects.create_user("u", password="x")
        alumno = Alumno.objects.create(matricula="1", nombre="X", carrera="C")
        cls.doc = Documento(
            folio="FIME-2026-000001",
            codigo="ABCDEFGHJKMN",
            tipo=tipo,
            alumno=alumno,
            emitido_por=usuario,
            fecha=timezone.now(),
            datos={"nombre": "<i>PEREZ</i> & HIJOS", "matricula": "1"},
        )
        integridad.sellar_datos(cls.doc)

    def test_escapa_datos_del_alumno(self):
        texto = render_cuerpo(self.doc)
        self.assertIn("&lt;i&gt;PEREZ&lt;/i&gt; &amp; HIJOS", texto)
        self.assertIn("<b>", texto)  # el marcado de la plantilla se conserva

    def test_fecha_larga_usa_la_hora_local(self):
        # 00:52 UTC del día 12 = 18:52 del día 11 en Monterrey (UTC-6).
        fecha = datetime(2026, 12, 12, 0, 52, tzinfo=UTC)
        self.assertEqual(fecha_larga(fecha), "11 de diciembre de 2026")

    def test_genera_pdf_sin_logo(self):
        with override_settings(LOGO_PATH="", LOGO_FACULTAD_PATH=""):
            self.assertTrue(generar_pdf(self.doc).startswith(b"%PDF"))

    def test_genera_pdf_con_logos(self):
        ruta = Path(tempfile.mkdtemp()) / "logo.png"
        Image.new("RGBA", (300, 200), (11, 61, 107, 255)).save(ruta)
        with override_settings(LOGO_PATH=str(ruta), LOGO_FACULTAD_PATH=str(ruta)):
            self.assertGreater(len(generar_pdf(self.doc)), 1000)

    def test_el_logo_horizontal_de_la_facultad_ocupa_el_alto_del_membrete(self):
        ruta = Path(tempfile.mkdtemp()) / "logo.png"
        Image.new("RGBA", (1921, 1184)).save(ruta)  # mismas medidas que el logo real
        with override_settings(LOGO_FACULTAD_PATH=str(ruta)):
            imagen = _imagen("LOGO_FACULTAD_PATH", LOGO_FACULTAD_ANCHO_CM)
        lienzo = _Lienzo()
        _dibujar(
            lienzo,
            imagen,
            ANCHO - 1.2 * cm,
            _y(0.4),
            LOGO_FACULTAD_ANCHO_CM * cm,
            LOGO_FACULTAD_ALTO_CM * cm,
            True,
        )
        x, y, w, h = lienzo.imagenes[0]
        self.assertAlmostEqual(h, LOGO_FACULTAD_ALTO_CM * cm, places=3)  # no se achica
        self.assertAlmostEqual(w / h, 1921 / 1184, places=2)  # sin deformarse
        self.assertLessEqual(w, LOGO_FACULTAD_ANCHO_CM * cm)
        self.assertGreater(y, _y(2.81))  # termina antes de la franja azul
        self.assertAlmostEqual(x + w, ANCHO - 1.2 * cm, places=3)  # pegado al margen

    def test_los_logos_reales_no_tocan_la_franja_azul_del_membrete(self):
        logos = (
            (
                settings.LOGO_PATH,
                LOGO_UNIVERSIDAD_ARRIBA_CM,
                LOGO_UNIVERSIDAD_ANCHO_CM,
                LOGO_UNIVERSIDAD_ALTO_CM,
            ),
            (
                settings.LOGO_FACULTAD_PATH,
                LOGO_FACULTAD_ARRIBA_CM,
                LOGO_FACULTAD_ANCHO_CM,
                LOGO_FACULTAD_ALTO_CM,
            ),
        )
        for ruta, arriba, ancho, alto in logos:
            inicio, fin = _extremos_visibles_cm(ruta, arriba, ancho, alto)
            self.assertLessEqual(
                fin, FRANJA_MEMBRETE_CM - 0.2, ruta
            )  # aire sobre la franja
            self.assertGreaterEqual(
                inicio, 0.3, ruta
            )  # y no pegado al borde de la hoja

    def test_logo_inexistente_se_ignora(self):
        with override_settings(LOGO_PATH="C:/no/existe.png"):
            self.assertTrue(generar_pdf(self.doc).startswith(b"%PDF"))

    def test_caracteres_no_imprimibles(self):
        self.assertEqual(caracteres_no_imprimibles("Muñoz Güemes Ç Ø Ž €"), "")
        self.assertEqual(caracteres_no_imprimibles("Łukasz Žolik Ł Ő"), "ŁŐ")

    def test_la_ultima_palabra_no_queda_sola(self):
        self.assertEqual(
            _sin_huerfana("para los fines a que haya lugar."),
            "para los fines a que haya\u00a0lugar.",
        )
        self.assertEqual(_sin_huerfana("<b>uno dos</b>"), "<b>uno\u00a0dos</b>")
        self.assertEqual(_sin_huerfana("sola"), "sola")

    def _textos(self):
        return [
            getattr(p, "text", getattr(p, "texto", "")) for p in _contenido(self.doc)
        ]

    def test_el_folio_va_con_su_etiqueta_junto_al_titulo(self):
        titulo = next(p for p in _contenido(self.doc) if isinstance(p, Table))
        nombre, folio = titulo._cellvalues[0]  # noqa: SLF001
        self.assertEqual(nombre.text, "Constancia")
        self.assertEqual([p.text for p in folio], ["FOLIO", "FIME-2026-000001"])

    def test_el_cierre_es_solo_nombre_y_cargo_como_en_el_word(self):
        textos = self._textos()
        cierre = [t for t in textos[textos.index("ATENTAMENTE") :] if t]
        self.assertEqual(
            cierre,
            [
                "ATENTAMENTE",
                "\u00abEn el bien fincamos el saber\u00bb",
                settings.FIRMANTE_NOMBRE,
                settings.FIRMANTE_CARGO,
            ],
        )
        # La universidad ya está en el logo y en la primera frase del texto.
        self.assertNotIn(settings.INSTITUCION, cierre)

    def test_el_lema_va_justo_despues_de_atentamente(self):
        textos = self._textos()
        i = textos.index("ATENTAMENTE")
        self.assertEqual(textos[i + 1], "\u00abEn el bien fincamos el saber\u00bb")

    @override_settings(LEMA="")
    def test_sin_lema_no_se_imprime(self):
        textos = self._textos()
        self.assertNotIn("\u00abEn el bien fincamos el saber\u00bb", textos)
        self.assertEqual(textos[textos.index("ATENTAMENTE") + 1], "")


class RangoDeFechasTest(TestCase):
    def test_un_solo_dia(self):
        dia = date(2026, 12, 10)
        self.assertEqual(rango_de_fechas(dia), "10 de diciembre de 2026")
        self.assertEqual(rango_de_fechas(dia, None), "10 de diciembre de 2026")
        self.assertEqual(rango_de_fechas(dia, dia), "10 de diciembre de 2026")

    def test_no_repite_el_mes_ni_el_anio_si_son_los_mismos(self):
        self.assertEqual(
            rango_de_fechas(date(2026, 12, 7), date(2026, 12, 11)),
            "del 7 al 11 de diciembre de 2026",
        )
        self.assertEqual(
            rango_de_fechas(date(2026, 11, 28), date(2026, 12, 2)),
            "del 28 de noviembre al 2 de diciembre de 2026",
        )

    def test_si_cambia_el_anio_los_escribe_completos(self):
        self.assertEqual(
            rango_de_fechas(date(2026, 12, 30), date(2027, 1, 2)),
            "del 30 de diciembre de 2026 al 2 de enero de 2027",
        )

    def test_el_mismo_mes_de_otro_anio_no_se_confunde(self):
        self.assertEqual(
            rango_de_fechas(date(2026, 12, 30), date(2027, 12, 2)),
            "del 30 de diciembre de 2026 al 2 de diciembre de 2027",
        )


class DestacadosTest(TestCase):
    def test_cada_linea_es_un_dato_con_su_etiqueta(self):
        tabla = _destacados(
            "! Faltas justificadas | del 7 al 11 de diciembre de 2026\n"
            "! Motivo | salud",
            _estilos(),
        )
        filas = tabla._cellvalues  # noqa: SLF001
        self.assertEqual(len(filas), 2)
        etiqueta, valor = filas[0][0]
        self.assertEqual(etiqueta.text, "FALTAS JUSTIFICADAS")
        self.assertEqual(valor.text, "Del 7 al 11 de diciembre de 2026")
        self.assertEqual(filas[1][0][1].text, "Salud")  # primera letra en mayúscula

    def test_el_primer_dato_es_el_principal_y_mas_grande(self):
        estilos = _estilos()
        tabla = _destacados("! A | uno\n! B | dos", estilos)
        principal = tabla._cellvalues[0][0][1]  # noqa: SLF001
        otro = tabla._cellvalues[1][0][1]  # noqa: SLF001
        self.assertGreater(principal.style.fontSize, otro.style.fontSize)

    def test_el_formato_sencillo_usa_letra_mas_grande_y_sin_justificar(self):
        oficial, sencillo = _estilos(), _estilos(sencillo=True)
        self.assertGreater(sencillo["cuerpo"].fontSize, oficial["cuerpo"].fontSize)
        self.assertEqual(sencillo["cuerpo"].alignment, 0)  # a la izquierda
        self.assertEqual(oficial["cuerpo"].alignment, 4)  # justificado
