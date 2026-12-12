import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from constancias import firma
from constancias.models import Documento, TipoDocumento

_KEYS = Path(tempfile.mkdtemp())

ALUMNO = {"matricula": "1234567", "nombre": "juan perez", "carrera": "IMTC"}


@override_settings(KEYS_DIR=_KEYS)
class ApiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        firma.generar_llaves(forzar=True)
        cls.tipo = TipoDocumento.objects.create(
            nombre="Constancia", cuerpo="{nombre} {matricula}", costo=30
        )
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec1 = User.objects.create_user("sec1", password="x")
        cls.sec2 = User.objects.create_user("sec2", password="x")

    def cliente(self, usuario=None):
        client = APIClient()
        if usuario:
            client.force_authenticate(usuario)
        return client

    def emitir(self, usuario=None, **extra):
        cuerpo = {
            "alumno": ALUMNO,
            "tipo": self.tipo.pk,
            "estado_pago": "pagado",
            "monto": "30",
            "recibo": "R-1",
            **extra,
        }
        return self.cliente(usuario or self.sec1).post(
            "/api/documentos/", cuerpo, format="json"
        )

    def test_requiere_autenticacion(self):
        self.assertEqual(self.cliente().get("/api/documentos/").status_code, 401)

    def test_login_devuelve_tokens(self):
        r = self.cliente().post(
            "/api/auth/login/", {"username": "sec1", "password": "x"}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)

    def test_emitir_firma_y_pdf(self):
        r = self.emitir()
        self.assertEqual(r.status_code, 201, r.data)
        doc = Documento.objects.get()
        self.assertTrue(firma.verificar(doc))
        self.assertEqual(doc.alumno.nombre, "JUAN PEREZ")
        pdf = self.cliente(self.sec1).get(f"/api/documentos/{doc.folio}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_pagado_requiere_recibo(self):
        r = self.emitir(recibo="")
        self.assertEqual(r.status_code, 400)
        self.assertIn("recibo", r.data)

    def test_beca_fuerza_monto_cero(self):
        self.emitir(estado_pago="beca", recibo="")
        self.assertEqual(Documento.objects.get().monto, 0)

    def test_alteracion_invalida_sello(self):
        self.emitir()
        doc = Documento.objects.get()
        doc.datos = {**doc.datos, "nombre": "OTRO"}
        self.assertFalse(firma.verificar(doc))

    def test_secretaria_solo_ve_los_suyos(self):
        self.emitir(self.sec1)
        folio = Documento.objects.get().folio
        self.assertEqual(
            self.cliente(self.sec2).get(f"/api/documentos/{folio}/").status_code, 404
        )
        self.assertEqual(
            self.cliente(self.admin).get(f"/api/documentos/{folio}/").status_code, 200
        )
        self.assertEqual(
            self.cliente(self.sec2).get("/api/documentos/").data["count"], 0
        )

    def test_pago_editable_pero_no_los_datos(self):
        self.emitir()
        doc = Documento.objects.get()
        r = self.cliente(self.sec1).patch(
            f"/api/documentos/{doc.folio}/",
            {"estado_pago": "pendiente", "recibo": "", "periodo": "hack"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        doc.refresh_from_db()
        self.assertEqual(doc.estado_pago, "pendiente")
        self.assertEqual(doc.periodo, "")
        self.assertTrue(firma.verificar(doc))

    def test_cancelar_solo_admin_y_verificacion_publica(self):
        self.emitir()
        folio = Documento.objects.get().folio
        publico = self.cliente().get(f"/api/verificar/{folio}/")
        self.assertTrue(publico.data["valido"])
        self.assertNotIn("1234567", str(publico.data))
        self.assertEqual(
            self.cliente(self.sec1)
            .post(f"/api/documentos/{folio}/cancelar/", {"motivo": "x"}, format="json")
            .status_code,
            403,
        )
        self.cliente(self.admin).post(
            f"/api/documentos/{folio}/cancelar/", {"motivo": "error"}, format="json"
        )
        self.assertFalse(self.cliente().get(f"/api/verificar/{folio}/").data["valido"])
        self.assertEqual(
            self.cliente(self.sec1).get(f"/api/documentos/{folio}/pdf/").status_code,
            409,
        )

    def test_verificar_folio_inexistente(self):
        r = self.cliente().get("/api/verificar/FIME-0000-000000/")
        self.assertFalse(r.data["encontrado"])

    def test_filtros_y_total(self):
        self.emitir()
        self.emitir(estado_pago="pendiente", recibo="")
        r = self.cliente(self.admin).get("/api/documentos/?estado_pago=pagado")
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(r.data["total_cobrado"], 30)
