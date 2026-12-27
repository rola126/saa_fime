"""Pruebas de capacitación, certificaciones, constancias PDF, resumen y Excel."""

import io
from datetime import timedelta

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from capacitacion.models import RegistroCapacitacion
from constancias.models import Empleado, Permisos
from constancias.padron import TAMANO_MAXIMO


class CapacitacionTest(TestCase):
    """Permisos, constancias PDF seguras, vencimientos y exportación a Excel."""

    @classmethod
    def setUpTestData(cls):
        cls.lector = User.objects.create_user("lector", password="x")
        Permisos.objects.create(usuario=cls.lector, usa_capacitacion=True)
        cls.gestor = User.objects.create_user("gestor", password="x")
        Permisos.objects.create(
            usuario=cls.gestor, usa_capacitacion=True, maneja_capacitacion=True
        )
        cls.emp1 = Empleado.objects.create(expediente="E001", nombre="María Torres")
        cls.emp2 = Empleado.objects.create(expediente="E002", nombre="Luis Gómez")

    def setUp(self):
        EstadoModulo.objects.update_or_create(
            clave="capacitacion", defaults={"activo": True}
        )

    def cliente(self, usuario):
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def test_modulo_apagado_y_permisos_con_jwt(self):
        EstadoModulo.objects.update_or_create(
            clave="capacitacion", defaults={"activo": False}
        )
        self.assertEqual(
            self.cliente(self.gestor).get("/api/capacitacion/registros/").status_code,
            403,
        )
        EstadoModulo.objects.update_or_create(
            clave="capacitacion", defaults={"activo": True}
        )
        lector = self.cliente(self.lector)
        self.assertEqual(lector.get("/api/capacitacion/registros/").status_code, 200)
        self.assertEqual(
            lector.get("/api/capacitacion/registros/excel/").status_code, 403
        )
        self.assertEqual(
            lector.post(
                "/api/capacitacion/registros/",
                {
                    "empleado": self.emp1.pk,
                    "tipo": "curso",
                    "nombre": "No",
                    "fecha": str(timezone.localdate()),
                },
                format="json",
            ).status_code,
            403,
        )

    def test_crud_personas_pdf_resumen_y_excel(self):
        gestor = self.cliente(self.gestor)
        lector = self.cliente(self.lector)
        hoy = timezone.localdate()

        personas = gestor.get("/api/capacitacion/registros/personas/")
        self.assertEqual(personas.status_code, 200)
        self.assertEqual(len(personas.data), 2)

        r1 = gestor.post(
            "/api/capacitacion/registros/",
            {
                "empleado": self.emp1.pk,
                "tipo": "seguridad",
                "nombre": "=HYPERLINK('x')",
                "institucion": "Protección Civil",
                "horas": 12,
                "fecha": str(hoy - timedelta(days=30)),
                "vence": str(hoy + timedelta(days=30)),
            },
            format="json",
        )
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r1.data["vigencia"], "por_vencer")
        rid = r1.data["id"]

        RegistroCapacitacion.objects.create(
            empleado=self.emp2,
            tipo=RegistroCapacitacion.Tipo.PRODEP,
            nombre="Perfil deseable",
            horas=8,
            fecha=hoy,
            vence=hoy - timedelta(days=1),
            registrado_por=self.gestor,
        )

        # Valida que no acepte archivos falsos ni mayores a 5 MB.
        url_pdf = f"/api/capacitacion/registros/{rid}/constancia/"
        malo = SimpleUploadedFile(
            "malo.pdf", b"no soy pdf", content_type="application/pdf"
        )
        self.assertEqual(
            gestor.post(url_pdf, {"archivo": malo}, format="multipart").status_code,
            400,
        )
        grande = SimpleUploadedFile(
            "grande.pdf",
            b"%PDF-" + b"0" * TAMANO_MAXIMO,
            content_type="application/pdf",
        )
        self.assertEqual(
            gestor.post(url_pdf, {"archivo": grande}, format="multipart").status_code,
            400,
        )

        bueno = SimpleUploadedFile(
            "../../constancia mala?.pdf",
            b"%PDF-1.4 valida",
            content_type="application/pdf",
        )
        sub = gestor.post(url_pdf, {"archivo": bueno}, format="multipart")
        self.assertEqual(sub.status_code, 200)
        self.assertTrue(sub.data["con_constancia"])
        self.assertNotIn("/", sub.data["constancia_nombre"])
        self.assertNotIn("..", sub.data["constancia_nombre"])

        desc = lector.get(url_pdf)
        self.assertEqual(desc.status_code, 200)
        self.assertEqual(
            desc["Content-Disposition"], f'inline; filename="constancia-{rid}.pdf"'
        )
        self.assertTrue(desc.content.startswith(b"%PDF-"))

        res = lector.get("/api/capacitacion/registros/resumen/").data
        self.assertEqual(res["total"], 2)
        self.assertEqual(res["vencidas"], 1)
        self.assertEqual(res["por_vencer"], 1)
        self.assertEqual(res["horas_anio"], 20)
        self.assertEqual(res["empleados_anio"], 2)

        excel = gestor.get("/api/capacitacion/registros/excel/")
        self.assertEqual(excel.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(excel.content))
        ws = wb.active
        self.assertNotIn("f", {c.data_type for fila in ws for c in fila})

        self.assertEqual(gestor.delete(url_pdf).status_code, 204)
        self.assertEqual(lector.get(url_pdf).status_code, 404)
