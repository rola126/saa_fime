"""Pruebas de buscador universal, expediente 360°, arranque y cuentas docentes."""

import io
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo, Evento
from compras.models import Orden
from constancias.models import (
    Alumno,
    Empleado,
    GrupoPermisos,
    Permisos,
    TipoDocumento,
)
from constancias.services import emitir_documento
from mantenimiento.models import Equipo, Solicitud
from pagos.models import Ficha, Tercero
from pagos.services import fin_de


class BusquedaExpedienteTest(TestCase):
    """Reglas de acceso y filtrado en buscar, expediente, arranque y docentes."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.docente = User.objects.create_user("doc", password="x")
        Permisos.objects.create(usuario=cls.docente, usa_mantenimiento=True)
        cls.vacio = User.objects.create_user("vacio", password="x")
        Permisos.objects.create(usuario=cls.vacio)
        cls.sec = User.objects.create_user("sec", password="x")
        Permisos.objects.create(
            usuario=cls.sec,
            usa_tramites=True,
            ve_todo=True,
            usa_pagos=True,
            usa_solicitudes=True,
        )
        cls.alumno = Alumno.objects.create(
            matricula="25059812",
            nombre="ANA PEÑA RUIZ",
            carrera="Ingeniería en Sistemas Computacionales",
            plan="A14",
            semestre="3",
            estado="activo",
        )
        cls.empleado = Empleado.objects.create(
            expediente="EMP001", nombre="Carlos López"
        )
        cls.tipo = TipoDocumento.objects.get(nombre="Constancia de Estudios")
        cls.doc = emitir_documento(
            usuario=cls.sec,
            tipo=cls.tipo,
            datos_alumno={
                "matricula": cls.alumno.matricula,
                "nombre": cls.alumno.nombre,
                "carrera": cls.alumno.carrera,
                "plan": cls.alumno.plan,
            },
            campos={"periodo": "x", "semestre": "3", "situacion": "regular"},
            estado_pago="pendiente",
        )
        cls.falla_propia = Solicitud.objects.create(
            titulo="Falla proyector aula 10",
            lugar="Aula 10",
            categoria=Solicitud.Categoria.ELECTRICO,
            reportada_por=cls.docente,
        )
        cls.falla_ajena = Solicitud.objects.create(
            titulo="Falla proyector aula 20",
            lugar="Aula 20",
            categoria=Solicitud.Categoria.ELECTRICO,
            reportada_por=cls.admin,
        )
        cls.equipo = Equipo.objects.create(
            nombre="Osciloscopio Proyector", lugar="Lab 1", numero="INV-100"
        )
        cls.proveedor = Tercero.objects.create(
            nombre="Proveedor Alfa", rfc="ALF010101AAA", es_proveedor=True
        )
        cls.orden = Orden.objects.create(proveedor=cls.proveedor, creada_por=cls.admin)
        cls.ficha = Ficha.objects.create(
            referencia="270125059812015",
            codigo="ABCDEFGHJKMN",
            alumno=cls.alumno,
            monto=Decimal("80.00"),
            creada_por=cls.admin,
            vence=fin_de(date(2027, 1, 31)),
        )

    def cliente(self, usuario):
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def encender(self, clave, activo=True):
        EstadoModulo.objects.update_or_create(clave=clave, defaults={"activo": activo})

    def test_buscar_corto_y_sin_permisos(self):
        self.assertEqual(
            self.cliente(self.admin).get("/api/buscar/?q=a").data["resultados"], []
        )
        self.assertEqual(
            self.cliente(self.vacio).get("/api/buscar/?q=ANA").data["resultados"], []
        )

    def test_buscar_docente_solo_ve_lo_suyo_de_mantenimiento(self):
        self.encender("pagos")
        self.encender("compras")
        res = self.cliente(self.docente).get("/api/buscar/?q=proyector").data
        grupos = {r["grupo"] for r in res["resultados"]}
        self.assertEqual(grupos, {"Mantenimiento", "Equipo"})
        titulos = [r["titulo"] for r in res["resultados"]]
        self.assertTrue(any(self.falla_propia.folio in t for t in titulos))
        self.assertFalse(any(self.falla_ajena.folio in t for t in titulos))

        por_folio = self.cliente(self.docente).get(
            f"/api/buscar/?q={self.falla_propia.folio}"
        )
        self.assertEqual(len(por_folio.data["resultados"]), 1)

    def test_buscar_respeta_modulos_encendidos_y_folios_oc(self):
        self.encender("pagos", activo=False)
        self.encender("compras", activo=False)
        admin = self.cliente(self.admin)
        sin_pagos = admin.get("/api/buscar/?q=25059812").data["resultados"]
        self.assertNotIn("Fichas de pago", {r["grupo"] for r in sin_pagos})
        sin_oc = admin.get(f"/api/buscar/?q={self.orden.folio}").data["resultados"]
        self.assertEqual(sin_oc, [])

        self.encender("pagos", activo=True)
        self.encender("compras", activo=True)
        con_pagos = admin.get("/api/buscar/?q=25059812").data["resultados"]
        self.assertIn("Alumnos", {r["grupo"] for r in con_pagos})
        self.assertIn("Documentos", {r["grupo"] for r in con_pagos})
        self.assertIn("Fichas de pago", {r["grupo"] for r in con_pagos})
        con_oc = admin.get(f"/api/buscar/?q={self.orden.folio}").data["resultados"]
        self.assertIn("Compras", {r["grupo"] for r in con_oc})

    def test_expediente_permisos_secciones_y_bitacora(self):
        self.encender("pagos", activo=False)
        self.encender("solicitudes", activo=False)
        self.encender("laboratorios", activo=False)
        url = f"/api/expediente/{self.alumno.matricula}/"
        self.assertEqual(self.cliente(self.vacio).get(url).status_code, 403)
        self.assertEqual(self.cliente(self.docente).get(url).status_code, 403)

        r = self.cliente(self.sec).get(url)
        self.assertEqual(r.status_code, 200)
        self.assertIn("documentos", r.data)
        self.assertNotIn("pagos", r.data)
        self.assertNotIn("solicitudes", r.data)
        self.assertTrue(
            Evento.objects.filter(
                accion="Vio el expediente de un alumno",
                objeto=self.alumno.matricula,
            ).exists()
        )

        self.encender("pagos", activo=True)
        r2 = self.cliente(self.sec).get(url)
        self.assertIn("pagos", r2.data)
        self.assertEqual(r2.data["alumno"]["matricula"], self.alumno.matricula)

    def test_arranque_solo_admin_y_evalua_ocho_pasos(self):
        self.assertEqual(
            self.cliente(self.sec).get("/api/gestion/arranque/").status_code, 403
        )
        r = self.cliente(self.admin).get("/api/gestion/arranque/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["total"], 8)
        self.assertEqual(len(r.data["pasos"]), 8)
        pasos = {p["clave"]: p["hecho"] for p in r.data["pasos"]}
        self.assertTrue(pasos["usuarios"])

    def test_cuentas_docentes_idempotente_y_solo_admin(self):
        url = "/api/gestion/empleados/cuentas-docentes/"
        self.assertEqual(
            self.cliente(self.sec).post(url, {}, format="json").status_code, 403
        )
        r1 = self.cliente(self.admin).post(url, {}, format="json")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(len(r1.data["creadas"]), 1)
        self.assertEqual(r1.data["ya_existian"], 0)
        creada = r1.data["creadas"][0]
        self.assertGreaterEqual(len(creada["password"]), 12)
        usuario = User.objects.get(username=self.empleado.expediente)
        self.assertTrue(usuario.check_password(creada["password"]))
        self.assertFalse(usuario.is_staff)
        docentes = GrupoPermisos.objects.get(nombre="Docentes")
        self.assertEqual(list(usuario.permisos.grupos.all()), [docentes])

        r2 = self.cliente(self.admin).post(url, {}, format="json")
        self.assertEqual(r2.data["creadas"], [])
        self.assertEqual(r2.data["ya_existian"], 1)
