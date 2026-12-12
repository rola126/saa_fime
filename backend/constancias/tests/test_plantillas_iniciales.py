"""Las plantillas que trae el sistema deben emitirse de punta a punta."""

import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from constancias import firma
from constancias.models import Documento, TipoDocumento
from constancias.pdf import render_cuerpo

_KEYS = Path(tempfile.mkdtemp())

ALUMNO = {
    "matricula": "1100001",
    "nombre": "maria gonzalez ruiz",
    "carrera": "Ingeniería Mecánica Electricista",
    "plan": "A05",
}


@override_settings(KEYS_DIR=_KEYS)
class PlantillasInicialesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        firma.generar_llaves(forzar=True)
        call_command("cargar_inicial", verbosity=0)
        cls.usuario = User.objects.create_user("sec", password="x")

    def emitir(self, nombre_tipo, campos):
        tipo = TipoDocumento.objects.get(nombre=nombre_tipo)
        client = APIClient()
        client.force_authenticate(self.usuario)
        return client.post(
            "/api/documentos/",
            {
                "alumno": ALUMNO,
                "tipo": tipo.pk,
                "campos": campos,
                "estado_pago": "beca",
            },
            format="json",
        )

    def test_constancia_de_estudios(self):
        r = self.emitir(
            "Constancia de Estudios",
            {"periodo": "Ago-Dic 2026", "semestre": "3", "situacion": "regular"},
        )
        self.assertEqual(r.status_code, 201, r.data)
        texto = render_cuerpo(Documento.objects.get())
        self.assertIn("MARIA GONZALEZ RUIZ", texto)
        self.assertIn("semestre <b>3</b> de <b>9</b>", texto)
        self.assertNotIn("Periodos vacacionales", texto)  # opcional y vacío
        self.assertNotIn("{", texto)  # ninguna variable quedó sin llenar

    def test_terminacion_con_mes_y_anio_de_egreso(self):
        r = self.emitir(
            "Constancia de Terminación de Estudios",
            {"egreso_mes": "junio", "egreso_anio": "2023", "promedio": "88.5"},
        )
        self.assertEqual(r.status_code, 201, r.data)
        texto = render_cuerpo(Documento.objects.get())
        self.assertIn("egreso en <b>junio de 2023</b>", texto)
        self.assertNotIn("{", texto)

    def test_el_mes_de_egreso_solo_puede_ser_junio_o_diciembre(self):
        for mes in ("marzo", "Junio", "6", ""):
            r = self.emitir(
                "Constancia de Terminación de Estudios",
                {"egreso_mes": mes, "egreso_anio": "2023", "promedio": "88.5"},
            )
            self.assertEqual(r.status_code, 400, mes)
            self.assertIn("egreso_mes", r.data["campos"])
        r = self.emitir(
            "Constancia de Terminación de Estudios",
            {"egreso_mes": "diciembre", "egreso_anio": "2023", "promedio": "88.5"},
        )
        self.assertEqual(r.status_code, 201, r.data)

    def test_ya_no_se_piden_fecha_de_egreso_ni_generacion(self):
        tipo = TipoDocumento.objects.get(nombre="Constancia de Terminación de Estudios")
        claves = [c.clave for c in tipo.campos.all()]
        self.assertEqual(claves, ["egreso_mes", "egreso_anio", "promedio"])
