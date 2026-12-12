import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from constancias import firma
from constancias.models import Documento, TipoDocumento

_KEYS = Path(tempfile.mkdtemp())


@override_settings(KEYS_DIR=_KEYS)
class FlujoTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        firma.generar_llaves(forzar=True)
        cls.tipo = TipoDocumento.objects.create(nombre="Constancia", cuerpo="{nombre} {matricula}")
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec1 = User.objects.create_user("sec1", password="x")
        cls.sec2 = User.objects.create_user("sec2", password="x")

    def _emitir(self, user="sec1", **extra):
        self.client.login(username=user, password="x")
        datos = dict(matricula="1234567", nombre="juan perez", carrera="IMTC", tipo=self.tipo.pk,
                     estado_pago="pagado", monto="30", recibo="R-1")
        datos.update(extra)
        return self.client.post("/emitir/", datos)

    def test_emitir_firma_y_pdf(self):
        r = self._emitir()
        self.assertEqual(r.status_code, 302)
        doc = Documento.objects.get()
        self.assertTrue(firma.verificar(doc))
        pdf = self.client.get(f"/documento/{doc.folio}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_pagado_requiere_recibo(self):
        self._emitir(recibo="")
        self.assertEqual(Documento.objects.count(), 0)

    def test_alteracion_invalida_sello(self):
        self._emitir()
        doc = Documento.objects.get()
        doc.datos = {**doc.datos, "nombre": "OTRO"}
        self.assertFalse(firma.verificar(doc))

    def test_secretaria_no_ve_ajenos_admin_si(self):
        self._emitir("sec1")
        doc = Documento.objects.get()
        self.client.login(username="sec2", password="x")
        self.assertEqual(self.client.get(f"/documento/{doc.folio}/").status_code, 403)
        self.client.login(username="admin", password="x")
        self.assertEqual(self.client.get(f"/documento/{doc.folio}/").status_code, 200)

    def test_cancelar_solo_admin_y_verificacion_publica(self):
        self._emitir()
        doc = Documento.objects.get()
        self.assertContains(self.client.get(f"/verificar/{doc.folio}"), "auténtico y vigente")
        self.client.login(username="sec1", password="x")
        self.assertEqual(self.client.post(f"/documento/{doc.folio}/cancelar/").status_code, 403)
        self.client.login(username="admin", password="x")
        self.client.post(f"/documento/{doc.folio}/cancelar/", {"motivo": "error"})
        self.client.logout()
        self.assertContains(self.client.get(f"/verificar/{doc.folio}"), "cancelado")
        self.assertContains(self.client.get("/verificar/FIME-0000-000000"), "no encontrado")
