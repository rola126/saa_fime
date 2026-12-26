"""Constancia laboral: por expediente, con lo que se tenga y sin validación."""

import io
from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from constancias import pdf
from constancias.models import Documento, Empleado, Permisos, TipoDocumento
from constancias.periodos import antiguedad
from constancias.tests import personal


class AntiguedadTest(TestCase):
    def test_anos_y_meses_cumplidos(self):
        hoy = date(2026, 12, 23)
        for desde, esperado in (
            (date(2011, 9, 1), "15 años y 3 meses"),
            (date(2025, 12, 24), "11 meses"),
            (date(2025, 12, 23), "1 año"),
            (date(2026, 11, 23), "1 mes"),
            (date(2026, 12, 1), "menos de un mes"),
            (date(2027, 1, 1), ""),
        ):
            self.assertEqual(antiguedad(desde, hoy), esperado, desde)


class OficioDeComisionTest(TestCase):
    def test_a_futuro_con_hora_y_copias_y_sin_apoyos(self):
        call_command("cargar_inicial", stdout=io.StringIO())
        Empleado.objects.create(expediente="7", nombre="LUIS PRUEBA")  # sin puesto
        admin = User.objects.create_user("admin", password="x", is_staff=True)
        cliente = APIClient()
        cliente.force_authenticate(admin)
        campos = {
            "actividad": "Congreso",
            "lugar": "Saltillo",
            "fecha_inicio": "2099-01-18",
            "fecha_fin": "2099-01-20",
            "hora": "9:00 a 14:00",
            "copias": "Secretaría Administrativa\nArchivo",
        }
        tipo = TipoDocumento.objects.get(nombre="Oficio de Comisión")
        cuerpo = {"tipo": tipo.pk, "expediente": "7", "campos": campos}
        r = cliente.post("/api/documentos/", cuerpo, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        documento = Documento.objects.get()
        texto = pdf.render_cuerpo(documento)
        for dato in ("del 18 al 20 de enero de 2099", "| Hora | 9:00 a 14:00 |"):
            self.assertIn(dato, texto)
        for sobra in ("Apoyos", "Asunto", "{"):
            self.assertNotIn(sobra, texto)
        cierre = pdf._cierre(documento, pdf._estilos(), 15)
        self.assertIn(
            "c.c.p. Secretaría Administrativa<br/>Archivo",
            [getattr(p, "text", "") for p in cierre],
        )


class ConstanciaLaboralTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.tipo = TipoDocumento.objects.get(nombre="Constancia Laboral")
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec = personal("sec", password="x")
        # todo, menos lo de empleados
        Permisos.objects.filter(usuario=cls.sec).update(ve_todo=True, ve_reportes=True)
        Empleado.objects.create(
            expediente="00123",
            nombre="ANA PRUEBA",
            puesto="Docente",
            fecha_relacion_laboral=date(2011, 9, 1),
        )

    def cliente(self, usuario=None):
        cliente = APIClient()
        cliente.force_authenticate(usuario or self.admin)
        return cliente

    def emitir(self, usuario=None, expediente="00123", **campos):
        cuerpo = {"tipo": self.tipo.pk, "expediente": expediente, "campos": campos}
        return self.cliente(usuario).post("/api/documentos/", cuerpo, format="json")

    def hoja(self):
        """El texto de la hoja del único documento emitido."""
        return pdf.render_cuerpo(Documento.objects.get())

    def test_solo_sale_lo_que_se_tiene_o_se_escribe(self):
        r = self.emitir(sueldo="$10,000.00", horario="")
        self.assertEqual(r.status_code, 201, r.data)
        texto = self.hoja()
        for dato in ("ANA PRUEBA", "00123", "Docente", "Antigüedad", "$10,000.00"):
            self.assertIn(dato, texto)
        for vacio in ("Horario", "contratación", "Fecha de ingreso", "{"):
            self.assertNotIn(vacio, texto)
        self.assertEqual(r.data["identificador"], "00123")
        self.assertEqual(r.data["estado_pago"], "gratis")
        self.assertIsNone(r.data["alumno"])
        etiquetas = [d["etiqueta"] for d in r.data["detalles"]]
        self.assertEqual(etiquetas[:2], ["Expediente", "Puesto"])
        lista = self.cliente().get("/api/documentos/?q=00123").data
        self.assertEqual(lista["count"], 1)
        reporte = self.cliente().get("/api/reportes/documentos.xlsx")
        self.assertEqual(reporte.status_code, 200)

    def test_lo_capturado_sirve_para_hacer_otro(self):
        r = self.emitir(sueldo="$10,000.00")
        ruta = f"/api/documentos/{r.data['codigo']}/captura/"
        captura = self.cliente().get(ruta).data
        self.assertEqual(
            (captura["expediente"], captura["campos"], captura["foto"]),
            ("00123", {"dirigida_a": "", "sueldo": "$10,000.00"}, ""),
        )
        otro = self.cliente().post("/api/documentos/", captura, format="json")
        self.assertEqual(otro.status_code, 201, otro.data)
        # quien no maneja empleados ni siquiera ve que existe
        self.assertEqual(self.cliente(self.sec).get(ruta).status_code, 404)

    def test_sale_sin_recuadro_de_validacion_y_no_se_consulta_en_el_portal(self):
        with patch.object(pdf, "_validacion") as recuadro:
            r = self.emitir()
        self.assertEqual(r.status_code, 201, r.data)
        recuadro.assert_not_called()
        self.assertFalse(r.data["con_validacion"])
        portal = APIClient().get(f"/api/verificar/{r.data['codigo']}/")
        self.assertEqual(portal.data["estado"], "no_encontrado")

    def test_cabe_en_una_hoja_con_todo_lleno(self):
        r = self.emitir(
            dirigida_a="Institución bancaria",
            contratacion="Base",
            horario="Lunes a viernes de 8:00 a 15:00",
            sueldo="$10,000.00",
        )
        self.assertEqual(r.status_code, 201, r.data)

    def test_hace_falta_permiso_de_empleados(self):
        self.emitir()
        sec = self.cliente(self.sec)
        r = self.emitir(self.sec)
        self.assertEqual(r.status_code, 400)
        self.assertIn("permite", str(r.data["general"]))
        self.assertEqual(sec.get("/api/empleados/00123/").status_code, 403)
        self.assertEqual(sec.get("/api/documentos/").data["count"], 0)
        self.assertEqual(sec.get("/api/reportes/resumen/").data["total"], 0)
        Permisos.objects.filter(usuario=self.sec).update(empleados=True)
        self.assertEqual(sec.get("/api/empleados/00123/").data["nombre"], "ANA PRUEBA")
        self.assertEqual(sec.get("/api/documentos/").data["count"], 1)
        self.assertEqual(self.emitir(self.sec).status_code, 201)

    def test_un_expediente_que_no_existe_no_emite(self):
        r = self.emitir(expediente="999")
        self.assertEqual(r.status_code, 400)
        self.assertIn("expediente", r.data)
        self.assertEqual(Documento.objects.count(), 0)
