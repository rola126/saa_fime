import io
from datetime import date

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from constancias.models import Carrera, Empleado, Permisos, PlanEstudios
from horarios.models import Clase, Grupo, Materia, semestre_de, siguiente, texto_de

RUTA = "/api/horarios/"
TITULOS = ["Clave de materia", "Nombre de la materia", "HT", "HP", "Semestre"]
PERIODO = "2027-1"


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.escolar = User.objects.create_user("escolar", password="x")
        cls.mira = User.objects.create_user("mira", password="x")
        Permisos.objects.create(
            usuario=cls.escolar, usa_horarios=True, arma_horarios=True
        )
        Permisos.objects.create(usuario=cls.mira, usa_horarios=True)
        carrera = Carrera.objects.create(nombre="Mecatrónica", siglas="IMTC")
        otra = Carrera.objects.create(nombre="Sistemas", siglas="ISC")
        cls.plan = PlanEstudios.objects.create(
            carrera=carrera, clave="A34", duracion_semestres=9
        )
        cls.otro = PlanEstudios.objects.create(
            carrera=otra, clave="966", duracion_semestres=9
        )
        cls.ana = Empleado.objects.create(expediente="1", nombre="ANA PRUEBA")
        cls.beto = Empleado.objects.create(expediente="2", nombre="BETO PRUEBA")

    def cliente(self, usuario=None):
        cliente = APIClient()
        cliente.force_authenticate(usuario or self.escolar)
        return cliente

    def materia(self, clave, semestre=1, ht=3, hp=2, plan=None, **extra):
        return Materia.objects.create(
            plan=plan or self.plan,
            clave=clave,
            nombre=extra.get("nombre", f"Materia {clave}"),
            semestre=semestre,
            horas_teoria=ht,
            horas_practica=hp,
        )

    def poner(self, ruta, usuario=None, **datos):
        return self.cliente(usuario).post(RUTA + ruta, datos, format="json")

    def abrir(self, nombre="A", semestre=1, plan=None, periodo=PERIODO):
        datos = {"plan": (plan or self.plan).pk, "semestre": semestre}
        return self.poner("grupos/", nombre=nombre, periodo=periodo, **datos)


