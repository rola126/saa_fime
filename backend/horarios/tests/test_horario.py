"""Los salones y el horario a mano, sin choques."""

import uuid

from acceso.models import Evento
from horarios.models import Grupo, Hora, Materia, Salon

from .test_horarios import PERIODO, RUTA, _Base

LUNES, MARTES, SABADO = 1, 2, 6


class HorarioTest(_Base):
    def setUp(self):
        self.calculo = self.materia("A1", nombre="Cálculo", ht=2, hp=1)
        self.fisica = self.materia("A2", nombre="Física")
        self.a = self.abierto("A", "B")
        self.b = Grupo.objects.get(nombre="B").pk
        self.aula = Salon.objects.create(nombre="Aula 1")
        self.taller = Salon.objects.create(nombre="Taller", tipo="laboratorio")

    def hora(self, grupo, materia, dia, numero, salon=None, va=True, usuario=None):
        return self.poner(
            f"grupos/{grupo}/hora/", usuario, materia=materia.pk, dia=dia,
            numero=numero, salon=salon and salon.pk, va=va,
        )  # fmt: skip

    def da(self, grupo, materia, docente):
        return self.poner(
            f"grupos/{grupo}/asignar/",
            materia=materia.pk,
            docente=docente and docente.pk,
        )

    def ver(self, **de):
        return (
            self.cliente()
            .get(f"{RUTA}horario/", {"periodo": PERIODO, **de})
            .data["horas"]
        )

    def choca(self, respuesta, texto):
        self.assertEqual(respuesta.status_code, 400, respuesta.data)
        self.assertEqual(respuesta.data["non_field_errors"], [texto])

    def de_otra_carrera(self, juntas=True):
        """Un grupo de Sistemas con una materia igual a Cálculo."""
        suya = self.materia("B1", nombre="Cálculo", plan=self.otro)
        if juntas:
            Materia.objects.filter(pk__in=[suya.pk, self.calculo.pk]).update(
                equivalencia=uuid.uuid4()
            )
        grupo = Grupo.objects.create(
            periodo=PERIODO, plan=self.otro, semestre=1, nombre="A"
        )
        grupo.clases.create(materia=suya)
        return grupo.pk, suya

    def test_se_pone_se_cambia_de_salon_y_se_quita(self):
        r = self.hora(self.a, self.calculo, LUNES, 1)
        self.assertEqual(
            (r.status_code, r.data["horas"], r.data["puestas"]), (200, 8, 1)
        )
        self.assertEqual(self.ver(grupo=self.a)[0]["salon_nombre"], "")
        self.hora(self.a, self.calculo, LUNES, 1, self.aula)
        self.da(self.a, self.calculo, self.ana)
        [h] = self.ver(grupo=self.a)
        self.assertEqual(
            (h["dia"], h["numero"], h["grupo_texto"], h["materia_nombre"]),
            (LUNES, 1, "IMTC 1.º A", "Cálculo"),
        )
        self.assertEqual(
            (h["salon_nombre"], h["docente_nombre"]), ("Aula 1", "ANA PRUEBA")
        )
        self.assertEqual(self.ver(docente=self.ana.pk), [h])
        self.assertEqual(self.ver(salon=self.aula.pk), [h])
        self.assertEqual((self.ver(), self.ver(grupo=self.b)), ([], []))
        self.assertEqual(self.ver(grupo=self.a, periodo="2026-2"), [])
        self.hora(self.a, self.calculo, LUNES, 1, va=False)
        self.assertEqual(self.ver(grupo=self.a), [])

    def test_las_clases_son_de_50_minutos_seguidas(self):
        r = self.cliente().get(f"{RUTA}horario/", {"periodo": PERIODO})
        self.assertEqual(
            r.data["tramos"][:3], ["7:00 a 7:50", "7:50 a 8:40", "8:40 a 9:30"]
        )
        self.assertEqual((r.data["tramos"][-1], r.data["horas"]), ("20:20 a 21:10", []))

    def test_ni_mas_horas_de_las_que_son_ni_fuera_del_dia(self):
        for numero in (1, 2, 3):
            self.hora(self.a, self.calculo, LUNES, numero)
        self.choca(
            self.hora(self.a, self.calculo, MARTES, 1), "Cálculo ya tiene sus 3 horas."
        )
        # cambiar de salón una que ya está no es una hora más
        r = self.hora(self.a, self.calculo, LUNES, 3, self.aula)
        self.assertEqual((r.status_code, r.data["puestas"]), (200, 3))
        for dia, numero in ((0, 1), (7, 1), (LUNES, 0), (LUNES, 18)):
            r = self.hora(self.a, self.fisica, dia, numero)
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.hora(self.a, self.fisica, SABADO, 17).status_code, 200)

    def test_no_choca_el_grupo_ni_el_salon_ni_el_docente(self):
        self.da(self.a, self.calculo, self.ana)
        self.da(self.b, self.fisica, self.ana)
        self.hora(self.a, self.calculo, LUNES, 1, self.aula)
        self.choca(
            self.hora(self.a, self.fisica, LUNES, 1, self.taller),
            "El grupo tiene Cálculo el lunes de 7:00 a 7:50.",
        )
        self.choca(
            self.hora(self.b, self.fisica, LUNES, 1, self.taller),
            "ANA PRUEBA está con IMTC 1.º A el lunes de 7:00 a 7:50.",
        )
        self.da(self.b, self.fisica, None)
        self.choca(
            self.hora(self.b, self.fisica, LUNES, 1, self.aula),
            "Aula 1 lo tiene IMTC 1.º A el lunes de 7:00 a 7:50.",
        )
        # en otro salón, a otra hora o sin salón, sí
        self.assertEqual(self.hora(self.b, self.fisica, LUNES, 1).status_code, 200)
        r = self.hora(self.b, self.fisica, LUNES, 2, self.aula)
        self.assertEqual(r.status_code, 200)
        # y a quien ya está ocupado no se le puede dar después
        self.choca(
            self.da(self.b, self.fisica, self.ana),
            "ANA PRUEBA está con IMTC 1.º A el lunes de 7:00 a 7:50.",
        )
        self.assertEqual(self.da(self.b, self.fisica, self.beto).status_code, 200)

    def test_otro_semestre_no_choca(self):
        otro = Grupo.objects.create(
            periodo="2026-2", plan=self.plan, semestre=1, nombre="A"
        )
        otro.clases.create(materia=self.calculo, docente=self.ana)
        self.hora(otro.pk, self.calculo, LUNES, 1, self.aula)
        self.da(self.a, self.calculo, self.ana)
        r = self.hora(self.a, self.calculo, LUNES, 1, self.aula)
        self.assertEqual(r.status_code, 200)

    def test_dos_grupos_toman_juntos_una_equivalente(self):
        sistemas, suya = self.de_otra_carrera()
        self.da(self.a, self.calculo, self.ana)
        self.da(sistemas, suya, self.ana)
        self.hora(self.a, self.calculo, LUNES, 1, self.aula)
        self.choca(  # en otro salón no están juntos
            self.hora(sistemas, suya, LUNES, 1, self.taller),
            "ANA PRUEBA está con IMTC 1.º A el lunes de 7:00 a 7:50.",
        )
        r = self.cliente().get(
            f"{RUTA}grupos/{sistemas}/ocupadas/",
            {"materia": suya.pk, "salon": self.aula.pk},
        )
        junto = {"dia": 1, "numero": 1, "cabe": True, "que": "Junto con IMTC 1.º A"}
        self.assertEqual(r.data, [junto])
        self.assertEqual(
            self.hora(sistemas, suya, LUNES, 1, self.aula).status_code, 200
        )
        self.assertEqual(self.ver(grupo=sistemas)[0]["junto"], ["IMTC 1.º A"])
        self.assertEqual(self.ver(grupo=self.a)[0]["junto"], ["ISC 1.º A"])
        # a ella se le cuenta una vez: 3 de Cálculo y 5 de la otra, menos la de juntos
        docentes = self.cliente().get(f"{RUTA}docentes/", {"periodo": PERIODO}).data
        self.assertEqual([d["horas"] for d in docentes], [7, 0])
        # otro docente no puede entrar a esa clase
        self.choca(
            self.da(sistemas, suya, self.beto),
            "Aula 1 lo tiene IMTC 1.º A el lunes de 7:00 a 7:50.",
        )

    def test_si_no_son_la_misma_no_se_juntan(self):
        sistemas, suya = self.de_otra_carrera(juntas=False)
        self.hora(self.a, self.calculo, LUNES, 1, self.aula)
        r = self.hora(sistemas, suya, LUNES, 1, self.aula)
        self.choca(r, "Aula 1 lo tiene IMTC 1.º A el lunes de 7:00 a 7:50.")
        # dos grupos de la misma carrera sí: llevan la misma materia
        r = self.hora(self.b, self.calculo, LUNES, 1, self.aula)
        self.assertEqual(r.status_code, 200)

    def test_con_horas_no_se_quitan_la_materia_ni_el_grupo(self):
        self.hora(self.a, self.calculo, LUNES, 1)
        r = self.poner(f"grupos/{self.a}/llevar/", materia=self.calculo.pk, lleva=False)
        self.assertEqual(r.status_code, 400)
        r = self.cliente().delete(f"{RUTA}grupos/{self.a}/")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Grupo.objects.get(pk=self.a).clases.count(), 2)
        self.hora(self.a, self.calculo, LUNES, 1, va=False)
        self.assertEqual(
            self.cliente().delete(f"{RUTA}grupos/{self.a}/").status_code, 204
        )

    def test_los_grupos_dicen_cuantas_horas_llevan_puestas(self):
        self.da(self.a, self.fisica, self.ana)
        for numero in (1, 2):
            self.hora(self.a, self.fisica, LUNES, numero)
        self.hora(self.a, self.calculo, MARTES, 1)
        r = self.cliente().get(f"{RUTA}grupos/", {"periodo": PERIODO})
        self.assertEqual(
            [
                [g[c] for c in ("materias", "con_docente", "horas", "puestas")]
                for g in r.data
            ],
            [[2, 1, 8, 3], [2, 0, 8, 0]],
        )

    def test_los_salones_no_se_repiten_y_el_que_se_uso_no_se_borra(self):
        r = self.poner("salones/", nombre=" aula  1 ", tipo="aula")
        self.assertEqual(r.data["nombre"], ["Ya hay un salón con ese nombre."])
        r = self.poner("salones/", nombre="Aula 2", tipo="aula", lugares=30)
        self.assertEqual((r.status_code, r.data["activo"]), (201, True), r.data)
        ruta = f"{RUTA}salones/{r.data['id']}/"
        r = self.cliente().patch(
            ruta, {"nombre": "AULA 2", "lugares": None}, format="json"
        )
        self.assertEqual((r.status_code, r.data["lugares"]), (200, None))
        self.assertEqual(self.cliente().delete(ruta).status_code, 204)
        self.hora(self.a, self.calculo, LUNES, 1, self.aula)
        ruta = f"{RUTA}salones/{self.aula.pk}/"
        self.assertEqual(self.cliente().delete(ruta).status_code, 400)
        # el que ya no se usa conserva lo suyo, y no se le pone nada nuevo
        self.cliente().patch(ruta, {"activo": False}, format="json")
        self.assertEqual(len(self.ver(salon=self.aula.pk)), 1)
        r = self.hora(self.a, self.calculo, LUNES, 2, self.aula)
        self.assertEqual(r.status_code, 400)

    def test_quien_solo_entra_lo_ve_y_no_lo_cambia(self):
        mira = self.cliente(self.mira)
        self.hora(self.a, self.calculo, LUNES, 1)
        self.assertEqual(len(mira.get(f"{RUTA}salones/").data), 2)
        r = mira.get(f"{RUTA}horario/", {"periodo": PERIODO, "grupo": self.a})
        self.assertEqual(len(r.data["horas"]), 1)
        r = self.hora(self.a, self.calculo, LUNES, 1, va=False, usuario=self.mira)
        self.assertEqual(r.status_code, 403)
        r = self.poner("salones/", self.mira, nombre="Aula 9")
        self.assertEqual((r.status_code, Hora.objects.count()), (403, 1))
        self.assertEqual(Evento.objects.last().accion, "Abrió grupos")
        self.assertEqual(Evento.objects.first().accion, "Cambió el horario de un grupo")
