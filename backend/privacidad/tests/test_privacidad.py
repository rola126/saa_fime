"""El aviso de privacidad y las peticiones sobre datos personales."""

import io
from datetime import date

import openpyxl
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient

from acceso.models import Evento
from constancias.models import Permisos
from constancias.periodos import habiles_despues
from pagos.models import Adeudo, Concepto
from privacidad.models import Aviso, Enterado, Peticion
from solicitudes.tests.test_solicitudes import PORTAL, Base

RUTA = "/api/privacidad/"
MIS_DATOS = f"{RUTA}mis-datos/"
PETICIONES = f"{RUTA}peticiones/"


class PrivacidadTest(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.enlace = User.objects.create_user("enlace", password="x")
        Permisos.objects.create(usuario=cls.enlace, usa_privacidad=True)

    def setUp(self):
        super().setUp()
        self.encender("privacidad")
        self.encender("pagos")

    def publicar(self, texto="Usamos tu nombre.", usuario=None, **otros):
        return self.cliente(usuario or self.admin).post(
            f"{RUTA}avisos/", {"texto": texto, **otros}, format="json"
        )

    def poner(self, quien, ruta, /, **datos):
        return quien.post(ruta, datos, format="json")

    def test_el_aviso_lo_publica_el_administrador_y_lo_lee_cualquiera(self):
        publico = APIClient()
        self.assertEqual(publico.get(f"{RUTA}aviso/").data, {"aviso": None})
        self.assertEqual(self.publicar(usuario=self.enlace).status_code, 403)
        for malo in ("http://x.mx", "javascript:alert(1)"):
            self.assertEqual(self.publicar(enlace=malo).status_code, 400)
        r = self.publicar(enlace="https://www.uadec.mx/aviso-de-privacidad/")
        self.assertEqual(r.status_code, 201)
        self.publicar("Versión dos.")
        # la de antes se conserva: es la que leyó quien ya la había leído
        self.assertEqual(Aviso.objects.count(), 2)
        aviso = publico.get(f"{RUTA}aviso/").data["aviso"]
        self.assertEqual(set(aviso), {"texto", "enlace", "publicado"})
        self.assertEqual(aviso["texto"], "Versión dos.")
        self.encender("privacidad", activo=False)
        self.assertEqual(publico.get(f"{RUTA}aviso/").data, {"aviso": None})

    def test_el_alumno_lo_lee_una_vez_por_version_y_queda_la_prueba(self):
        ana = self.dentro()
        self.assertIsNone(ana.get(PORTAL).data["privacidad"]["aviso"])
        for version in ("Uno.", "Dos."):
            self.publicar(version)
            suyo = ana.get(PORTAL).data["privacidad"]["aviso"]
            self.assertEqual(suyo["texto"], version)
            for _ in range(2):
                r = ana.post(f"{MIS_DATOS}enterado/")
                self.assertIsNone(r.data["privacidad"]["aviso"])
        self.assertEqual(Enterado.objects.filter(alumno=self.ana).count(), 2)
        # a otro le sigue faltando
        luis = self.dentro(self.luis)
        self.assertEqual(luis.get(PORTAL).data["privacidad"]["aviso"]["texto"], "Dos.")
        r = self.cliente(self.enlace).get(f"{RUTA}avisos/")
        self.assertEqual(r.data["enterados"], 1)

    def test_quien_no_tiene_cuenta_queda_enterado_con_su_ficha(self):
        concepto = Concepto.objects.create(
            clave=1, nombre="Curso", precio=500, para=["externo"]
        )
        r = self.poner(
            self.cliente(self.sec), "/api/pagos/fichas/", tipo="externo",
            cliente="EMPRESA FICTICIA",
            renglones=[{"concepto": concepto.pk, "cantidad": 1}],
        )  # fmt: skip
        self.assertEqual(r.status_code, 201, r.data)
        revision = f"/api/pagos/avisos/{r.data['codigo']}/revision/"
        self.poner(APIClient(), revision, objecion="Otro monto")
        self.assertFalse(Enterado.objects.exists())  # todavía no hay aviso
        self.publicar()
        for _ in range(2):
            r = self.poner(APIClient(), revision, objecion="Otro monto")
            self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(
            Enterado.objects.get().ficha.tercero.nombre, "EMPRESA FICTICIA"
        )

    def test_el_alumno_pide_y_lee_lo_que_se_le_contesta(self):
        ana, enlace = self.dentro(), self.cliente(self.enlace)
        pide = {"derecho": "rectificacion", "detalle": "Mi segundo apellido es Ruiz."}
        r = self.poner(ana, MIS_DATOS, **pide)
        self.assertEqual(r.status_code, 200, r.data)
        suya = r.data["privacidad"]["peticiones"][0]
        self.assertEqual((suya["derecho"], suya["resultado"]), ("Corregir un dato", ""))
        self.assertEqual(
            suya["limite"], habiles_despues(timezone.localdate(), 20).isoformat()
        )
        # la misma no se repite mientras no se conteste; otra sí
        self.assertEqual(self.poner(ana, MIS_DATOS, **pide).status_code, 400)
        self.assertEqual(
            self.poner(ana, MIS_DATOS, derecho="cancelacion", detalle="x").status_code,
            200,
        )
        self.assertEqual(
            self.dentro(self.luis).get(PORTAL).data["privacidad"]["peticiones"], []
        )

        self.assertEqual(enlace.get(PETICIONES).data["count"], 2)
        ruta = f"{PETICIONES}{suya['id']}/"
        self.assertEqual(self.poner(enlace, f"{ruta}atender/").status_code, 400)
        contesta = {"resultado": "hecha", "respuesta": "Ya quedó corregido."}
        r = self.poner(enlace, f"{ruta}atender/", **contesta)
        self.assertEqual((r.status_code, r.data["atendida_por"]), (200, "enlace"))
        # una sola vez: la respuesta que ya leyó no cambia
        self.assertEqual(
            self.poner(enlace, f"{ruta}atender/", **contesta).status_code, 400
        )
        suya = ana.get(PORTAL).data["privacidad"]["peticiones"][1]
        self.assertEqual(
            (suya["resultado"], suya["respuesta"]), ("Se hizo", "Ya quedó corregido.")
        )
        self.assertNotIn("atendida_por", suya)
        self.assertEqual(self.poner(ana, MIS_DATOS, **pide).status_code, 200)
        lista = enlace.get(PETICIONES, {"estado": "atendidas", "q": "ana ruiz"}).data
        self.assertEqual([p["folio"] for p in lista["results"]], [suya["folio"]])

    def test_en_persona_la_anota_quien_atiende(self):
        enlace = self.cliente(self.enlace)
        pide = {"derecho": "acceso", "detalle": "Todo", "contacto": "866 000 0000"}
        self.assertIn("nombre", self.poner(enlace, PETICIONES, **pide).data)
        r = self.poner(enlace, PETICIONES, **pide, matricula="99999999")
        self.assertIn("matricula", r.data)
        r = self.poner(enlace, PETICIONES, **pide, matricula="25059812")
        self.assertEqual((r.status_code, r.data["nombre"]), (201, "ANA PEÑA RUIZ"))
        self.assertEqual(r.data["registrada_por"], "enlace")
        # también la ve ella en su página
        self.assertEqual(
            len(self.dentro().get(PORTAL).data["privacidad"]["peticiones"]), 1
        )
        for _ in range(2):  # sin matrícula no se sabe si es la misma persona
            r = self.poner(enlace, PETICIONES, **pide, nombre="PERSONA DE FUERA")
            self.assertEqual((r.status_code, r.data["matricula"]), (201, ""))
        self.assertEqual(
            enlace.get(f"{PETICIONES}{r.data['id']}/excel/").status_code, 404
        )

    def test_todo_lo_que_hay_de_el_en_un_excel(self):
        cuota = Concepto.objects.create(clave=1, nombre="Cuota", precio=400)
        for alumno, detalle in ((self.ana, "de Ana"), (self.luis, "de Luis")):
            Adeudo.objects.create(
                alumno=alumno, concepto=cuota, semestre="2027-1", detalle=detalle,
                monto=400, cargado_por=self.admin,
            )  # fmt: skip
        ana = self.dentro()
        self.pedir(ana, motivo="=HYPERLINK()")
        self.poner(ana, MIS_DATOS, derecho="acceso", detalle="Todo")
        enlace = self.cliente(self.enlace)
        ruta = f"{PETICIONES}{Peticion.objects.get().pk}/excel/"
        self.assertEqual(self.cliente(self.sec).get(ruta).status_code, 403)
        for cliente, donde, accion in (
            (ana, f"{MIS_DATOS}excel/", "Descargó todos sus datos"),
            (enlace, ruta, "Descargó todos los datos de una persona"),
        ):
            r = cliente.get(donde)
            self.assertEqual(r.status_code, 200)
            libro = openpyxl.load_workbook(io.BytesIO(r.content))
            texto = str([list(h.values) for h in libro])
            for dato in ("ana@uadec.edu.mx", "de Ana", "=HYPERLINK()", "DP-"):
                self.assertIn(dato, texto)
            self.assertNotIn("de Luis", texto)
            self.assertNotIn(
                "f", {c.data_type for h in libro for fila in h for c in fila}
            )
            self.assertEqual(Evento.objects.first().accion, accion)
        self.assertEqual(Evento.objects.first().objeto, "25059812")

    def test_apagado_o_sin_entrar_no_hay_nada(self):
        for ruta in (PETICIONES, f"{RUTA}avisos/"):
            self.assertEqual(self.cliente(self.sec).get(ruta).status_code, 403)
            self.assertEqual(APIClient().get(ruta).status_code, 401)
        self.assertEqual(APIClient().get(f"{MIS_DATOS}excel/").status_code, 401)
        ana = self.dentro()
        self.encender("privacidad", activo=False)
        self.assertIsNone(ana.get(PORTAL).data["privacidad"])
        self.assertEqual(ana.get(f"{MIS_DATOS}excel/").status_code, 404)
        self.assertEqual(
            self.poner(ana, MIS_DATOS, derecho="acceso", detalle="x").status_code, 404
        )

    def test_los_dias_habiles_se_saltan_el_fin_de_semana(self):
        viernes = date(2027, 1, 8)
        self.assertEqual(habiles_despues(viernes, 1), date(2027, 1, 11))
        self.assertEqual(habiles_despues(viernes, 20), date(2027, 2, 5))
