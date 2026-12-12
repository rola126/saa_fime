import tempfile
from pathlib import Path

from django.test import TestCase, override_settings
from rest_framework.test import APIClient


class SaludTest(TestCase):
    def test_responde_sin_credenciales(self):
        r = self.client.get("/salud/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True})


class FrontendTest(TestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        (self.carpeta / "index.html").write_text("<html>app</html>")

    def test_las_rutas_de_la_app_devuelven_el_index(self):
        with override_settings(FRONTEND_DIST=str(self.carpeta)):
            for ruta in ("/emitir", "/documento/FIME-2026-000001", "/verificar/X"):
                r = self.client.get(ruta)
                self.assertEqual(r.status_code, 200, ruta)
                self.assertEqual(b"".join(r.streaming_content), b"<html>app</html>")

    def test_la_api_y_el_admin_no_caen_en_el_frontend(self):
        with override_settings(FRONTEND_DIST=str(self.carpeta)):
            self.assertEqual(self.client.get("/api/no-existe/").status_code, 404)
            self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_sin_frontend_configurado_es_404(self):
        self.assertEqual(self.client.get("/emitir").status_code, 404)


@override_settings(
    AUTH_DISABLED=True, DEBUG=True, AUTH_DISABLED_REDES=["172.16.0.0/12"]
)
class RedesSinLoginTest(TestCase):
    def test_la_red_del_contenedor_entra_como_administrador(self):
        r = APIClient(REMOTE_ADDR="172.18.0.1").get("/api/auth/yo/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["es_admin"])

    def test_otra_red_sigue_pidiendo_credenciales(self):
        for ip in ("192.168.1.50", "127.0.0.1", "8.8.8.8"):
            r = APIClient(REMOTE_ADDR=ip).get("/api/documentos/")
            self.assertEqual(r.status_code, 401, ip)

    def test_direccion_invalida_no_entra(self):
        r = APIClient(REMOTE_ADDR="no-es-una-ip").get("/api/documentos/")
        self.assertEqual(r.status_code, 401)
