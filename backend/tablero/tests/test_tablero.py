"""Pruebas del Tablero de la dirección y su informe ejecutivo en PDF."""

import io

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from constancias.models import Permisos


class TableroTest(TestCase):
    """Control de acceso, cálculo del periodo previo y exportación PDF."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.sin_permiso = User.objects.create_user("normal", password="x")
        Permisos.objects.create(usuario=cls.sin_permiso)
        cls.director = User.objects.create_user("dir", password="x")
        Permisos.objects.create(usuario=cls.director, usa_tablero=True)

    def _staff(self, usuario) -> APIClient:
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def test_modulo_apagado_y_permisos_con_jwt(self):
        EstadoModulo.objects.update_or_create(
            clave="tablero", defaults={"activo": False}
        )
        dir_cli = self._staff(self.director)
        self.assertEqual(dir_cli.get("/api/tablero/resumen/").status_code, 403)
        self.assertEqual(dir_cli.get("/api/tablero/informe.pdf").status_code, 403)

        EstadoModulo.objects.update_or_create(
            clave="tablero", defaults={"activo": True}
        )
        self.assertEqual(
            self._staff(self.sin_permiso).get("/api/tablero/resumen/").status_code, 403
        )

    def test_resumen_compara_periodo_previo_y_respeta_modulos_encendidos(self):
        EstadoModulo.objects.update_or_create(
            clave="tablero", defaults={"activo": True}
        )
        EstadoModulo.objects.update_or_create(
            clave="tramites", defaults={"activo": True}
        )
        EstadoModulo.objects.update_or_create(
            clave="compras", defaults={"activo": False}
        )
        EstadoModulo.objects.update_or_create(
            clave="capacitacion", defaults={"activo": False}
        )
        r = self._staff(self.director).get(
            "/api/tablero/resumen/?desde=2026-02-01&hasta=2026-02-10"
        )
        self.assertEqual(r.status_code, 200)
        datos = r.json()
        self.assertEqual(datos["anterior_desde"], "2026-01-22")
        self.assertEqual(datos["anterior_hasta"], "2026-01-31")
        self.assertIn("tramites", datos["secciones"])
        self.assertNotIn("compras", datos["secciones"])
        self.assertNotIn("capacitacion", datos["secciones"])

    def test_informe_pdf_responde_privado_y_no_store(self):
        EstadoModulo.objects.update_or_create(
            clave="tablero", defaults={"activo": True}
        )
        EstadoModulo.objects.update_or_create(
            clave="mantenimiento", defaults={"activo": True}
        )
        r = self._staff(self.director).get(
            "/api/tablero/informe.pdf?desde=2026-02-01&hasta=2026-02-10"
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertEqual(r["Cache-Control"], "private, no-store")
        self.assertTrue(r.content.startswith(b"%PDF-"))
