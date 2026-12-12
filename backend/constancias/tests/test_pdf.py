import tempfile
from datetime import UTC, datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Table

from constancias import integridad
from constancias.models import Alumno, Documento, TipoDocumento
from constancias.pdf import (
    _cargo_en_renglones,
    _contenido,
    _lineas_parejas,
    _sin_huerfana,
    caracteres_no_imprimibles,
    fecha_larga,
    generar_pdf,
    render_cuerpo,
)


class PdfTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        tipo = TipoDocumento.objects.create(
            nombre="Constancia", cuerpo="Se hace constar que <b>{nombre}</b> ({folio})."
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
        cierre = [
            t.replace("<br/>", " ") for t in textos[textos.index("ATENTAMENTE") :] if t
        ]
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


class CargoTest(TestCase):
    cargo = "Director de la Facultad de Ingeniería Mecánica y Eléctrica, Unidad Norte"
    nombre = "Dr. Jesús Rolando Rodríguez Silva"

    def ancho_nombre(self):
        return stringWidth(self.nombre, "Helvetica-Bold", 11)

    def test_un_cargo_largo_se_parte_en_renglones_parejos(self):
        ancho = self.ancho_nombre()
        lineas = _lineas_parejas(self.cargo, "Helvetica", 11, ancho)
        self.assertEqual(len(lineas), 2)
        self.assertEqual(" ".join(lineas), self.cargo)
        anchos = [stringWidth(x, "Helvetica", 11) for x in lineas]
        self.assertTrue(all(a <= ancho for a in anchos))
        self.assertLess(abs(anchos[0] - anchos[1]), 0.1 * ancho)  # casi iguales
        self.assertGreater(max(anchos), 0.95 * ancho)  # casi del ancho del nombre

    def test_un_cargo_corto_se_queda_en_un_renglon(self):
        self.assertEqual(
            _lineas_parejas("Director", "Helvetica", 11, self.ancho_nombre()),
            ["Director"],
        )

    def test_un_cargo_larguisimo_usa_los_renglones_que_necesite(self):
        ancho = self.ancho_nombre()
        lineas = _lineas_parejas(self.cargo * 3, "Helvetica", 11, ancho)
        self.assertGreaterEqual(len(lineas), 5)
        self.assertTrue(all(stringWidth(x, "Helvetica", 11) <= ancho for x in lineas))

    def test_el_cargo_sale_en_dos_renglones_en_el_pdf(self):
        self.assertEqual(
            _cargo_en_renglones(),
            "Director de la Facultad de Ingeniería<br/>"
            "Mecánica y Eléctrica, Unidad Norte",
        )

    def test_el_cargo_se_escapa(self):
        with override_settings(FIRMANTE_CARGO="Dirección & <Coordinación>"):
            self.assertEqual(
                _cargo_en_renglones(), "Dirección &amp; &lt;Coordinación&gt;"
            )
