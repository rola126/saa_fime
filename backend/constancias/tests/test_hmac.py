"""Pruebas del sello HMAC-SHA256 de documentos emitidos."""

import io

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from constancias import integridad
from constancias.models import ArchivoPdf, Documento, TipoDocumento
from constancias.services import emitir_documento, estado_de


class SelloHmacTest(TestCase):
    """Compatibilidad con documentos previos y detección de alteraciones con clave."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.tipo = TipoDocumento.objects.get(nombre="Constancia de Estudios")

    def _emitir(self, matricula="25059901"):
        return emitir_documento(
            usuario=self.admin,
            tipo=self.tipo,
            datos_alumno={
                "matricula": matricula,
                "nombre": "LUIS PÉREZ",
                "carrera": "Ingeniería en Sistemas Computacionales",
                "plan": "A14",
            },
            campos={"periodo": "x", "semestre": "3", "situacion": "regular"},
            estado_pago="pagado",
            recibo="R-1",
        )

    @override_settings(SELLO_CLAVE="")
    def test_sin_clave_queda_vacio_y_sigue_vigente(self):
        doc = self._emitir("25059901")
        self.assertEqual(doc.sello_hmac, "")
        self.assertEqual(estado_de(doc), "vigente")

    @override_settings(SELLO_CLAVE="clave-de-prueba-larga-fime")
    def test_con_clave_sella_y_detecta_alteracion_aun_recalculando_sha256(self):
        doc = self._emitir("25059902")
        self.assertEqual(len(doc.sello_hmac), 64)
        self.assertEqual(estado_de(doc), "vigente")

        # Si alguien modifica los datos y recalcula huella SHA-256 sin la clave HMAC,
        # el documento debe salir alterado.
        nuevos_datos = {**doc.datos, "nombre": "OTRO NOMBRE"}
        doc.datos = nuevos_datos
        integridad.sellar_datos(doc)
        Documento.objects.filter(pk=doc.pk).update(
            datos=nuevos_datos, huella=doc.huella
        )
        doc.refresh_from_db()
        self.assertEqual(estado_de(doc), "alterado")

    @override_settings(SELLO_CLAVE="clave-de-prueba-larga-fime")
    def test_detecta_pdf_alterado_aun_recalculando_huella_pdf(self):
        doc = self._emitir("25059903")
        falso = b"%PDF-1.4 alterado"
        ArchivoPdf.objects.filter(documento=doc).update(contenido=falso)
        Documento.objects.filter(pk=doc.pk).update(huella_pdf=integridad.sha256(falso))
        doc.refresh_from_db()
        self.assertEqual(estado_de(doc), "alterado")

    def test_cambiar_o_quitar_clave_marca_documento_sellado_como_alterado(self):
        with override_settings(SELLO_CLAVE="clave-original-123456"):
            doc = self._emitir("25059904")
            self.assertEqual(estado_de(doc), "vigente")

        with override_settings(SELLO_CLAVE="clave-distinta-987654"):
            self.assertEqual(estado_de(doc), "alterado")

        with override_settings(SELLO_CLAVE=""):
            self.assertEqual(estado_de(doc), "alterado")
