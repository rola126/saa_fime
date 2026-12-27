"""Pruebas del módulo de laboratorios, devoluciones, no adeudo, vaciar y ARCO."""

import io
from datetime import date, timedelta
from types import SimpleNamespace

import openpyxl
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from constancias.models import Alumno, Documento, Empleado, Permisos, TipoDocumento
from constancias.serializers import EmitirSerializer
from laboratorios.models import Material, Prestamo
from laboratorios.services import adeudos_de_material, disponibles_de
from mantenimiento.models import Equipo, Solicitud
from privacidad.expediente import en_excel
from solicitudes.services import pedir


class LaboratoriosTest(TestCase):
    """Catálogo prestable, préstamos, fallas automáticas y bloqueo de no adeudo."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.op = User.objects.create_user("op", password="x")
        Permisos.objects.create(usuario=cls.op, usa_laboratorios=True)
        cls.jefe = User.objects.create_user("jefe", password="x")
        Permisos.objects.create(
            usuario=cls.jefe, usa_laboratorios=True, maneja_laboratorios=True
        )
        cls.alumno = Alumno.objects.create(
            matricula="25059812",
            nombre="ANA PEÑA RUIZ",
            carrera="Ingeniería en Sistemas Computacionales",
            plan="A14",
            estado="egresado",
        )
        cls.empleado = Empleado.objects.create(
            expediente="EMP10", nombre="Docente Prueba"
        )
        cls.tipo_no_adeudo = TipoDocumento.objects.get(nombre="Constancia de No Adeudo")
        cls.material = Material.objects.create(
            nombre="Multímetro Fluke",
            taller="Electrónica",
            codigo="LAB-01",
            total=2,
        )

    def setUp(self):
        EstadoModulo.objects.update_or_create(
            clave="laboratorios", defaults={"activo": True}
        )
        EstadoModulo.objects.update_or_create(
            clave="mantenimiento", defaults={"activo": True}
        )

    def cliente(self, usuario):
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def test_modulo_apagado_y_permisos_con_jwt(self):
        EstadoModulo.objects.update_or_create(
            clave="laboratorios", defaults={"activo": False}
        )
        self.assertEqual(
            self.cliente(self.jefe).get("/api/laboratorios/prestamos/").status_code,
            403,
        )
        EstadoModulo.objects.update_or_create(
            clave="laboratorios", defaults={"activo": True}
        )
        self.assertEqual(
            self.cliente(self.op).get("/api/laboratorios/material/").status_code, 200
        )
        r_post = self.cliente(self.op).post(
            "/api/laboratorios/material/",
            {"nombre": "Pinzas", "taller": "Eléctrico", "total": 1},
            format="json",
        )
        self.assertEqual(r_post.status_code, 403)
        r_ok = self.cliente(self.jefe).post(
            "/api/laboratorios/material/",
            {"nombre": "Pinzas", "taller": "Eléctrico", "total": 1},
            format="json",
        )
        self.assertEqual(r_ok.status_code, 201)

    def test_prestamo_disponibilidad_dano_falla_y_resolucion(self):
        op = self.cliente(self.op)
        jefe = self.cliente(self.jefe)
        limite = str(timezone.localdate() + timedelta(days=3))

        # No deja prestar más que lo disponible.
        exceso = op.post(
            "/api/laboratorios/prestamos/",
            {
                "material": self.material.pk,
                "cantidad": 3,
                "tipo_persona": "alumno",
                "clave": self.alumno.matricula,
                "fecha_limite": limite,
            },
            format="json",
        )
        self.assertEqual(exceso.status_code, 400)

        # Presta 2 piezas (1 alumno, 1 empleado).
        p1 = op.post(
            "/api/laboratorios/prestamos/",
            {
                "material": self.material.pk,
                "cantidad": 1,
                "tipo_persona": "alumno",
                "clave": self.alumno.matricula,
                "fecha_limite": limite,
            },
            format="json",
        )
        self.assertEqual(p1.status_code, 201)
        p2 = op.post(
            "/api/laboratorios/prestamos/",
            {
                "material": self.material.pk,
                "cantidad": 1,
                "tipo_persona": "empleado",
                "clave": self.empleado.expediente,
                "fecha_limite": limite,
            },
            format="json",
        )
        self.assertEqual(p2.status_code, 201)
        sin_stock = op.post(
            "/api/laboratorios/prestamos/",
            {
                "material": self.material.pk,
                "cantidad": 1,
                "tipo_persona": "alumno",
                "clave": self.alumno.matricula,
                "fecha_limite": limite,
            },
            format="json",
        )
        self.assertEqual(sin_stock.status_code, 400)

        # Devolver dañado con reportar_falla abre una falla en Mantenimiento.
        antes_fallas = Solicitud.objects.count()
        dev = op.post(
            f"/api/laboratorios/prestamos/{p1.data['id']}/devolver/",
            {"estado": "danado", "nota": "Pantalla rota", "reportar_falla": True},
            format="json",
        )
        self.assertEqual(dev.status_code, 200)
        self.assertEqual(dev.data["estado"], "danado")
        self.assertEqual(Solicitud.objects.count(), antes_fallas + 1)
        self.assertIn(
            "Multímetro Fluke",
            Solicitud.objects.order_by("-id").first().titulo,
        )

        # Solo quien administra resuelve incidencias.
        self.assertEqual(
            op.post(
                f"/api/laboratorios/prestamos/{p1.data['id']}/resolver/",
                {"nota": "Repuesto"},
                format="json",
            ).status_code,
            403,
        )
        res = jefe.post(
            f"/api/laboratorios/prestamos/{p1.data['id']}/resolver/",
            {"nota": "Pagó reposición"},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["estado"], "resuelto")

        # El préstamo del empleado vuelve normal.
        dev2 = op.post(
            f"/api/laboratorios/prestamos/{p2.data['id']}/devolver/",
            {"estado": "devuelto", "nota": ""},
            format="json",
        )
        self.assertEqual(dev2.status_code, 200)
        self.assertEqual(dev2.data["estado"], "devuelto")

    def test_bloquea_constancia_no_adeudo_y_respeta_modulo_apagado(self):
        prestamo = Prestamo.objects.create(
            material=self.material,
            cantidad=1,
            alumno=self.alumno,
            fecha_limite=date(2027, 1, 31),
            prestado_por=self.op,
        )
        EstadoModulo.objects.update_or_create(clave="pagos", defaults={"activo": True})
        self.tipo_no_adeudo.activo = True
        self.tipo_no_adeudo.save(update_fields=["activo"])
        datos = {
            "tipo": self.tipo_no_adeudo.pk,
            "alumno": {
                "matricula": self.alumno.matricula,
                "nombre": self.alumno.nombre,
                "carrera": self.alumno.carrera,
                "plan": self.alumno.plan,
            },
            "campos": {},
            "estado_pago": "pendiente",
            "cuenta_revisada": True,
        }
        ctx = {"request": SimpleNamespace(user=self.admin)}
        ser = EmitirSerializer(data=datos, context=ctx)
        self.assertFalse(ser.is_valid())
        self.assertIn("laboratorio", str(ser.errors).lower())

        with self.assertRaises(Exception) as exc:
            pedir(self.alumno, self.tipo_no_adeudo, {})
        self.assertIn("laboratorio", str(exc.exception).lower())

        # Apagado no bloquea.
        EstadoModulo.objects.update_or_create(
            clave="laboratorios", defaults={"activo": False}
        )
        ser_off = EmitirSerializer(data=datos, context=ctx)
        self.assertTrue(ser_off.is_valid(), ser_off.errors)

        # Encendido y devuelto tampoco bloquea.
        EstadoModulo.objects.update_or_create(
            clave="laboratorios", defaults={"activo": True}
        )
        prestamo.estado = Prestamo.Estado.DEVUELTO
        prestamo.save(update_fields=["estado"])
        ser_ok = EmitirSerializer(data=datos, context=ctx)
        self.assertTrue(ser_ok.is_valid(), ser_ok.errors)

    def test_vaciar_documentos_y_excel_arco_incluyen_prestamos(self):
        Prestamo.objects.create(
            material=self.material,
            cantidad=1,
            alumno=self.alumno,
            fecha_limite=date(2027, 1, 31),
            prestado_por=self.op,
            notas="Práctica 1",
        )
        respuesta = en_excel(self.alumno)
        wb = openpyxl.load_workbook(io.BytesIO(respuesta.content))
        self.assertIn("Laboratorios", wb.sheetnames)
        filas = list(wb["Laboratorios"].values)
        self.assertTrue(any("Multímetro Fluke" in str(f) for f in filas))

        call_command("vaciar_documentos", "--confirmar", stdout=io.StringIO())
        self.assertEqual(Prestamo.objects.count(), 0)
        self.assertEqual(Alumno.objects.count(), 0)
        self.assertEqual(Documento.objects.count(), 0)

    def prestar(self, *, cliente=None, **datos):
        return (cliente or self.cliente(self.op)).post(
            "/api/laboratorios/prestamos/",
            {
                "material": self.material.pk,
                "cantidad": 1,
                "clave": self.alumno.matricula,
                "fecha_limite": str(timezone.localdate()),
                **datos,
            },
            format="json",
        )

    def test_si_regresa_una_parte_lo_demas_se_sigue_debiendo(self):
        cables = Material.objects.create(nombre="Cables", taller="Redes", total=10)
        uno = self.prestar(material=cables.pk, cantidad=5).data
        hace = timezone.now() - timedelta(days=3)
        Prestamo.objects.filter(pk=uno["id"]).update(fecha_prestamo=hace)
        op, ruta = self.cliente(self.op), f"/api/laboratorios/prestamos/{uno['id']}/"

        def devolver(**datos):
            return op.post(f"{ruta}devolver/", datos, format="json")

        self.assertEqual(devolver(estado="devuelto", cantidad=6).status_code, 400)
        self.assertEqual(devolver(estado="devuelto", cantidad=3).data["cantidad"], 3)
        roto = devolver(estado="danado", cantidad=1, nota="Punta rota")
        self.assertEqual(roto.data["estado"], "danado")
        self.assertEqual(
            sorted(
                Prestamo.objects.values_list("estado", "cantidad", "fecha_prestamo")
            ),
            [("danado", 1, hace), ("devuelto", 3, hace), ("prestado", 1, hace)],
        )
        # Regresaron tres: siguen fuera el que trae y el roto, que él todavía debe.
        self.assertEqual(disponibles_de(cables), 8)
        self.assertEqual(len(adeudos_de_material(self.alumno)), 2)
        self.assertEqual(devolver(estado="devuelto").data["cantidad"], 1)
        self.assertEqual(devolver(estado="devuelto").status_code, 400)

    def test_para_prestar_sale_todo_lo_que_hay_y_solo_lo_que_hay(self):
        Material.objects.bulk_create(
            Material(nombre=f"Pinza {i:02}", taller="Mecánica") for i in range(30)
        )
        Material.objects.create(nombre="Vieja", taller="Mecánica", activo=False)
        self.prestar(cantidad=2)
        r = self.cliente(self.op).get("/api/laboratorios/material/para-prestar/")
        self.assertEqual({m["nombre"][:5] for m in r.data}, {"Pinza"})
        self.assertEqual(len(r.data), 30)

    def test_la_fecha_y_la_cantidad_tienen_que_tener_sentido(self):
        hoy = timezone.localdate()
        for dia in (hoy - timedelta(days=1), hoy + timedelta(days=367)):
            r = self.prestar(fecha_limite=str(dia))
            self.assertIn("fecha_limite", r.data)
        self.assertEqual(self.prestar(cantidad=2).status_code, 201)
        ruta = f"/api/laboratorios/material/{self.material.pk}/"
        jefe = self.cliente(self.jefe)
        self.assertIn("total", jefe.patch(ruta, {"total": 1}, format="json").data)
        self.assertEqual(jefe.patch(ruta, {"total": 2}, format="json").status_code, 200)

    def test_un_mismo_taller_no_sale_dos_veces(self):
        Equipo.objects.create(nombre="Torno", lugar="Máquinas y herramientas")
        jefe = self.cliente(self.jefe)
        for escrito, queda in (
            ("ELECTRÓNICA", "Electrónica"),
            ("máquinas  y herramientas", "Máquinas y herramientas"),
        ):
            datos = {"nombre": "Otro", "taller": escrito, "total": 1}
            r = jefe.post("/api/laboratorios/material/", datos, format="json")
            self.assertEqual(r.data["taller"], queda)
