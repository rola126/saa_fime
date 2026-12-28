"""Permisos de cada secretaria: puede lo que se le da, y nada más."""

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from constancias.models import (
    Carrera,
    Documento,
    Permisos,
    PlanEstudios,
    TipoDocumento,
)
from constancias.tests import personal

CLAVE = "Clave-de-prueba-2026"
SECRETARIA = {
    "usa_tramites": True,
    "todos_los_documentos": True,
    "puede_cancelar": True,
    "ve_todo": True,
    "ve_reportes": True,
}


class PermisosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        carrera = Carrera.objects.create(nombre="IMTC", siglas="IMTC")
        PlanEstudios.objects.create(carrera=carrera, clave="A34", duracion_semestres=9)
        cls.si = TipoDocumento.objects.create(nombre="Sí", cuerpo="{nombre}")
        cls.no = TipoDocumento.objects.create(nombre="No", cuerpo="{nombre}")
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.otra = personal("otra", password="x")

    def cliente(self, usuario):
        cliente = APIClient()
        cliente.force_authenticate(usuario)
        return cliente

    def nueva(self, **extra):
        """La crea el administrador en la app."""
        datos = {
            "username": "sec",
            "password": CLAVE,
            "permisos": SECRETARIA,
            **extra,
        }
        r = self.cliente(self.admin).post(
            "/api/gestion/usuarios/", datos, format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)
        return User.objects.get(username="sec"), r.data

    def quitar(self, usuario, **permisos):
        r = self.cliente(self.admin).patch(
            f"/api/gestion/usuarios/{usuario.pk}/",
            {"permisos": permisos},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["permisos"]

    def emitir(self, usuario, tipo):
        cuerpo = {
            "alumno": {
                "matricula": "1234567",
                "nombre": "juan perez",
                "carrera": "IMTC",
                "plan": "A34",
            },
            "tipo": tipo.pk,
            "campos": {},
            "estado_pago": "pagado",
            "recibo": "R-1",
        }
        return self.cliente(usuario).post("/api/documentos/", cuerpo, format="json")

    def test_lo_que_se_le_da_lo_hace_y_queda_quien_cancelo(self):
        self.emitir(self.otra, self.si)
        sec, datos = self.nueva()
        self.assertEqual(
            datos["permisos"],
            {
                **SECRETARIA,
                "documentos": [],
                "usa_mantenimiento": False,
                "usa_pagos": False,
                "usa_solicitudes": False,
                "usa_compras": False,
                "usa_horarios": False,
                "usa_privacidad": False,
                "registra_pagos": False,
                "empleados": False,
                "configura_tramites": False,
                "lleva_alumnos": False,
                "mantenimiento": False,
                "confirma_pagos": False,
                "concilia_pagos": False,
                "carga_adeudos": False,
                "pone_plazo": False,
                "pone_precios": False,
                "ve_cuentas": False,
                "maneja_compras": False,
                "autoriza_compras": False,
                "usa_docentes": False,
                "ve_docentes": False,
                "coordina_docentes": False,
                "arma_horarios": False,
                "lleva_asistencia": False,
                "usa_laboratorios": False,
                "maneja_laboratorios": False,
                "usa_comunicacion": False,
                "publica_comunicacion": False,
                "usa_capacitacion": False,
                "maneja_capacitacion": False,
                "usa_atencion": False,
                "atiende_atencion": False,
                "usa_tablero": False,
                "usa_extracurriculares": False,
                "coordina_extracurriculares": False,
                "libera_extracurriculares": False,
                "usa_oficios": False,
                "maneja_oficios": False,
                "usa_reservas": False,
                "maneja_reservas": False,
                "usa_evidencias": False,
                "ve_evidencias": False,
                "usa_contabilidad": False,
                "maneja_contabilidad": False,
                "autoriza_contabilidad": False,
                "usa_badges": False,
                "maneja_badges": False,
                "usa_cursos": False,
                "maneja_cursos": False,
                "quitados": [],
                "documentos_quitados": [],
            },
        )
        cliente = self.cliente(sec)
        self.assertEqual(cliente.get("/api/documentos/").data["count"], 1)
        self.assertEqual(cliente.get("/api/reportes/resumen/").data["total"], 1)
        ruta = f"/api/documentos/{Documento.objects.get().codigo}/"
        # ver lo de otra persona no permite cambiarle el pago
        r = cliente.patch(ruta, {"estado_pago": "beca"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = cliente.post(f"{ruta}cancelar/", {"motivo": "error"}, format="json")
        self.assertEqual((r.status_code, r.data["cancelado_por"]), (200, "sec"))

    def test_caja_registra_el_pago_de_lo_que_emiten_otros_y_nada_mas(self):
        folio = self.emitir(self.otra, self.si).data["codigo"]
        sec, _ = self.nueva(permisos={"usa_tramites": True, "registra_pagos": True})
        caja, ruta = self.cliente(sec), f"/api/documentos/{folio}/"
        self.assertTrue(caja.get("/api/auth/yo/").data["permisos"]["registra_pagos"])
        self.assertEqual(caja.get("/api/documentos/").data["count"], 1)
        r = caja.patch(ruta, {"recibo": "R-2"}, format="json")
        self.assertEqual((r.status_code, r.data["recibo"]), (200, "R-2"))
        # ni emite, ni cancela
        self.assertEqual(self.emitir(sec, self.si).status_code, 400)
        r = caja.post(f"{ruta}cancelar/", {"motivo": "x"}, format="json")
        self.assertEqual(r.status_code, 403)
        # al quitárselo deja de ver y de registrar
        self.quitar(sec, registra_pagos=False)
        r = caja.patch(ruta, {"recibo": "R-3"}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_lo_que_se_le_quita_ya_no_lo_hace(self):
        self.emitir(self.otra, self.si)
        sec, _ = self.nueva()
        quedan = self.quitar(
            sec,
            todos_los_documentos=False,
            documentos=[self.si.pk],
            puede_cancelar=False,
            ve_todo=False,
        )
        self.assertEqual(quedan["documentos"], [self.si.pk])
        self.assertTrue(quedan["ve_reportes"])  # lo que no se mandó no cambia
        cliente = self.cliente(sec)
        r = self.emitir(sec, self.no)
        self.assertEqual(r.status_code, 400)
        self.assertIn("permite", str(r.data["general"]))
        self.assertEqual(self.emitir(sec, self.si).status_code, 201)
        tipos = cliente.get("/api/tipos/").data
        self.assertEqual(
            {t["nombre"]: t["puede_emitir"] for t in tipos}, {"Sí": True, "No": False}
        )
        # solo lo suyo, también en los reportes
        self.assertEqual(cliente.get("/api/documentos/").data["count"], 1)
        self.assertEqual(cliente.get("/api/reportes/resumen/").data["total"], 1)
        propio = Documento.objects.get(emitido_por=sec)
        r = cliente.post(
            f"/api/documentos/{propio.codigo}/cancelar/", {"motivo": "x"}, format="json"
        )
        self.assertEqual(r.status_code, 403)
        self.quitar(sec, ve_reportes=False)
        self.assertEqual(cliente.get("/api/reportes/resumen/").status_code, 403)

    def test_editar_otra_cosa_no_toca_sus_permisos(self):
        antes = Permisos.objects.values().get(usuario=self.otra)
        self.cliente(self.admin).patch(
            f"/api/gestion/usuarios/{self.otra.pk}/",
            {"first_name": "Ana"},
            format="json",
        )
        self.assertEqual(Permisos.objects.values().get(usuario=self.otra), antes)

    def test_el_administrador_no_lleva_permisos(self):
        sec, datos = self.nueva(es_admin=True)
        self.assertIsNone(datos["permisos"])
        self.assertFalse(Permisos.objects.filter(usuario=sec).exists())
