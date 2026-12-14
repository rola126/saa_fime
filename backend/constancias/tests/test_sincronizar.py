import hashlib
import hmac
import io
import json
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from constancias.models import Documento, TipoDocumento
from constancias.services import cancelar_documento, emitir_documento

ALUMNO = {
    "matricula": "20123456",
    "nombre": "Juan Carlos Pérez Hernández",
    "carrera": "Ingeniería en Sistemas Computacionales",
    "plan": "A14",
}
CAMPOS = {"periodo": "x", "semestre": "7", "situacion": "regular"}


def sincronizar():
    """Ejecuta el comando con la web simulada; devuelve (llamada, mensaje enviado)."""
    with mock.patch("requests.post") as post:
        post.return_value.raise_for_status.return_value = None
        call_command("sincronizar_web", stdout=io.StringIO())
    if not post.called:
        return None, None
    return post.call_args, json.loads(post.call_args.kwargs["data"])


@override_settings(FIME_SYNC_URL="https://web.test/recibir", FIME_SYNC_SECRET="secreto")
class SincronizarWebTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.secretaria = User.objects.create_user("sec", password="x")
        cls.tipo = TipoDocumento.objects.get(nombre="Constancia de Estudios")

    def emitir(self):
        return emitir_documento(
            usuario=self.secretaria,
            tipo=self.tipo,
            datos_alumno=ALUMNO,
            campos=CAMPOS,
            estado_pago="beca",
        )

    def test_envia_nombre_carrera_y_tipo_de_documento(self):
        doc = self.emitir()
        _, mensaje = sincronizar()
        [enviado] = mensaje["documentos"]
        self.assertEqual(
            enviado["nombre"], "JUAN CARLOS PÉREZ HERNÁNDEZ"
        )  # como en el PDF
        self.assertEqual(enviado["carrera"], "Ingeniería en Sistemas Computacionales")
        self.assertEqual(enviado["tipo"], "Constancia de Estudios")
        self.assertEqual(enviado["tipo_clave"], self.tipo.clave)
        self.assertEqual(enviado["codigo"], doc.codigo)
        self.assertEqual(enviado["folio"], doc.folio)
        self.assertNotIn("nombre_parcial", enviado)

    def test_no_envia_datos_que_la_web_no_muestra(self):
        self.emitir()
        llamada, mensaje = sincronizar()
        [enviado] = mensaje["documentos"]
        self.assertEqual(
            set(enviado),
            {
                "folio",
                "codigo",
                "tipo",
                "tipo_clave",
                "fecha",
                "nombre",
                "carrera",
                "huella",
                "huella_pdf",
                "cancelado",
            },
        )
        texto = llamada.kwargs["data"].decode()
        for privado in ("20123456", "regular"):
            self.assertNotIn(privado, texto)

    def test_firma_hmac_del_cuerpo(self):
        self.emitir()
        llamada, _ = sincronizar()
        esperada = hmac.new(
            b"secreto", llamada.kwargs["data"], hashlib.sha256
        ).hexdigest()
        self.assertEqual(llamada.kwargs["headers"]["X-FIME-Signature"], esperada)

    def test_un_documento_se_envia_una_vez_y_la_cancelacion_se_reenvia(self):
        doc = self.emitir()
        self.assertEqual(len(sincronizar()[1]["documentos"]), 1)
        self.assertIsNone(sincronizar()[0])  # nada pendiente: no hay envío
        cancelar_documento(Documento.objects.get(pk=doc.pk), "error de captura")
        [reenviado] = sincronizar()[1]["documentos"]
        self.assertTrue(reenviado["cancelado"])
        self.assertEqual(reenviado["codigo"], doc.codigo)
