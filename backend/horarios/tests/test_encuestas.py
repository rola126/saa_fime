"""La encuesta de las materias con costo: intrasemestrales e intersemestrales."""

from datetime import date, timedelta
from io import BytesIO, StringIO
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from constancias.models import Carrera, Permisos, PlanEstudios
from constancias.periodos import semestre_de, siguiente
from horarios.models import Clase, Encuesta, Grupo, Materia, Respuesta
from pagos.models import Concepto
from privacidad import expediente
from solicitudes.tests.test_solicitudes import Base

RUTA = "/api/horarios/encuesta/"


class EncuestaTest(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.escolar = User.objects.create_user("escolar", password="x")
        Permisos.objects.create(
            usuario=cls.escolar, usa_horarios=True, arma_horarios=True
        )
        cls.plan = PlanEstudios.objects.get(clave="P1")
        otra = Carrera.objects.create(nombre="OTRA INVENTADA", siglas="OTR")
        cls.otro = PlanEstudios.objects.create(
            carrera=otra, clave="P2", duracion_semestres=9
        )
        cls.bea = type(cls.ana).objects.create(
            matricula="25059814", nombre="BEA SOLIS", carrera=otra.nombre, plan="P2",
            semestre=3, estado="activo",
        )  # fmt: skip
        igual = uuid4()
        cls.fisica = cls.materia(cls.plan, "F1", "Física", equivalencia=igual)
        cls.fisica_otr = cls.materia(cls.otro, "F9", "Física", equivalencia=igual)
        cls.quimica = cls.materia(cls.plan, "Q1", "Química")
        cls.dibujo = cls.materia(cls.plan, "D1", "Dibujo")
        cls.precio = Concepto.objects.create(
            clave=70, nombre="Materia intrasemestral", precio=800
        )

    @staticmethod
    def materia(plan, clave, nombre, **mas):
        return Materia.objects.create(
            plan=plan, clave=clave, nombre=nombre, semestre=1, horas_teoria=3, **mas
        )

    def setUp(self):
        super().setUp()
        self.encender("horarios")
        self.hoy = timezone.localdate()
        self.periodo = siguiente(semestre_de(self.hoy))
        if self.periodo.endswith("-2"):
            self.periodo = siguiente(self.periodo)
        self.arma = self.cliente(self.escolar)

    def abrir(self, tipo="intrasemestral", **mas):
        datos = {
            "periodo": self.periodo, "tipo": tipo,
            "hasta": str(self.hoy + timedelta(days=5)), "concepto": self.precio.pk,
        }  # fmt: skip
        return self.arma.post(RUTA, {**datos, **mas}, format="json")

    def ver(self, tipo="intrasemestral"):
        r = self.arma.get(RUTA, {"periodo": self.periodo, "tipo": tipo})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def cuantos(self, tipo="intrasemestral"):
        return {m["nombre"]: m["alumnos"] for m in self.ver(tipo)["materias"]}

    def contestar(self, cliente, *materias, encuesta=None):
        encuesta = encuesta or Encuesta.objects.get().pk
        materias = [getattr(m, "pk", m) for m in materias]
        return self.mandar(cliente, "encuesta", encuesta=encuesta, materias=materias)

    def llevar(self, materia):
        """Se abre un grupo que la lleva."""
        grupo, _ = Grupo.objects.get_or_create(
            periodo=self.periodo, plan=materia.plan, semestre=1, nombre="A"
        )
        Clase.objects.create(grupo=grupo, materia=materia)

    def test_el_alumno_ve_las_de_su_plan_que_no_se_abrieron_y_cuanto_cuestan(self):
        ana = self.dentro()
        self.assertEqual(ana.get("/api/portal/").data["encuestas"], [])
        self.llevar(self.dibujo)
        r = self.abrir()
        self.assertEqual(r.status_code, 200, r.data)
        (suya,) = ana.get("/api/portal/").data["encuestas"]
        self.assertEqual([m["nombre"] for m in suya["materias"]], ["Física", "Química"])
        self.assertEqual((suya["abierta"], suya["precio"]), (True, 800))
        self.assertIn("Materias intrasemestrales, enero – junio", suya["titulo"])
        # Si otra carrera abrió la equivalente, ya la puede llevar ahí.
        self.llevar(self.fisica_otr)
        (suya,) = ana.get("/api/portal/").data["encuestas"]
        self.assertEqual([m["nombre"] for m in suya["materias"]], ["Química"])

    def test_contesta_cambia_de_opinion_y_las_equivalentes_se_suman(self):
        self.abrir()
        ana, bea = self.dentro(), self.dentro(self.bea)
        r = self.contestar(ana, self.fisica, self.quimica)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(
            set(r.data["encuestas"][0]["marcadas"]), {self.fisica.pk, self.quimica.pk}
        )
        antes = Respuesta.objects.get(materia=self.fisica).fecha
        self.contestar(bea, self.fisica_otr)
        self.assertEqual(self.cuantos(), {"Física": 2, "Química": 1, "Dibujo": 0})
        self.assertEqual(self.ver()["encuesta"]["contestaron"], 2)
        self.contestar(ana, self.fisica)
        self.assertEqual(self.cuantos(), {"Física": 2, "Química": 0, "Dibujo": 0})
        self.assertEqual(Respuesta.objects.get(materia=self.fisica).fecha, antes)
        fila = self.ver()["materias"][0]
        self.assertEqual(len(fila["planes"]), 2)
        r = self.arma.get(
            f"{RUTA}alumnos/",
            {"periodo": self.periodo, "tipo": "intrasemestral", "materia": fila["id"]},
        )
        self.assertEqual(
            [a["matricula"] for a in r.data], [self.ana.matricula, self.bea.matricula]
        )
        # Quien ya no es alumno no cuenta, ni contesta.
        type(self.bea).objects.filter(pk=self.bea.pk).update(estado="baja")
        self.assertEqual(self.cuantos()["Física"], 1)
        self.assertEqual(self.contestar(bea, self.fisica_otr).status_code, 404)
        self.assertEqual(bea.get("/api/portal/").data["encuestas"], [])

    def test_no_acepta_lo_que_no_le_toca(self):
        self.abrir()
        self.llevar(self.dibujo)
        ana = self.dentro()
        for mala in (self.dibujo, self.fisica_otr, 99999, 10**30):
            r = self.contestar(ana, self.quimica, mala)
            self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(self.contestar(ana, encuesta=10**30).status_code, 404)
        self.assertFalse(Respuesta.objects.exists())
        self.encender("horarios", activo=False)
        self.assertEqual(self.contestar(ana, self.quimica).status_code, 404)
        self.assertEqual(ana.get("/api/portal/").data["encuestas"], [])

    def test_sin_su_carrera_anotada_lo_sabe(self):
        self.abrir()
        type(self.ana).objects.filter(pk=self.ana.pk).update(plan="")
        (suya,) = self.dentro().get("/api/portal/").data["encuestas"]
        self.assertEqual((suya["abierta"], suya["materias"]), (True, []))

    def test_cerrada_solo_dice_las_que_se_abren_y_se_acaba_con_el_semestre(self):
        self.abrir()
        ana, bea = self.dentro(), self.dentro(self.bea)
        self.contestar(ana, self.quimica)
        r = self.abrir(hasta=str(self.hoy - timedelta(days=1)))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(ana.get("/api/portal/").data["encuestas"], [])
        r = self.contestar(ana, self.fisica)
        self.assertEqual(r.data["detail"], "Esta encuesta ya se cerró.")
        abre = {
            "periodo": self.periodo, "tipo": "intrasemestral",
            "materia": self.fisica.pk, "se_abre": True,
        }  # fmt: skip
        r = self.arma.post(f"{RUTA}se-abre/", abre, format="json")
        self.assertTrue(
            next(m for m in r.data["materias"] if m["nombre"] == "Física")["se_abre"]
        )
        self.llevar(self.fisica)  # al hacerle su grupo se sigue anunciando
        for cliente in (ana, bea):  # también a los de la equivalente
            (suya,) = cliente.get("/api/portal/").data["encuestas"]
            self.assertEqual(suya["abierta"], False)
            self.assertEqual([m["nombre"] for m in suya["materias"]], ["Física"])
        anio = int(self.periodo[:4])
        with patch("horarios.encuestas.timezone.localdate") as dia:
            dia.return_value = date(anio, 7, 31)
            self.assertEqual(len(ana.get("/api/portal/").data["encuestas"]), 1)
            dia.return_value = date(anio, 8, 1)
            self.assertEqual(ana.get("/api/portal/").data["encuestas"], [])
        self.arma.post(f"{RUTA}se-abre/", {**abre, "se_abre": False}, format="json")
        self.assertEqual(ana.get("/api/portal/").data["encuestas"], [])

    def test_en_las_intersemestrales_van_todas_y_sirven_para_invierno(self):
        self.llevar(self.dibujo)
        self.assertEqual(self.abrir("intersemestral", concepto=None).status_code, 200)
        self.assertEqual(
            set(self.cuantos("intersemestral")), {"Física", "Química", "Dibujo"}
        )
        (suya,) = self.dentro().get("/api/portal/").data["encuestas"]
        anio = self.periodo[:4]
        self.assertEqual(
            (suya["titulo"], suya["precio"]),
            (f"Materias intersemestrales, verano {anio}", None),
        )
        r = self.abrir("intersemestral", periodo=f"{anio}-2")
        self.assertEqual(
            r.data["encuesta"]["nombre"], f"Materias intersemestrales, invierno {anio}"
        )

    def test_no_abre_una_que_ya_paso_ni_con_un_concepto_que_no_es_de_alumnos(self):
        r = self.abrir(hasta=str(self.hoy - timedelta(days=1)))
        self.assertEqual(r.data, {"hasta": ["Ese día ya pasó."]})
        r = self.abrir(periodo="2020-1")
        self.assertEqual(r.data, {"periodo": ["Ese semestre ya terminó."]})
        externo = Concepto.objects.create(
            clave=71, nombre="Renta", precio=5, para=["externo"]
        )
        self.assertIn("concepto", self.abrir(concepto=externo.pk).data)
        self.assertFalse(Encuesta.objects.exists())

    def test_solo_quien_arma_horarios_la_abre_y_un_docente_no_la_ve(self):
        permisos = Permisos.objects.get(usuario=self.sec)
        permisos.usa_horarios = True
        permisos.save()
        self.arma, arma = self.cliente(self.sec), self.arma
        cual = {"periodo": self.periodo, "tipo": "intrasemestral"}
        self.assertEqual(self.arma.get(RUTA, cual).status_code, 403)
        permisos.ve_horarios = True
        permisos.save()
        self.assertEqual(self.arma.get(RUTA, cual).status_code, 200)
        self.assertEqual(self.abrir().status_code, 403)
        self.arma = arma
        self.assertEqual(self.abrir().status_code, 200)
        self.assertEqual(APIClient().get(RUTA, cual).status_code, 401)

    def test_esta_en_todo_lo_suyo_y_se_vacia_con_los_alumnos(self):
        self.abrir()
        self.contestar(self.dentro(), self.quimica)
        r = self.arma.delete(f"/api/horarios/materias/{self.quimica.pk}/")
        self.assertIn("la eligió un alumno", str(r.data))
        excel = expediente.en_excel(self.ana)
        hoja = load_workbook(BytesIO(excel.content))["Materias que llevaría"]
        self.assertEqual(hoja["C2"].value, "Q1 Química")
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertFalse(Encuesta.objects.exists() or Respuesta.objects.exists())
