import tempfile
from pathlib import Path

from django.test import TestCase, override_settings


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