class MateriasTest(_Base):
    def subir(self, filas, plan=None):
        libro = openpyxl.Workbook()
        for fila in filas:
            libro.active.append(fila)
        salida = io.BytesIO()
        libro.save(salida)
        archivo = SimpleUploadedFile("plan.xlsx", salida.getvalue())
        datos = {"plan": (plan or self.plan).pk, "archivo": archivo}
        return self.cliente().post(f"{RUTA}materias/importar/", datos)

    def lista(self, plan=None):
        plan = plan or self.plan
        return self.cliente().get(f"{RUTA}materias/?plan={plan.pk}").data

    def test_sube_el_formato_de_la_facultad_y_volver_a_subirlo_actualiza(self):
        formato = [
            ["FORMATO DE PLAN DE ESTUDIOS"],
            [],
            ["Clave de la carrera", "A34"],
            ["Nombre de la carrera", "Ingeniería Mecatrónica"],
            ["Materias del plan de estudios"],
            [*TITULOS, "Horas totales", "Observaciones"],
            ["a34101", "Matemáticas", 3, 2, 1, 5, "Ejemplo"],
            [None, None, None, None, None, 0],  # vacío: su total no cuenta
            ["A34201", "Física", 4, None, 2, 4],
        ]
        r = self.subir(formato)
        self.assertEqual((r.status_code, r.data["nuevos"]), (200, 2), r.data)
        self.assertEqual(
            [(m["clave"], m["semestre"], m["horas"]) for m in self.lista()],
            [("A34101", 1, 5), ("A34201", 2, 4)],
        )
        formato[6][1] = "Matemáticas I"
        r = self.subir(formato)
        self.assertEqual(r.data, {"nuevos": 0, "actualizados": 1, "sin_cambios": 1})
        self.assertEqual(self.lista()[0]["nombre"], "Matemáticas I")
        self.assertEqual(self.lista(self.otro), [])

    def test_no_deja_subir_el_de_otro_plan(self):
        formato = [["Clave de la carrera", "A34"], TITULOS, ["X1", "Algo", 3, 0, 1]]
        r = self.subir(formato, self.otro)
        self.assertEqual(
            r.data["archivo"], ["El archivo es del plan A34 y elegiste el 966."]
        )
        self.assertFalse(Materia.objects.exists())

    def test_con_un_renglon_mal_no_carga_nada_y_dice_cual(self):
        r = self.subir(
            [
                TITULOS,
                ["A1", "Bien", 3, 2, 1],
                ["A1", "Repetida", 3, 2, 1],
                ["A2", "", 3, 2, 1],
                ["A3", "Sin horas", 0, None, 1],
                ["A4", "Horas mal", 3.5, 0, 1],
                ["A5", "Semestre mal", 3, 0, 10],
            ]
        )
        self.assertEqual(r.status_code, 400)
        filas = [e.split(":")[0] for e in r.data["archivo"]]
        self.assertEqual(filas, ["Fila 3", "Fila 4", "Fila 5", "Fila 6", "Fila 7"])
        self.assertFalse(Materia.objects.exists())
        r = self.subir([["Clave", "Materia"], ["A1", "Algo"]])
        self.assertIn("No encontré los títulos", r.data["archivo"][0])
        basura = SimpleUploadedFile("plan.xlsx", b"no es un excel")
        datos = {"plan": self.plan.pk, "archivo": basura}
        r = self.cliente().post(f"{RUTA}materias/importar/", datos)
        self.assertEqual((r.status_code, list(r.data)), (400, ["archivo"]))

    def test_el_machote_se_llena_y_se_sube(self):
        r = self.cliente(self.mira).get(f"{RUTA}materias/machote/")
        hoja = openpyxl.load_workbook(io.BytesIO(r.content)).active
        self.assertEqual([c.value for c in hoja[1]], TITULOS)

    def test_a_mano_clave_unica_en_su_plan_con_horas_y_semestre_del_plan(self):
        datos = {"plan": self.plan.pk, "clave": " a1 ", "nombre": "Uno"}
        horas = {"semestre": 1, "horas_teoria": 3, "horas_practica": 0}
        r = self.poner("materias/", **datos, **horas)
        self.assertEqual((r.status_code, r.data["clave"]), (201, "A1"), r.data)
        for campo, cambio in (
            ("clave", {}),
            ("semestre", {"clave": "A2", "semestre": 10}),
            ("horas_teoria", {"clave": "A2", "horas_teoria": 0}),
        ):
            with self.subTest(campo):
                r = self.poner("materias/", **{**datos, **horas, **cambio})
                self.assertEqual((r.status_code, list(r.data)), (400, [campo]))
        otro = {**datos, **horas, "plan": self.otro.pk}
        self.assertEqual(self.poner("materias/", **otro).status_code, 201)
        ruta = f"{RUTA}materias/{Materia.objects.first().pk}/"
        cambio = {"nombre": "Una", "plan": self.otro.pk}
        r = self.cliente().patch(ruta, cambio, format="json")
        self.assertEqual((r.data["nombre"], r.data["plan"]), ("Una", self.plan.pk))


