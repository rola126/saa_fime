from django.test import TestCase, override_settings
from rest_framework.test import APIClient


@override_settings(AUTH_DISABLED=True, DEBUG=True)
class SinLoginTest(TestCase):
    def test_local_entra_como_administrador(self):
        r = APIClient().get("/api/auth/yo/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["username"], "administrador")
        self.assertTrue(r.data["es_admin"])
        self.assertTrue(r.data["sin_login"])

    def test_usuario_admin_no_tiene_contrasena(self):
        APIClient().get("/api/auth/yo/")
        from django.contrib.auth.models import User

        self.assertFalse(
            User.objects.get(username="administrador").has_usable_password()
        )

    def test_desde_otra_maquina_sigue_pidiendo_credenciales(self):
        r = APIClient(REMOTE_ADDR="192.168.1.50").get("/api/documentos/")
        self.assertEqual(r.status_code, 401)

    def test_panel_admin_abre_sesion_local(self):
        r = self.client.get("/admin/")
        self.assertEqual(r.status_code, 200)

    def test_panel_admin_remoto_redirige_a_login(self):
        r = self.client.get("/admin/", REMOTE_ADDR="192.168.1.50")
        self.assertEqual(r.status_code, 302)

    @override_settings(DEBUG=False)
    def test_sin_debug_no_aplica(self):
        self.assertEqual(APIClient().get("/api/documentos/").status_code, 401)


class ModoNormalTest(TestCase):
    def test_apagado_por_defecto(self):
        self.assertEqual(APIClient().get("/api/documentos/").status_code, 401)
