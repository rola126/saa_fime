"""Pruebas del Tablero de la dirección y su informe ejecutivo en PDF."""

import io
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from acceso.modulos import MODULOS
from atencion.models import Caso
from capacitacion.models import RegistroCapacitacion
from constancias.models import Alumno, Empleado, Permisos
from laboratorios.models import Material, Prestamo
from mantenimiento.models import Avance, Rutina, Solicitud
from pagos.models import Deposito, Pago
from pagos.tests.test_pagos import BaseDePagos
from tablero.services import resumen_ejecutivo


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

    def test_un_dia_que_no_ha_llegado_no_da_un_periodo_al_reves(self):
        EstadoModulo.objects.update_or_create(
            clave="tablero", defaults={"activo": True}
        )
        ruta = "/api/tablero/resumen/?desde=2099-05-10"
        r = self._staff(self.director).get(ruta)
        self.assertEqual((r.data["desde"], r.data["hasta"]), ("2099-05-10",) * 2)


class NumerosDelTableroTest(BaseDePagos):
    """Lo que ve Dirección es lo mismo que dicen los demás módulos."""

    def setUp(self):
        super().setUp()
        for m in MODULOS:
            EstadoModulo.objects.update_or_create(
                clave=m.clave, defaults={"activo": True}
            )
        self.hoy = timezone.localdate()

    def secciones(self, desde=None, hasta=None):
        return resumen_ejecutivo(desde or self.hoy, hasta or self.hoy)["secciones"]

    def test_lo_cobrado_es_lo_del_corte_de_caja(self):
        """Lo conciliado va por el día del banco, no por el que dijo el alumno."""
        enero, febrero = date(2026, 1, 31), date(2026, 2, 2)
        for matricula, folio in (("25059812", "R-1"), ("25059813", "R-2")):
            ficha = self.ficha(matricula=matricula)
            self.confirmar(ficha, clave=folio)
        en_banco, solo_validado = Pago.objects.order_by("pk")
        Pago.objects.update(fecha=enero)
        Deposito.objects.create(
            fecha=febrero, monto=Decimal(80), descripcion="SPEI", orden=1,
            pago=en_banco, subido_por=self.conta,
        )  # fmt: skip
        de_enero = self.secciones(date(2026, 1, 1), enero)["pagos"]
        self.assertEqual(de_enero["cobrado_validado"], "80.00")
        self.assertEqual(de_enero["conciliado"], "0.00")
        de_febrero = self.secciones(date(2026, 2, 1), date(2026, 2, 28))["pagos"]
        self.assertEqual(de_febrero["cobrado_validado"], "80.00")
        self.assertEqual(de_febrero["conciliado"], "80.00")
        # Los 28 días de antes alcanzan a enero: ahí está lo que solo se validó.
        self.assertEqual(de_febrero["cobrado_anterior"], "80.00")
        solo_validado.refresh_from_db()
        ruta = "/api/pagos/corte/?desde=2026-02-01&hasta=2026-02-28"
        corte = self.cliente(self.caja).get(ruta).data
        self.assertEqual(corte["conciliado"]["total"], de_febrero["conciliado"])

    def test_las_rutinas_cuentan_por_veces_y_no_por_lugar(self):
        """Un lugar con una sola rutina no pesa lo mismo que uno con muchas."""
        for lugar, bien, mal in (("Taller", 0, 1), ("Salones", 9, 0)):
            for i in range(bien + mal):
                rutina = Rutina.objects.create(
                    titulo=f"R{i}", lugar=lugar, categoria="limpieza", puntos="Piso",
                    cada=7, toca=self.hoy + timedelta(days=7),
                )  # fmt: skip
                tocaba = self.hoy - timedelta(days=0 if i < bien else 3)
                while tocaba.weekday() > 4:  # noqa: PLR2004
                    tocaba -= timedelta(days=1)
                rutina.revisiones.create(
                    tocaba=self.hoy if i < bien else tocaba, usuario=self.sec
                )
        pct = self.secciones()["mantenimiento"]["cumplimiento_tpm_pct"]
        self.assertEqual(pct, 90)

    def test_cada_modulo_pone_lo_suyo_y_el_informe_sale_con_todo(self):
        falla = Solicitud.objects.create(
            titulo="Fuga", lugar="Taller", categoria="plomeria", reportada_por=self.sec
        )
        Avance.objects.create(
            solicitud=falla, estado="terminada", costo=Decimal(150), usuario=self.sec
        )
        material = Material.objects.create(nombre="Pinza", taller="Taller")
        Prestamo.objects.create(
            material=material, alumno=self.alumno, prestado_por=self.sec,
            fecha_limite=self.hoy - timedelta(days=1),
        )  # fmt: skip
        Caso.objects.create(
            alumno=self.alumno, asunto="Beca", mensaje="?", limite=self.hoy
        )
        RegistroCapacitacion.objects.create(
            empleado=Empleado.objects.create(expediente="E1", nombre="Luis"),
            nombre="Soldadura", horas=20, fecha=self.hoy, registrado_por=self.sec,
        )  # fmt: skip
        sec = self.secciones()
        self.assertEqual(sec["mantenimiento"]["terminadas"], 1)
        self.assertEqual(sec["mantenimiento"]["gastado_periodo"], "150.00")
        self.assertEqual(sec["laboratorios"]["vencidos"], 1)
        self.assertEqual(sec["atencion"]["recibidos"], 1)
        self.assertEqual(sec["capacitacion"]["horas_periodo"], 20)
        r = self.cliente(self.admin).get("/api/tablero/informe.pdf")
        self.assertEqual((r.status_code, r.content[:5]), (200, b"%PDF-"))
        self.assertEqual(Alumno.objects.count(), 2)
