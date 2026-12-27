"""Pruebas de machotes e importación desde Excel en Mantenimiento."""

import io
from decimal import Decimal

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from constancias.models import Permisos
from mantenimiento.models import Equipo, Insumo, Movimiento
from pagos.models import Concepto


def _xlsx(hoja: str, encabezados: list[str], filas: list[list]) -> SimpleUploadedFile:
    libro = openpyxl.Workbook()
    ws = libro.active
    ws.title = hoja
    ws.append(encabezados)
    for fila in filas:
        ws.append(fila)
    buf = io.BytesIO()
    libro.save(buf)
    return SimpleUploadedFile(
        "carga.xlsx",
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


class MantenimientoExcelTest(TestCase):
    """Carga masiva y descarga de machotes para equipos e insumos."""

    @classmethod
    def setUpTestData(cls):
        cls.tecnico = User.objects.create_user("tec", password="x")
        Permisos.objects.create(
            usuario=cls.tecnico, usa_mantenimiento=True, mantenimiento=True
        )
        cls.docente = User.objects.create_user("doc", password="x")
        Permisos.objects.create(usuario=cls.docente, usa_mantenimiento=True)

    def cliente(self, usuario):
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def test_equipos_machote_e_importacion(self):
        self.assertEqual(
            self.cliente(self.docente)
            .get("/api/mantenimiento/equipos/machote/")
            .status_code,
            403,
        )
        tec = self.cliente(self.tecnico)
        r = tec.get("/api/mantenimiento/equipos/machote/")
        self.assertEqual(r.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Equipos"])

        cols = [
            "Nombre",
            "Taller o laboratorio",
            "Número de inventario",
            "Marca, modelo y serie",
            "Materias que lo usan",
        ]
        archivo = _xlsx(
            "Equipos",
            cols,
            [
                ["Torno CNC", "Taller Mecánico", "INV-1", "Haas ST-10", "Manufactura"],
                ["Prensa", "Taller Mecánico", "", "Genérica", ""],
            ],
        )
        r_imp = tec.post(
            "/api/mantenimiento/equipos/importar/",
            {"archivo": archivo},
            format="multipart",
        )
        self.assertEqual(r_imp.status_code, 200)
        self.assertEqual(r_imp.data, {"nuevos": 2, "actualizados": 0})

        # Actualiza el que coincide por número de inventario.
        archivo2 = _xlsx(
            "Equipos",
            cols,
            [["Torno CNC Nuevo", "Taller A", "inv-1", "", ""]],
        )
        r_upd = tec.post(
            "/api/mantenimiento/equipos/importar/",
            {"archivo": archivo2},
            format="multipart",
        )
        self.assertEqual(r_upd.data, {"nuevos": 0, "actualizados": 1})
        self.assertEqual(Equipo.objects.get(numero="INV-1").nombre, "Torno CNC Nuevo")

        malo = _xlsx("Equipos", cols, [["Sin taller", "", "INV-9", "", ""]])
        r_err = tec.post(
            "/api/mantenimiento/equipos/importar/",
            {"archivo": malo},
            format="multipart",
        )
        self.assertEqual(r_err.status_code, 400)
        self.assertIn("Fila 2", str(r_err.data))

    def test_insumos_machote_importacion_y_validaciones(self):
        tec = self.cliente(self.tecnico)
        self.assertEqual(
            self.cliente(self.docente)
            .get("/api/mantenimiento/insumos/machote/")
            .status_code,
            403,
        )
        r = tec.get("/api/mantenimiento/insumos/machote/")
        self.assertEqual(r.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Insumos"])

        cols = [
            "Nombre",
            "Tipo",
            "Unidad",
            "Almacén",
            "Existencia inicial",
            "Mínimo",
            "Deseado",
            "Número de parte",
        ]
        archivo = _xlsx(
            "Insumos",
            cols,
            [["Cloro 1L", "limpieza", "litro", "Bodega A", 5, 2, 10, "CL-01"]],
        )
        r_imp = tec.post(
            "/api/mantenimiento/insumos/importar/",
            {"archivo": archivo},
            format="multipart",
        )
        self.assertEqual(r_imp.status_code, 200)
        self.assertEqual(r_imp.data, {"nuevos": 1, "actualizados": 0})
        concepto = Concepto.objects.get(numero="CL-01")
        self.assertFalse(concepto.activo)
        self.assertTrue(concepto.se_compra)
        insumo = Insumo.objects.get(producto=concepto)
        self.assertEqual(insumo.deseado, Decimal("10.00"))
        self.assertEqual(Movimiento.objects.filter(insumo=insumo).count(), 1)

        # Reimportar actualiza sin duplicar movimiento inicial.
        archivo2 = _xlsx(
            "Insumos",
            cols,
            [["Cloro 1L", "limpieza", "litro", "Bodega B", 99, 3, 2, "CL-01"]],
        )
        r_upd = tec.post(
            "/api/mantenimiento/insumos/importar/",
            {"archivo": archivo2},
            format="multipart",
        )
        self.assertEqual(r_upd.data, {"nuevos": 0, "actualizados": 1})
        insumo.refresh_from_db()
        self.assertEqual(insumo.almacen, "Bodega B")
        self.assertEqual(insumo.deseado, Decimal("3.00"))
        self.assertEqual(Movimiento.objects.filter(insumo=insumo).count(), 1)

        malo = _xlsx(
            "Insumos",
            cols,
            [
                ["Foco", "desconocido", "pza", "Bodega", 1, 1, 1, ""],
                ["Cable", "mantenimiento", "m", "Bodega", -2, 0, 0, ""],
            ],
        )
        r_err = tec.post(
            "/api/mantenimiento/insumos/importar/",
            {"archivo": malo},
            format="multipart",
        )
        self.assertEqual(r_err.status_code, 400)
        self.assertIn("Fila 2", str(r_err.data))
        self.assertIn("Fila 3", str(r_err.data))
