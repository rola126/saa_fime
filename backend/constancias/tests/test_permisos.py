"""Permisos de cada secretaria: nace con todos y se le quitan."""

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

CLAVE = "Clave-de-prueba-2026"


class PermisosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        carrera = Carrera.objects.create(nombre="IMTC", siglas="IMTC")
        PlanEstudios.objects.create(carrera=carrera, clave="A34", duracion_semestres=9)
        cls.si = TipoDocumento.objects.create(nombre="Sí", cuerpo="{nombre}")
        cls.no = TipoDocumento.objects.create(nombre="No", cuerpo="{nombre}")
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        # creada fuera de la app: sin permisos anotados
        cls.otra = User.objects.create_user("otra", password="x")

    def cliente(self, usuario):
        cliente = APIClient()
        cliente.force_authenticate(usuario)
        return cliente

    def nueva(self, **extra):
        """La crea el administrador en la app."""
        datos = {"username": "sec", "password": CLAVE, **extra}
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

    def test_nace_con_todo_cancela_y_queda_quien_fue(self):
        self.emitir(self.otra, self.si)
        sec, datos = self.nueva()
        self.assertEqual(
            datos["permisos"],
            {
                "todos_los_documentos": True,
                "documentos": [],
                "puede_cancelar": True,
                "ve_todo": True,
                "ve_reportes": True,
                "empleados": False,
                "mantenimiento": False,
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

    def test_sin_permisos_anotados_solo_lo_minimo(self):
        permisos = self.cliente(self.otra).get("/api/auth/yo/").data["permisos"]
        self.assertEqual(
            permisos,
            {
                "emite": True,
                "cancela": False,
                "ve_reportes": False,
                "mantenimiento": False,
            },
        )
        # y un cambio que no toca los permisos no se los amplía
        self.cliente(self.admin).patch(
            f"/api/gestion/usuarios/{self.otra.pk}/",
            {"first_name": "Ana"},
            format="json",
        )
        self.assertFalse(Permisos.objects.filter(usuario=self.otra).exists())

    def test_el_administrador_no_lleva_permisos_y_al_dejar_de_serlo_nace_con_todo(self):
        sec, datos = self.nueva(es_admin=True)
        self.assertIsNone(datos["permisos"])
        self.assertFalse(Permisos.objects.filter(usuario=sec).exists())
        r = self.cliente(self.admin).patch(
            f"/api/gestion/usuarios/{sec.pk}/", {"es_admin": False}, format="json"
        )
        self.assertTrue(r.data["permisos"]["puede_cancelar"])
