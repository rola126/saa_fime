"""La misma materia en los planes de varias carreras."""

from acceso.models import Evento
from constancias.models import Carrera, PlanEstudios
from horarios.models import Clase, Grupo, Materia

from .test_horarios import PERIODO, RUTA, TITULOS, MateriasTest, _Base


class EquivalentesTest(_Base):
    subir = MateriasTest.subir

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        carrera = Carrera.objects.create(nombre="Eléctrica")  # sin siglas
        cls.tercero = PlanEstudios.objects.create(
            carrera=carrera, clave="B12", duracion_semestres=9
        )

    def setUp(self):
        self.a = self.materia("A1", nombre="Física II")
        self.b = self.materia("B1", nombre="FISICA  2.", plan=self.otro, ht=4)

    def ver(self):
        return self.cliente().get(f"{RUTA}equivalentes/").data

    def por_revisar(self):
        """Por cada propuesta, las claves; con «*», las que ya salen marcadas."""
        return [
            [f"{m['clave']}{'*' * (m['id'] in p['propuestas'])}" for m in p["materias"]]
            for p in self.ver()["por_revisar"]
        ]

    def juntas(self):
        return [[m["clave"] for m in c] for c in self.ver()["juntas"]]

    def revisar(self, materias, otras=(), usuario=None):
        return self.poner(
            "equivalentes/", usuario,
            materias=[m.pk for m in materias], otras=[m.pk for m in otras],
        )  # fmt: skip

    def test_propone_las_que_se_llaman_igual_y_una_persona_lo_confirma(self):
        self.materia("A2", nombre="Física I")  # se parece, pero es otra
        self.materia("A3", nombre="Física 3")
        self.materia("A4", nombre="Química")
        self.assertEqual((self.por_revisar(), self.juntas()), ([["A1*", "B1*"]], []))
        [propuesta] = self.ver()["por_revisar"]
        self.assertEqual(
            [(m["plan_texto"], m["horas"]) for m in propuesta["materias"]],
            [("IMTC, plan A34", 5), ("ISC, plan 966", 6)],
        )
        r = self.revisar([self.a, self.b])
        self.assertEqual((r.status_code, r.data["por_revisar"]), (200, []), r.data)
        self.assertEqual((self.por_revisar(), self.juntas()), ([], [["A1", "B1"]]))

    def test_si_no_son_la_misma_no_vuelve_a_preguntar(self):
        self.revisar([], [self.a, self.b])
        self.assertEqual((self.por_revisar(), self.juntas()), ([], []))
        # al cargar otro plan pregunta por la nueva, sin marcar las que ya dijo que no
        self.materia("E1", nombre="Física II", plan=self.tercero)
        self.assertEqual(self.por_revisar(), [["E1*", "A1", "B1"]])

    def test_la_de_un_plan_nuevo_se_suma_a_las_que_ya_estan_juntas(self):
        self.revisar([self.a, self.b])
        nueva = self.materia("E1", nombre="Física II", plan=self.tercero)
        self.assertEqual(self.por_revisar(), [["E1*", "A1*", "B1*"]])
        [propuesta] = self.ver()["por_revisar"]
        self.assertEqual(propuesta["confirmadas"], [self.a.pk, self.b.pk])
        # decir que no son la misma no deshace lo que ya se había confirmado
        self.revisar([], [nueva, self.a, self.b])
        self.assertEqual((self.por_revisar(), self.juntas()), ([], [["A1", "B1"]]))
        # basta una de las que ya estaban juntas
        self.assertEqual(self.revisar([nueva, self.a]).status_code, 200)
        self.assertEqual(
            (self.por_revisar(), self.juntas()), ([], [["E1", "A1", "B1"]])
        )

    def test_la_que_se_desmarca_sale_de_las_que_ya_estaban_juntas(self):
        self.revisar([self.a, self.b])
        nueva = self.materia("E1", nombre="Física II", plan=self.tercero)
        self.revisar([nueva, self.a], [self.b])
        self.assertEqual((self.por_revisar(), self.juntas()), ([], [["E1", "A1"]]))

    def test_se_juntan_a_mano_las_que_no_se_llaman_igual_y_se_separan(self):
        otra = self.materia("E9", nombre="Mecánica", plan=self.tercero)
        self.revisar([self.a, self.b])
        self.revisar([self.b, otra])
        self.assertEqual(self.juntas(), [["E9", "A1", "B1"]])
        self.assertEqual(self.poner(f"materias/{self.b.pk}/separar/").status_code, 200)
        self.assertEqual((self.por_revisar(), self.juntas()), ([], [["E9", "A1"]]))
        self.poner(f"materias/{otra.pk}/separar/")
        self.assertEqual(self.juntas(), [])  # una sola no equivale a ninguna

    def test_solo_va_una_de_cada_plan(self):
        otra = self.materia("A9", nombre="Física II")
        # no adivina cuál de las dos es
        self.assertEqual(self.por_revisar(), [["A1", "A9", "B1*"]])
        for elegidas in ([self.a, otra], [self.a, otra, self.b]):
            r = self.revisar(elegidas)
            self.assertEqual(r.status_code, 400)
            self.assertIn("IMTC, plan A34 tiene dos", str(r.data["materias"]))
        self.assertEqual(self.revisar([self.a]).status_code, 400)
        self.revisar([self.a, self.b], [otra])
        # tampoco al sumarse a un conjunto que ya tiene una de ese plan…
        self.assertEqual(self.revisar([otra, self.b]).status_code, 400)
        self.assertEqual(self.juntas(), [["A1", "B1"]])
        # …a menos que la cambie
        self.assertEqual(self.revisar([otra, self.b], [self.a]).status_code, 200)
        self.assertEqual(self.juntas(), [["A9", "B1"]])

    def test_con_otro_nombre_se_vuelve_a_preguntar(self):
        self.revisar([], [self.a, self.b])
        ruta = f"{RUTA}materias/{self.a.pk}/"
        self.cliente().patch(ruta, {"horas_teoria": 4}, format="json")
        self.assertEqual(self.por_revisar(), [])
        self.cliente().patch(ruta, {"nombre": "Química"}, format="json")
        self.materia("E1", nombre="Química", plan=self.tercero)
        self.revisar([], [self.a, Materia.objects.get(clave="E1")])
        # también si el nombre cambia al subir el Excel
        self.assertEqual(self.por_revisar(), [])
        self.subir([TITULOS, ["A1", "Física II", 4, 2, 1, None]])
        self.assertEqual(self.por_revisar(), [["A1*", "B1"]])

    def test_las_de_un_plan_que_ya_no_esta_en_curso_no_se_proponen(self):
        PlanEstudios.objects.filter(pk=self.otro.pk).update(activo=False)
        self.assertEqual(self.por_revisar(), [])

    def test_el_grupo_dice_que_otros_la_llevan_ese_semestre(self):
        self.revisar([self.a, self.b])
        mio = self.abierto("A", "B")
        otro = Grupo.objects.create(
            periodo=PERIODO, plan=self.otro, semestre=1, nombre="A"
        )
        Clase.objects.create(grupo=otro, materia=self.b, docente=self.ana)
        Clase.objects.create(
            grupo=Grupo.objects.create(
                periodo="2026-2", plan=self.otro, semestre=1, nombre="A"
            ),
            materia=self.b,
        )
        sola = self.materia("A7")
        self.poner(f"grupos/{mio}/llevar/", materia=sola.pk, lleva=True)
        r = self.cliente().get(f"{RUTA}grupos/{mio}/")
        self.assertEqual(
            {
                c["materia"]["clave"]: [
                    (o["texto"], o["docente"], o["se_empalma"]) for o in c["tambien"]
                ]
                for c in r.data["clases"]
            },
            {
                "A1": [("IMTC 1.º B", "", None), ("ISC 1.º A", "ANA PRUEBA", None)],
                "A7": [],
            },
        )

    def test_quien_solo_entra_las_ve_y_no_las_cambia(self):
        self.assertEqual(
            self.cliente(self.mira).get(f"{RUTA}equivalentes/").status_code, 200
        )
        self.assertEqual(
            self.revisar([self.a, self.b], usuario=self.mira).status_code, 403
        )
        ruta = f"materias/{self.a.pk}/separar/"
        self.assertEqual(self.poner(ruta, self.mira).status_code, 403)
        self.revisar([self.a, self.b])
        self.assertEqual(Evento.objects.first().accion, "Revisó materias equivalentes")
