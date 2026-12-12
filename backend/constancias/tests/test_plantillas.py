import io
import re

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm

from constancias.models import Carrera, Documento, TipoDocumento
from constancias.pdf import TITULO_MINIMO, _titulo_en_un_renglon, render_cuerpo
from constancias.services import emitir_documento, pdf_de

ALUMNO = {
    "matricula": "20123456",
    "nombre": "Juan Carlos Pérez Hernández",
    "carrera": "Ingeniería Mecánica Electricista",
    "plan": "966",
}
TERMINACION = "Constancia de Terminación de Estudios"
ESTUDIOS = "Constancia de Estudios"


def paginas(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page(?!s)", pdf))


class PlantillasInicialesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.usuario = User.objects.create_user("sec", password="x")

    def emitir(self, tipo, campos, alumno=None):
        return emitir_documento(
            usuario=self.usuario,
            tipo=TipoDocumento.objects.get(nombre=tipo),
            datos_alumno=alumno or ALUMNO,
            campos=campos,
            estado_pago="pagado",
            monto=100,
            recibo="R-1",
        )

    def terminacion(self, **campos):
        base = {"fecha_egreso": "2026-06", "promedio": "88.14"}
        return self.emitir(TERMINACION, {**base, **campos})

    def test_terminacion_no_lleva_destinatario(self):
        tipo = TipoDocumento.objects.get(nombre=TERMINACION)
        self.assertFalse(tipo.campos.filter(clave="dirigida_a").exists())
        texto = render_cuerpo(self.terminacion())
        self.assertNotIn("corresponda", texto.lower())
        self.assertTrue(texto.startswith("La Universidad"))

    def test_la_fecha_de_egreso_es_solo_mes_y_anio(self):
        campo = TipoDocumento.objects.get(nombre=TERMINACION).campos.get(
            clave="fecha_egreso"
        )
        self.assertEqual(campo.tipo, "mes_anio")
        texto = render_cuerpo(self.terminacion())
        self.assertIn("| Fecha de egreso | junio de 2026 |", texto)
        self.assertNotIn("30 de junio", texto)

    def test_terminacion_no_pide_ni_imprime_la_generacion(self):
        tipo = TipoDocumento.objects.get(nombre=TERMINACION)
        self.assertEqual(
            list(tipo.campos.values_list("clave", flat=True)),
            ["fecha_egreso", "promedio"],
        )
        self.assertNotIn("Generación", render_cuerpo(self.terminacion()))

    def test_mecatronica_se_llama_ingenieria_mecatronica(self):
        carrera = Carrera.objects.get(siglas="IMTC")
        self.assertEqual(carrera.nombre, "Ingeniería Mecatrónica")
        self.assertFalse(Carrera.objects.filter(nombre__contains="en Mecatr").exists())

    def test_terminacion_lleva_la_informacion_academica(self):
        texto = render_cuerpo(self.terminacion())
        for esperado in (
            "Ingeniería Mecánica Electricista",
            "966 (10 semestres)",
            "junio de 2026",
            "| Promedio general | 88.14 |",
            "Unidad Norte",
        ):
            self.assertIn(esperado, texto)

    def test_terminacion_cabe_en_una_hoja_incluso_con_textos_largos(self):
        alumno = {
            **ALUMNO,
            "nombre": "María Guadalupe de la Cruz Rodríguez-Villarreal",
            "carrera": "Ingeniería en Sistemas Computacionales",
            "plan": "A14",
        }
        doc = self.emitir(
            TERMINACION,
            {
                "fecha_egreso": "2025-12",
                "promedio": "95.5",
            },
            alumno,
        )
        self.assertEqual(paginas(pdf_de(doc)), 1)

    def test_estudios_sigue_funcionando(self):
        doc = self.emitir(
            ESTUDIOS,
            {
                "periodo": "Agosto-Diciembre 2026",
                "semestre": "7",
                "situacion": "regular",
            },
        )
        self.assertEqual(paginas(pdf_de(doc)), 1)
        self.assertEqual(Documento.objects.count(), 1)


class TituloTest(TestCase):
    estilo = ParagraphStyle("t", fontName="Times-Roman", fontSize=21, leading=24)

    def test_un_titulo_corto_conserva_su_tamano(self):
        ajustado = _titulo_en_un_renglon("Constancia de Estudios", self.estilo, 11 * cm)
        self.assertIs(ajustado, self.estilo)

    def test_un_titulo_largo_se_achica_para_caber_en_un_renglon(self):
        ancho = 11 * cm
        ajustado = _titulo_en_un_renglon(TERMINACION, self.estilo, ancho)
        self.assertLess(ajustado.fontSize, 21)
        self.assertGreaterEqual(ajustado.fontSize, TITULO_MINIMO)
        self.assertGreater(ajustado.leading, ajustado.fontSize)

    def test_si_ni_achicado_cabe_se_queda_en_el_minimo(self):
        ajustado = _titulo_en_un_renglon(TERMINACION * 3, self.estilo, 11 * cm)
        self.assertEqual(ajustado.fontSize, TITULO_MINIMO)
