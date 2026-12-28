"""La carta descriptiva y la planeación por hora de cada docente."""

import io
import uuid
from datetime import timedelta
from io import StringIO

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone

from constancias.models import Empleado, Permisos
from constancias.periodos import semestre_de
from horarios.models import (
    Armado,
    Clase,
    Grupo,
    HoraPlaneada,
    Materia,
    Planeacion,
    PlazoDePlaneacion,
)
from horarios.planeaciones import CAMPOS

from .test_horarios import DOCENTES, _Base

PERIODO = semestre_de(timezone.localdate())
TODO = dict.fromkeys(CAMPOS, "Algo")
CARTA = {
    "objetivo": "Derivar funciones",
    "metodologia": "Problemas",
    "recursos": "Stewart",
    "evaluacion": [
        {"que": "Exámenes", "porciento": 60},
        {"que": "Tareas", "porciento": 40},
    ],
}


class PlaneacionesTest(_Base):
    def setUp(self):
        self.calculo = self.materia("A1", nombre="Cálculo")
        self.abierto("A", "B", periodo=PERIODO)
        Clase.objects.update(docente=self.ana)
        self.cuenta = self._docente(self.ana)
        self.otra = self._docente(self.beto)
        self.pedir()

    @staticmethod
    def _docente(empleado: Empleado) -> User:
        cuenta = User.objects.create_user(empleado.expediente, password="x")
        Permisos.objects.create(usuario=cuenta, usa_docentes=True)
        return cuenta

    def pedir(self, dias=5, semanas=1, periodo=PERIODO, usuario=None):
        hasta = str(timezone.localdate() + timedelta(days=dias))
        datos = {"periodo": periodo, "hasta": hasta, "semanas": semanas}
        return self.poner("planeaciones/", usuario, **datos)

    def empezar(self, usuario=None, **datos):
        datos = {"periodo": PERIODO, "materia": self.calculo.pk, **datos}
        return self.poner("mio/planeaciones/", usuario or self.cuenta, **datos)

    def suya(self) -> str:
        return f"{DOCENTES}planeaciones/{self.empezar().data['id']}/"

    def mio(self, usuario=None, **datos):
        ruta = f"{DOCENTES}mio/planeaciones/"
        return self.cliente(usuario or self.cuenta).get(ruta, datos).data

    def planear(self, ruta, *numeros, **campos):
        cliente = self.cliente(self.cuenta)
        for n in numeros:
            datos = {"numero": n, **(campos or TODO)}
            r = cliente.post(f"{ruta}hora/", datos, format="json")
        return r

    def test_es_una_por_materia_y_queda_completa_con_su_carta_y_todas_sus_horas(self):
        # Se le quita y se le vuelve a dar el A: en la base queda después del B.
        for docente in (None, self.ana):
            Clase.objects.filter(grupo__nombre="A").update(docente=docente)
        [materia] = self.mio()["materias"]  # la da en dos grupos, y es una
        self.assertEqual(materia["grupos"], ["IMTC 1.º A", "IMTC 1.º B"])
        self.assertEqual((materia["planeacion"], materia["hechas"]), (None, 0))
        self.assertEqual(materia["total"], self.calculo.horas)  # de una semana
        self.assertEqual(self.mio()["faltan"], 1)
        ruta = self.suya()
        self.assertEqual(self.suya(), ruta)  # no empieza otra
        cliente = self.cliente(self.cuenta)
        r = cliente.patch(ruta, CARTA, format="json")
        self.assertEqual((r.data["carta"], r.data["completa"]), (True, False))
        r = self.planear(ruta, *range(1, self.calculo.horas + 1))
        self.assertEqual((r.data["completa"], self.mio()["faltan"]), (True, 0))

    def test_una_hora_a_medias_se_guarda_y_no_cuenta_como_hecha(self):
        ruta = self.suya()
        r = self.planear(ruta, 1, tema="Límites")
        self.assertEqual((r.status_code, r.data["hechas"]), (200, 0))
        self.assertEqual(r.data["horas"][0]["tema"], "Límites")
        self.assertEqual(self.mio()["materias"][0]["hechas"], 0)
        self.assertEqual(self.planear(ruta, 1).data["hechas"], 1)
        self.assertEqual(self.mio()["materias"][0]["hechas"], 1)
        r = self.planear(ruta, 1, **dict.fromkeys(CAMPOS, " "))
        self.assertEqual(r.data["horas"], [])
        de_mas = self.planear(ruta, self.calculo.horas + 1)
        self.assertEqual((de_mas.status_code, "numero" in de_mas.data), (400, True))

    def test_la_evaluacion_suma_cien(self):
        ruta = self.suya()
        cliente = self.cliente(self.cuenta)
        for suma, codigo, carta in (
            (90, 200, False),
            (100, 200, True),
            (101, 400, None),
        ):
            criterios = [
                {"que": "Exámenes", "porciento": 60},
                {"que": "Tareas", "porciento": suma - 60},
            ]
            r = cliente.patch(ruta, {**CARTA, "evaluacion": criterios}, format="json")
            self.assertEqual((r.status_code, r.data.get("carta")), (codigo, carta))

    def test_la_escribe_solo_su_docente_y_la_ve_quien_ve_los_horarios(self):
        ruta = self.suya()
        for quien, ve in (
            (self.cuenta, 200),
            (self.mira, 200),
            (self.escolar, 200),
            (self.otra, 404),
        ):
            cliente = self.cliente(quien)
            for cual in ("", "pdf/", "machote/"):
                self.assertEqual(cliente.get(ruta + cual).status_code, ve)
            escribe = 200 if quien == self.cuenta else 404
            for r in (
                cliente.patch(ruta, {"objetivo": "Otro"}, format="json"),
                cliente.post(f"{ruta}hora/", {"numero": 1, **TODO}, format="json"),
            ):
                self.assertEqual(r.status_code, escribe)
        self.assertEqual(self.empezar(self.otra).status_code, 400)  # no la da
        self.assertEqual(self.empezar(self.mira).status_code, 404)  # no es docente
        self.assertEqual(self.mio(self.mira), {"id": None})

    def test_las_pide_quien_arma_y_dice_como_va_cada_quien(self):
        self.assertEqual(self.pedir(usuario=self.mira).status_code, 403)
        self.assertEqual(self.pedir(usuario=self.cuenta).status_code, 403)
        ruta = f"{DOCENTES}planeaciones/?periodo={PERIODO}"
        self.assertEqual(self.cliente(self.cuenta).get(ruta).status_code, 403)
        self.pedir(dias=-1)
        self.assertEqual(PlazoDePlaneacion.objects.count(), 1)
        datos = self.cliente(self.mira).get(ruta).data
        [ana] = datos["docentes"]
        self.assertEqual((ana["nombre"], ana["faltan"]), ("ANA PRUEBA", 1))
        self.assertTrue(ana["atrasada"])
        # Al dejar de pedirlas ya no le falta nada, y lo escrito se queda.
        self.suya()
        self.assertEqual(self.cliente().delete(ruta).status_code, 204)
        self.assertEqual((self.mio()["faltan"], self.mio()["atrasada"]), (0, False))
        self.assertTrue(Planeacion.objects.exists())

    def test_la_equivalente_de_otra_carrera_es_la_misma_planeacion(self):
        suya = self.materia("B1", nombre="Cálculo", plan=self.otro)
        juntas = [suya.pk, self.calculo.pk]
        Materia.objects.filter(pk__in=juntas).update(equivalencia=uuid.uuid4())
        grupo = Grupo.objects.create(
            periodo=PERIODO, plan=self.otro, semestre=1, nombre="A"
        )
        grupo.clases.create(materia=suya, docente=self.ana)
        una, otra = (self.empezar(materia=m).data["id"] for m in juntas)
        self.assertEqual(una, otra)
        [materia] = self.mio()["materias"]
        self.assertEqual(len(materia["grupos"]), 3)
        ruta = f"{DOCENTES}planeaciones/{una}/"
        self.assertEqual(len(self.cliente(self.cuenta).get(ruta).data["programas"]), 2)

    def test_si_ya_no_la_da_se_conserva_y_no_le_falta(self):
        self.suya()
        Clase.objects.update(docente=self.beto)
        self.assertEqual((self.mio()["periodo"], self.mio()["faltan"]), (PERIODO, 0))
        self.assertEqual(self.mio()["materias"][0]["grupos"], [])
        self.assertEqual(self.mio(self.otra)["faltan"], 1)

    def test_lo_que_eligio_el_sistema_no_se_pide_hasta_publicarlo(self):
        Clase.objects.update(docente_automatico=True)
        self.assertEqual((self.mio()["materias"], self.mio()["faltan"]), ([], 0))
        Armado.objects.create(periodo=PERIODO, publicado=timezone.now())
        self.assertEqual(self.mio()["faltan"], 1)

    def test_al_entrar_sale_el_semestre_en_que_le_falta(self):
        self.abierto("A", periodo="2099-1")
        Clase.objects.update(docente=self.ana)
        self.pedir(periodo="2099-1")
        self.assertEqual(self.mio()["periodo"], PERIODO)
        self.cliente().delete(f"{DOCENTES}planeaciones/?periodo={PERIODO}")
        self.assertEqual(self.mio()["periodo"], "2099-1")
        self.assertEqual(self.mio(periodo=PERIODO)["periodo"], PERIODO)

    def importar(self, ruta, libro):
        salida = io.BytesIO()
        libro.save(salida)
        archivo = SimpleUploadedFile("p.xlsx", salida.getvalue())
        cliente = self.cliente(self.cuenta)
        return cliente.post(f"{ruta}importar/", {"archivo": archivo})

    def test_se_llena_en_excel_y_trae_lo_que_ya_se_escribio(self):
        ruta = self.suya()
        self.planear(ruta, 1, **{**TODO, "tema": "=SUMA(A1)"})
        r = self.cliente(self.cuenta).get(f"{ruta}machote/")
        libro = openpyxl.load_workbook(io.BytesIO(r.content))
        hoja = libro.active
        self.assertEqual(hoja.max_row, self.calculo.horas + 1)
        self.assertEqual((hoja["C2"].value, hoja["C2"].data_type), ("=SUMA(A1)", "s"))
        for columna in range(3, 8):
            hoja.cell(row=3, column=columna, value="Del Excel")
        self.assertEqual(self.importar(ruta, libro).data, {"horas": 2})
        horas = HoraPlaneada.objects.values_list("numero", "tema")
        self.assertEqual(list(horas), [(1, "=SUMA(A1)"), (2, "Del Excel")])
        # Si algo está mal no se carga nada.
        hoja["C2"] = "Cambio"
        hoja["B3"] = 99
        r = self.importar(ruta, libro)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Fila 3: la hora va de 1 a", r.data["archivo"][0])
        self.assertFalse(HoraPlaneada.objects.filter(tema="Cambio").exists())

    def test_su_pdf_sale_aunque_este_a_medias_o_muy_larga(self):
        ruta = self.suya()
        cliente = self.cliente(self.cuenta)
        self.assertEqual(cliente.get(f"{ruta}pdf/").content[:5], b"%PDF-")
        larga = dict.fromkeys(CAMPOS, "<b>\n" * 250)
        self.assertEqual(self.planear(ruta, 1, 2, **larga).status_code, 200)
        self.assertEqual(cliente.get(f"{ruta}pdf/").content[:5], b"%PDF-")

    def test_vaciar_lo_emitido_tambien_quita_las_planeaciones(self):
        self.planear(self.suya(), 1)
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertFalse(Planeacion.objects.exists())
        self.assertFalse(PlazoDePlaneacion.objects.exists())
        self.assertTrue(Materia.objects.exists())
