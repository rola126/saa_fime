"""Pruebas de carteles QR, hoja TPM y reportes de fallas de alumnos."""

import base64
import io
from datetime import timedelta

import openpyxl
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from constancias.models import Alumno, Permisos
from mantenimiento.models import Equipo, FotoFalla, Rutina, Solicitud
from privacidad.expediente import en_excel
from solicitudes import acceso as portal_acceso


def _jpeg_base64() -> str:
    """Genera una imagen JPEG válida (>= 240 px) en base64 para pruebas."""
    buffer = io.BytesIO()
    Image.new("RGB", (320, 320), color=(29, 58, 95)).save(buffer, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


class QrYReportesTest(TestCase):
    """Carteles QR, hojas TPM y envío/revisión de fallas desde el portal de alumnos."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.atiende = User.objects.create_user("mant", password="x")
        Permisos.objects.create(
            usuario=cls.atiende, usa_mantenimiento=True, mantenimiento=True
        )
        cls.docente = User.objects.create_user("doc", password="x")
        Permisos.objects.create(usuario=cls.docente, usa_mantenimiento=True)
        cls.alumno = Alumno.objects.create(
            matricula="25059812",
            nombre="ANA PEÑA RUIZ",
            carrera="Ingeniería en Sistemas Computacionales",
            plan="A14",
            semestre="3",
            estado="activo",
        )
        portal_acceso.guardar_contrasena(cls.alumno, "ClaveSegura-2026!")
        cls.equipo = Equipo.objects.create(
            nombre="Torno paralelo", lugar="Taller de máquinas", numero="UA-100"
        )
        cls.equipo_baja = Equipo.objects.create(
            nombre="Prensa vieja",
            lugar="Taller de máquinas",
            baja=timezone.now(),
            motivo_baja="Fuera de servicio",
        )
        cls.rutina = Rutina.objects.create(
            titulo="Revisión semanal del torno",
            lugar="Taller de máquinas",
            equipo=cls.equipo,
            categoria=Solicitud.Categoria.LABORATORIO,
            puntos="Limpia y sin rebaba\nGuarda puesta",
            cada=7,
            toca=timezone.localdate() + timedelta(days=1),
            quien=cls.docente,
        )

    def setUp(self):
        EstadoModulo.objects.update_or_create(
            clave="mantenimiento", defaults={"activo": True}
        )
        EstadoModulo.objects.update_or_create(
            clave="solicitudes", defaults={"activo": True}
        )

    def _staff(self, usuario) -> APIClient:
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def _portal(self) -> APIClient:
        cliente = APIClient()
        r = cliente.post(
            "/api/portal/entrar/",
            {"matricula": self.alumno.matricula, "contrasena": "ClaveSegura-2026!"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        return cliente

    def test_qr_equipo_y_hoja_rutina_son_pdf(self):
        cliente = self._staff(self.docente)
        r_qr = cliente.get(f"/api/mantenimiento/equipos/{self.equipo.id}/qr/")
        self.assertEqual(r_qr.status_code, 200)
        self.assertEqual(r_qr["Content-Type"], "application/pdf")
        self.assertTrue(r_qr.content.startswith(b"%PDF-"))

        r_hoja = cliente.get(f"/api/mantenimiento/rutinas/{self.rutina.id}/hoja/")
        self.assertEqual(r_hoja.status_code, 200)
        self.assertEqual(r_hoja["Content-Type"], "application/pdf")
        self.assertTrue(r_hoja.content.startswith(b"%PDF-"))

    def test_portal_equipo_activo_baja_y_modulo_apagado(self):
        portal = self._portal()
        r_ok = portal.get(f"/api/portal/equipo/{self.equipo.id}/")
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["nombre"], "Torno paralelo")

        self.assertEqual(
            portal.get(f"/api/portal/equipo/{self.equipo_baja.id}/").status_code, 404
        )
        EstadoModulo.objects.update_or_create(
            clave="mantenimiento", defaults={"activo": False}
        )
        self.assertEqual(
            portal.get(f"/api/portal/equipo/{self.equipo.id}/").status_code, 404
        )

    def test_reporte_con_foto_limite_y_visibilidad_personal(self):
        portal = self._portal()
        r_bad = portal.post(
            "/api/portal/reportar-falla/",
            {
                "titulo": "No enciende",
                "lugar": "Taller",
                "foto": "no-es-imagen",
            },
            format="json",
        )
        self.assertEqual(r_bad.status_code, 400)
        self.assertIn("foto", r_bad.json())

        r_ok = portal.post(
            "/api/portal/reportar-falla/",
            {
                "titulo": "Banda suelta",
                "lugar": "",
                "equipo": self.equipo.id,
                "categoria": "laboratorio",
                "detalle": "Se escuchó un golpe",
                "foto": _jpeg_base64(),
            },
            format="json",
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(len(r_ok.json()["reportes"]), 1)

        falla = Solicitud.objects.get(reportada_por_alumno=self.alumno)
        self.assertEqual(falla.lugar, "Taller de máquinas")
        foto = FotoFalla.objects.get(solicitud=falla)

        # Quien atiende ve datos del alumno y puede abrir la foto.
        mant = self._staff(self.atiende)
        det = mant.get(f"/api/mantenimiento/{falla.id}/")
        self.assertEqual(det.status_code, 200)
        self.assertEqual(det.json()["alumno_matricula"], self.alumno.matricula)
        self.assertTrue(det.json()["reportada_por"].startswith("Alumno: "))
        self.assertEqual(det.json()["fotos"], [foto.id])

        r_foto = mant.get(f"/api/mantenimiento/{falla.id}/fotos/{foto.id}/")
        self.assertEqual(r_foto.status_code, 200)
        self.assertEqual(r_foto["Content-Type"], "image/jpeg")

        # Quien solo reporta no ve la falla ni la foto del alumno.
        doc = self._staff(self.docente)
        self.assertEqual(doc.get(f"/api/mantenimiento/{falla.id}/").status_code, 404)
        self.assertEqual(
            doc.get(f"/api/mantenimiento/{falla.id}/fotos/{foto.id}/").status_code, 404
        )

        # Excel ARCO incluye la hoja "Reportes de fallas".
        libro = openpyxl.load_workbook(io.BytesIO(en_excel(self.alumno).content))
        self.assertIn("Reportes de fallas", libro.sheetnames)
        hoja = libro["Reportes de fallas"]
        self.assertEqual(hoja["C2"].value, "Banda suelta")

        # Máximo 5 reportes abiertos por alumno.
        for i in range(4):
            r = portal.post(
                "/api/portal/reportar-falla/",
                {"titulo": f"Falla {i}", "lugar": "Salón 1"},
                format="json",
            )
            self.assertEqual(r.status_code, 200)
        r_extra = portal.post(
            "/api/portal/reportar-falla/",
            {"titulo": "Sexta falla", "lugar": "Salón 1"},
            format="json",
        )
        self.assertEqual(r_extra.status_code, 400)