class GruposTest(_Base):
    def ver(self, pk):
        return self.cliente(self.mira).get(f"{RUTA}grupos/{pk}/").data

    def asignar(self, pk, materia, docente, usuario=None):
        quien = docente.pk if docente else None
        ruta = f"grupos/{pk}/asignar/"
        return self.poner(ruta, usuario, materia=materia.pk, docente=quien)

    def docentes(self, periodo=PERIODO):
        r = self.cliente(self.mira).get(f"{RUTA}docentes/?periodo={periodo}")
        return {d["nombre"]: d for d in r.data}

    def test_el_grupo_lleva_las_materias_de_su_semestre(self):
        uno, dos = self.materia("A1"), self.materia("A2", ht=4, hp=0)
        self.materia("A3", semestre=2)
        self.materia("B1", plan=self.otro)
        r = self.abrir()
        self.assertEqual((r.status_code, r.data["texto"]), (201, "IMTC 1.º A"), r.data)
        pk = r.data["id"]
        grupo = self.ver(pk)
        self.assertEqual([c["materia"]["clave"] for c in grupo["clases"]], ["A1", "A2"])
        r = self.asignar(pk, uno, self.ana)
        self.assertEqual((r.status_code, r.data["con_docente"]), (200, 1), r.data)
        self.asignar(pk, dos, self.ana)
        lista = self.cliente().get(f"{RUTA}grupos/?periodo={PERIODO}").data
        self.assertEqual([(g["materias"], g["con_docente"]) for g in lista], [(2, 2)])
        self.assertEqual(self.cliente().get(f"{RUTA}grupos/").data, [])

    def test_las_horas_de_cada_docente_son_las_del_semestre(self):
        materia = self.materia("A1")  # 5 horas
        uno, dos = self.abrir("a").data["id"], self.abrir("B").data["id"]
        antes = self.abrir("A", periodo="2026-2").data["id"]
        for pk in (uno, dos, antes):
            self.asignar(pk, materia, self.ana)
        self.assertEqual(self.docentes()["ANA PRUEBA"]["horas"], 10)
        self.assertEqual(self.docentes("2026-2")["ANA PRUEBA"]["horas"], 5)
        self.asignar(dos, materia, self.beto)  # cambia: no se duplica
        self.asignar(uno, materia, None)
        docentes = self.docentes()
        self.assertEqual(docentes["ANA PRUEBA"]["horas"], 0)
        self.assertEqual(
            docentes["BETO PRUEBA"]["clases"],
            [
                {
                    "grupo": dos,
                    "grupo_texto": "IMTC 1.º B",
                    "materia": "Materia A1",
                    "horas": 5,
                }
            ],
        )

    def test_no_se_abre_repetido_ni_sin_materias(self):
        self.materia("A1")
        self.assertEqual(self.abrir("A").status_code, 201)
        for campo, r in (
            ("nombre", self.abrir(" a ")),
            ("semestre", self.abrir(semestre=2)),
            ("semestre", self.abrir(semestre=10)),
            ("periodo", self.abrir("B", periodo="2027-3")),
        ):
            with self.subTest(campo):
                self.assertEqual((r.status_code, list(r.data)), (400, [campo]))

    def test_solo_da_materias_de_su_grupo(self):
        self.materia("A1")
        ajena = self.materia("B1", plan=self.otro)
        pk = self.abrir().data["id"]
        r = self.asignar(pk, ajena, self.ana)
        self.assertEqual((r.status_code, list(r.data)), (400, ["materia"]))
        self.assertFalse(Clase.objects.exists())

    def test_se_corrige_una_equivocacion_pero_no_se_borra_lo_que_se_usa(self):
        materia = self.materia("A1")
        pk = self.abrir().data["id"]
        self.asignar(pk, materia, self.ana)
        grupo, suya = f"{RUTA}grupos/{pk}/", f"{RUTA}materias/{materia.pk}/"
        for ruta in (grupo, suya):
            self.assertEqual(self.cliente().delete(ruta).status_code, 400)
        # si le cambian el semestre, quien ya la da la sigue dando
        self.cliente().patch(suya, {"semestre": 2}, format="json")
        self.assertEqual(self.ver(pk)["clases"][0]["docente_nombre"], "ANA PRUEBA")
        r = self.asignar(pk, materia, self.beto)
        self.assertEqual((r.data["materias"], r.data["con_docente"]), (0, 0))
        self.assertEqual(r.data["clases"][0]["docente_nombre"], "BETO PRUEBA")
        self.asignar(pk, materia, None)
        for ruta in (grupo, suya):
            self.assertEqual(self.cliente().delete(ruta).status_code, 204)
        self.assertFalse(Grupo.objects.exists() or Materia.objects.exists())

    def test_quien_solo_entra_lo_ve_y_no_lo_cambia(self):
        materia = self.materia("A1")
        pk = self.abrir().data["id"]
        cliente = self.cliente(self.mira)
        for r in (
            cliente.post(f"{RUTA}materias/", {}),
            cliente.post(f"{RUTA}materias/importar/", {}),
            cliente.patch(f"{RUTA}materias/{materia.pk}/", {}),
            cliente.delete(f"{RUTA}materias/{materia.pk}/"),
            cliente.post(f"{RUTA}grupos/", {}),
            cliente.delete(f"{RUTA}grupos/{pk}/"),
            self.asignar(pk, materia, self.ana, self.mira),
        ):
            self.assertEqual(r.status_code, 403)
        self.assertEqual(APIClient().get(f"{RUTA}grupos/").status_code, 401)

    def test_los_semestres(self):
        self.assertEqual(semestre_de(date(2026, 7, 31)), "2026-1")
        self.assertEqual(semestre_de(date(2026, 8, 1)), "2026-2")
        self.assertEqual(siguiente("2026-1"), "2026-2")
        self.assertEqual(siguiente("2026-2"), "2027-1")
        self.assertEqual(texto_de("2027-1"), "Enero – junio 2027")
        self.materia("A1")
        self.abrir(periodo="2031-2")
        datos = self.cliente().get(f"{RUTA}periodos/").data
        self.assertEqual(
            datos[0],
            {"clave": "2031-2", "texto": "Agosto – diciembre 2031", "grupos": 1},
        )
        self.assertEqual([d["grupos"] for d in datos[1:]], [0, 0])
