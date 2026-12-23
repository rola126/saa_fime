"""Empleados: el machote se descarga, se llena y se carga."""

import io
from datetime import date

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from constancias.models import Empleado

RUTA = "/api/gestion/empleados/"
INGRESO = date(2010, 8, 16)


class EmpleadosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec = User.objects.create_user("sec", password="x")

    def cliente(self, usuario=None):
        cliente = APIClient()
        cliente.force_authenticate(usuario or self.admin)
        return cliente

    def lleno(self, *filas):
        """El machote descargado, con esas filas escritas."""
        r = self.cliente().get(f"{RUTA}machote/")
        self.assertEqual(r.status_code, 200)
        libro = openpyxl.load_workbook(io.BytesIO(r.content))
        for fila in filas:
            libro.active.append(fila)
        salida = io.BytesIO()
        libro.save(salida)
        return SimpleUploadedFile("machote.xlsx", salida.getvalue())

    def subir(self, *filas):
        return self.cliente().post(f"{RUTA}importar/", {"archivo": self.lleno(*filas)})

    def test_el_machote_trae_las_columnas_y_el_expediente_como_texto(self):
        hoja = openpyxl.load_workbook(self.lleno()).active
        self.assertEqual(
            [c.value for c in hoja[1]],
            [
                "Expediente",
                "Nombre",
                "Fecha de ingreso",
                "Fecha de inicio de relación laboral",
                "Puesto",
            ],
        )
        self.assertEqual(hoja.column_dimensions["A"].number_format, "@")

    def test_cargar_agrega_actualiza_y_no_borra_con_celdas_vacias(self):
        r = self.subir(
            ["00123", "ana lópez", INGRESO, "01/09/2011", "Maestra"],
            [456, "Luis Paz", None, None, ""],
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data, {"nuevos": 2, "actualizados": 0, "sin_cambios": 0})
        ana = Empleado.objects.get(expediente="00123")
        self.assertEqual(
            (ana.nombre, ana.fecha_ingreso, ana.fecha_relacion_laboral, ana.puesto),
            ("ANA LÓPEZ", INGRESO, date(2011, 9, 1), "Maestra"),
        )
        r = self.subir(
            ["00123", "Ana López", None, None, "Coordinadora"],
            [456, "Luis Paz", None, None, ""],
        )
        self.assertEqual(r.data, {"nuevos": 0, "actualizados": 1, "sin_cambios": 1})
        ana.refresh_from_db()
        self.assertEqual((ana.puesto, ana.fecha_ingreso), ("Coordinadora", INGRESO))
        r = self.cliente().get(f"{RUTA}?q=lopez")
        self.assertEqual([e["expediente"] for e in r.data["results"]], ["00123"])

    def test_con_una_fila_mal_no_se_carga_ninguna_y_dice_cual(self):
        r = self.subir(
            ["1", "Bien", INGRESO, None, "x"],
            ["1", "", "ayer", None, "x"],
        )
        self.assertEqual(r.status_code, 400)
        problema = str(r.data["archivo"][0])
        for trozo in ("Fila 3", "repetido", "nombre", "Fecha de ingreso"):
            self.assertIn(trozo, problema)
        self.assertEqual(Empleado.objects.count(), 0)

    def test_un_archivo_que_no_es_el_machote_se_rechaza(self):
        for malo in (b"hola", b""):
            r = self.cliente().post(
                f"{RUTA}importar/", {"archivo": SimpleUploadedFile("x.xlsx", malo)}
            )
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.cliente().post(f"{RUTA}importar/", {}).status_code, 400)

    def test_solo_el_administrador_entra(self):
        for metodo, ruta in (("get", ""), ("get", "machote/"), ("post", "importar/")):
            r = getattr(self.cliente(self.sec), metodo)(f"{RUTA}{ruta}")
            self.assertEqual(r.status_code, 403, ruta)
