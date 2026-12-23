"""Perfiles: qué emite, qué ve y qué puede hacer cada quien."""

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from constancias.models import (
    Carrera,
    Documento,
    Perfil,
    PlanEstudios,
    TipoDocumento,
)


class PerfilesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        carrera = Carrera.objects.create(nombre="IMTC", siglas="IMTC")
        PlanEstudios.objects.create(carrera=carrera, clave="A34", duracion_semestres=9)
        cls.si = TipoDocumento.objects.create(nombre="Sí", cuerpo="{nombre}")
        cls.no = TipoDocumento.objects.create(nombre="No", cuerpo="{nombre}")
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec = User.objects.create_user("sec", password="x")
        cls.jefa = User.objects.create_user("jefa", password="x")

    def cliente(self, usuario):
        cliente = APIClient()
        cliente.force_authenticate(usuario)
        return cliente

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

    def asignar(self, usuario, **datos):
        """El administrador crea un perfil y se lo pone al usuario."""
        admin = self.cliente(self.admin)
        r = admin.post("/api/gestion/perfiles/", datos, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        ruta = f"/api/gestion/usuarios/{usuario.pk}/"
        r2 = admin.patch(ruta, {"perfil": r.data["id"]}, format="json")
        self.assertEqual(r2.data["perfil"], r.data["id"], r2.data)
        return r.data["id"]

    def test_emite_solo_los_documentos_de_su_perfil(self):
        self.asignar(self.sec, nombre="Ventanilla", documentos=[self.si.pk])
        self.assertEqual(self.emitir(self.sec, self.si).status_code, 201)
        r = self.emitir(self.sec, self.no)
        self.assertEqual(r.status_code, 400)
        self.assertIn("perfil", str(r.data["general"]))
        tipos = self.cliente(self.sec).get("/api/tipos/").data
        self.assertEqual(
            {t["nombre"]: t["puede_emitir"] for t in tipos}, {"Sí": True, "No": False}
        )

    def test_sin_permisos_ve_solo_lo_suyo_y_no_cancela_ni_ve_reportes(self):
        self.emitir(self.jefa, self.si)
        doc = Documento.objects.get()
        sec = self.cliente(self.sec)  # sin perfil asignado: el de Secretaria
        self.assertEqual(sec.get("/api/documentos/").data["count"], 0)
        self.assertEqual(sec.get("/api/reportes/resumen/").status_code, 403)
        self.emitir(self.sec, self.si)
        propio = Documento.objects.get(emitido_por=self.sec)
        r = sec.post(f"/api/documentos/{propio.folio or propio.codigo}/cancelar/",
                     {"motivo": "x"}, format="json")  # fmt: skip
        self.assertEqual(r.status_code, 403)
        permisos = sec.get("/api/auth/yo/").data["permisos"]
        self.assertEqual(
            permisos, {"emite": True, "cancela": False, "ve_reportes": False}
        )
        self.assertIsNotNone(doc)

    def test_con_permisos_ve_todo_cancela_y_queda_quien_fue(self):
        self.emitir(self.sec, self.si)
        self.asignar(
            self.jefa,
            nombre="Jefatura",
            ve_todo=True,
            puede_cancelar=True,
            ve_reportes=True,
        )
        jefa = self.cliente(self.jefa)
        self.assertEqual(jefa.get("/api/documentos/").data["count"], 1)
        self.assertEqual(jefa.get("/api/reportes/resumen/").data["total"], 1)
        ruta = f"/api/documentos/{Documento.objects.get().codigo}/"
        # ver lo de otra persona no permite cambiarle el pago
        r = jefa.patch(ruta, {"estado_pago": "beca"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = jefa.post(f"{ruta}cancelar/", {"motivo": "error"}, format="json")
        self.assertEqual((r.status_code, r.data["cancelado_por"]), (200, "jefa"))

    def test_reportes_sin_ver_todo_solo_cuentan_lo_propio(self):
        self.emitir(self.jefa, self.si)
        self.asignar(self.sec, nombre="Conteo", ve_reportes=True)
        r = self.cliente(self.sec).get("/api/reportes/resumen/")
        self.assertEqual(r.data["total"], 0)

    def test_los_de_arranque_y_lo_que_no_se_borra(self):
        admin = self.cliente(self.admin)
        perfiles = {p["nombre"]: p for p in admin.get("/api/gestion/perfiles/").data}
        self.assertTrue(perfiles["Secretaria"]["predeterminado"])
        self.assertTrue(perfiles["Directivo"]["puede_cancelar"])
        ruta = "/api/gestion/perfiles/{}/"
        r = admin.delete(ruta.format(perfiles["Secretaria"]["id"]))
        self.assertEqual(r.status_code, 400)
        usado = self.asignar(self.sec, nombre="Usado")
        self.assertEqual(admin.delete(ruta.format(usado)).status_code, 400)
        admin.patch(
            f"/api/gestion/usuarios/{self.sec.pk}/", {"es_admin": True}, format="json"
        )
        self.assertEqual(admin.delete(ruta.format(usado)).status_code, 204)
        self.assertEqual(Perfil.objects.count(), 2)
        r = self.cliente(self.jefa).get("/api/gestion/perfiles/")
        self.assertEqual(r.status_code, 403)
