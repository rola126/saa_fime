"""El horario que arma el sistema: lo que nunca debe pasar y lo que se busca."""

import uuid
from collections import Counter
from datetime import timedelta
from importlib import import_module
from unittest import mock

from django.apps import apps
from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone

from acceso.models import EstadoModulo, Evento
from constancias.models import Alumno, Permisos
from constancias.periodos import semestre_de, siguiente
from horarios import armar, horario
from horarios.models import (
    Armado,
    Clase,
    Docencia,
    Grupo,
    Hora,
    Materia,
    MateriaDeDocente,
    Salon,
    Turno,
)

from .test_horarios import DOCENTES, PERIODO, RUTA, _Base

M6 = import_module("horarios.migrations.0006_horas_ideales_de_los_turnos")
TODAS = [d * 100 + n for d in range(1, 7) for n in range(1, 18)]


class _Armar(_Base):
    def setUp(self):
        Turno.objects.all().delete()
        self.manana = Turno.objects.create(nombre="Mañana", desde=1, hasta=5)
        self.calculo = self.materia("A1", nombre="Cálculo", ht=4, hp=0)
        self.fisica = self.materia("A2", nombre="Física", ht=2, hp=2)
        self.aula = Salon.objects.create(nombre="Aula 1", lugares=40)
        self.taller = Salon.objects.create(
            nombre="Taller", tipo="laboratorio", lugares=40
        )
        self.fisica.laboratorios.add(self.taller)

    def da(self, docente, *materias, de_a=None, **datos):
        docencia, _ = Docencia.objects.update_or_create(
            empleado=docente, defaults=datos
        )
        for m in materias:
            MateriaDeDocente.objects.create(docencia=docencia, materia=m, de_a=de_a)
        return docencia

    def armar(self, **datos):
        resultado = armar.Armador(PERIODO, segundos=20, **datos).armar()
        self.sin_choques()
        return resultado

    def sin_choques(self):
        horas = Hora.objects.select_related("clase").all()
        for de in ("clase.grupo_id", "clase.docente_id", "salon_id"):
            for quien, veces in Counter(
                (self._de(h, de), h.dia, h.numero) for h in horas if self._de(h, de)
            ).items():
                self.assertEqual(veces, 1, (de, quien))
        no_puede = {d.empleado_id: d.no_puede for d in Docencia.objects.all()}
        for h in horas:
            suyas = no_puede.get(h.clase.docente_id, [])
            self.assertNotIn(h.dia * 100 + h.numero, suyas)

    @staticmethod
    def _de(hora, campo):
        for parte in campo.split("."):
            hora = getattr(hora, parte)
        return hora

    def dias(self, materia, grupo=None):
        """De cada día, qué horas tiene."""
        horas = Hora.objects.filter(clase__materia=materia)
        dias: dict[int, list[int]] = {}
        for h in horas.filter(clase__grupo=grupo) if grupo else horas:
            dias.setdefault(h.dia, []).append(h.numero)
        return dias


class ArmarTest(_Armar):
    def test_pone_docente_hora_y_salon_sin_que_nada_choque(self):
        self.abierto("A", "B")
        self.da(self.ana, self.calculo, no_puede=[h for h in TODAS if h % 100 > 3])
        self.da(self.beto, self.fisica)
        r = self.armar()
        self.assertEqual((r["horas"], r["puestas"]), (16, 16), r)
        self.assertEqual((r["faltan"], r["sin_docente"], r["no_caben"]), ([], [], []))
        self.assertEqual(
            set(Clase.objects.values_list("materia__nombre", "docente__nombre")),
            {("Cálculo", "ANA PRUEBA"), ("Física", "BETO PRUEBA")},
        )
        # la práctica, en su laboratorio y de corrido; lo demás, en el aula
        practica = Hora.objects.filter(salon=self.taller)
        self.assertEqual(
            set(practica.values_list("clase__materia", flat=True)), {self.fisica.pk}
        )
        for grupo in Grupo.objects.all():
            uno, otro = practica.filter(clase__grupo=grupo)
            self.assertEqual((uno.dia, uno.numero + 1), (otro.dia, otro.numero))
        self.assertEqual(Hora.objects.filter(salon=self.aula).count(), 12)
        # en al menos dos días cada materia y en el turno
        self.assertFalse(Hora.objects.filter(numero__gt=5).exists())
        self.assertGreaterEqual(len(self.dias(self.calculo, grupo=grupo)), 2)

    def test_lo_puesto_a_mano_se_respeta_y_se_puede_volver_a_armar(self):
        grupo = self.abierto("A")
        self.da(self.ana, self.calculo, self.fisica)
        a_mano = {"materia": self.calculo.pk, "dia": 3, "numero": 9, "salon": None}
        self.assertEqual(
            self.poner(f"grupos/{grupo}/hora/", va=True, **a_mano).status_code, 200
        )
        self.poner(
            f"grupos/{grupo}/asignar/", materia=self.fisica.pk, docente=self.beto.pk
        )
        for _ in range(2):
            r = self.armar()
            self.assertEqual((r["puestas"], r["faltan"]), (8, []))
            fija = Hora.objects.get(automatica=False)
            self.assertEqual((fija.dia, fija.numero), (3, 9))
            clases = dict(Clase.objects.values_list("materia__nombre", "docente"))
            self.assertEqual(clases, {"Cálculo": self.ana.pk, "Física": self.beto.pk})
        r = self.poner("armado/quitar/", periodo=PERIODO)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Hora.objects.count(), 1)
        self.assertEqual(
            dict(Clase.objects.values_list("materia__nombre", "docente")),
            {"Cálculo": None, "Física": self.beto.pk},
        )

    def test_lo_que_se_mueve_a_mano_ya_no_lo_cambia(self):
        grupo = self.abierto("A")
        self.da(self.ana, self.calculo, self.fisica)
        self.armar()
        una = Hora.objects.filter(clase__materia=self.calculo).first()
        self.poner(
            f"grupos/{grupo}/hora/", materia=self.calculo.pk, dia=una.dia,
            numero=una.numero, salon=self.aula.pk, va=True,
        )  # fmt: skip
        una.refresh_from_db()
        self.assertFalse(una.automatica)

    def test_se_busca_lo_que_prefiere_el_docente_sin_dejar_clases_fuera(self):
        self.abierto("A")
        quiere = [h for h in TODAS if h % 100 in (4, 5)]
        self.da(self.ana, self.calculo, prefiere=quiere)
        self.da(self.beto, self.fisica)
        r = self.armar()
        self.assertEqual((r["preferidas"], r["no_preferidas"]), (4, []))
        # solo prefiere una hora: las otras tres se ponen aunque no le gusten
        Docencia.objects.filter(empleado=self.ana).update(prefiere=[104])
        r = self.armar()
        self.assertEqual((r["puestas"], r["preferidas"]), (8, 1))
        self.assertEqual(r["no_preferidas"], [{"docente": "ANA PRUEBA", "horas": 3}])

    def test_cada_materia_en_ratos_como_los_quiere_su_docente(self):
        grupo = self.abierto("A")
        da = self.da(self.ana, self.calculo, de_a=1).materias.get()
        for de_a, largos in ((1, [1, 1, 1, 1]), (2, [2, 2]), (3, [1, 3]), (4, [4])):
            MateriaDeDocente.objects.filter(pk=da.pk).update(de_a=de_a)
            self.armar()
            dias = self.dias(self.calculo, grupo)
            self.assertEqual(sorted(map(len, dias.values())), largos)
            for numeros in dias.values():  # de corrido
                self.assertEqual(max(numeros) - min(numeros) + 1, len(numeros))
        # el límite de la materia va antes que lo que quiera
        Materia.objects.filter(pk=self.calculo.pk).update(seguidas=1)
        self.armar()
        self.assertEqual(len(self.dias(self.calculo, grupo)), 4)

    def test_una_materia_de_muchas_horas_puede_llevar_tres_o_mas_seguidas(self):
        larga = self.materia("A3", ht=5, hp=5)
        larga.laboratorios.add(self.taller)
        self.assertEqual((larga.lo_mas_seguidas, self.calculo.lo_mas_seguidas), (5, 2))
        self.abierto("A")
        r = self.armar()
        self.assertEqual(r["faltan"], [])
        en_taller = Hora.objects.filter(clase__materia=larga, salon=self.taller)
        self.assertEqual(en_taller.count(), 5)

    def test_los_grupos_se_mueven_y_el_aula_grande_es_para_el_grande(self):
        self.abierto("A", "B")
        Grupo.objects.filter(nombre="A").update(alumnos=15)
        Grupo.objects.filter(nombre="B").update(alumnos=38)
        chica = Salon.objects.create(nombre="Aula chica", lugares=20)
        self.armar()
        horas = Hora.objects.exclude(salon=self.taller)
        self.assertEqual(
            set(horas.values_list("clase__grupo__nombre", "salon")),
            {("A", chica.pk), ("B", self.aula.pk)},
        )

    def test_si_no_cabe_en_ninguna_va_a_la_mas_grande_y_se_dice(self):
        self.abierto("A")
        Grupo.objects.update(alumnos=60)
        Salon.objects.create(nombre="Aula chica", lugares=20)
        r = self.armar()
        self.assertEqual(r["puestas"], 8)
        self.assertEqual(
            {(x["salon"], x["alumnos"], x["lugares"]) for x in r["no_caben"]},
            {("Aula 1", 60, 40), ("Taller", 60, 40)},
        )

    def test_dice_que_falta_y_por_que(self):
        self.abierto("A")
        solo_una = [h for h in TODAS if h != 101]
        self.da(self.ana, self.fisica, no_puede=solo_una)
        r = self.armar()
        self.assertEqual(
            {x["materia"]: x["por"] for x in r["sin_docente"]},
            {"Cálculo": "Falta decir quién la da."},
        )
        # sus horas sí quedan; de Física, lo que puede Ana
        self.assertEqual(sum(x["horas"] for x in r["faltan"]), 3)
        self.assertIn(
            "ANA PRUEBA no tiene más horas cerca del turno Mañana",
            r["faltan"][0]["por"],
        )

    def test_no_se_busca_ni_se_cambia_al_docente(self):
        grupo = self.abierto("A")
        self.da(self.ana, no_puede=TODAS)
        self.da(self.beto, self.calculo, self.fisica)
        asignar = {"materia": self.calculo.pk, "docente": self.ana.pk}
        self.poner(f"grupos/{grupo}/asignar/", **asignar)
        r = self.armar()
        # Ana no puede: sus horas faltan y se dice, pero no se le da a Beto
        self.assertEqual(
            dict(Clase.objects.values_list("materia__nombre", "docente")),
            {"Cálculo": self.ana.pk, "Física": self.beto.pk},
        )
        self.assertEqual(
            [(x["materia"], x["horas"]) for x in r["faltan"]], [("Cálculo", 4)]
        )
        # si nadie lo dijo y la dan varios, tampoco se elige
        self.poner(f"grupos/{grupo}/asignar/", materia=self.calculo.pk, docente=None)
        self.da(self.ana, self.calculo)
        r = self.armar()
        self.assertEqual(
            [(x["materia"], x["por"]) for x in r["sin_docente"]],
            [("Cálculo", "La dan varios: di en el grupo quién.")],
        )
        self.assertEqual(r["puestas"], 8)

    def test_reparte_los_grupos_entre_los_turnos_aunque_se_empalmen(self):
        tarde = Turno.objects.create(nombre="Tarde", desde=4, hasta=8)
        self.abierto("A", "B", "C", "D")
        Grupo.objects.filter(nombre="A").update(turno=tarde)
        r = self.armar()
        self.assertEqual((r["puestas"], r["faltan"]), (32, []))
        self.assertEqual([x["grupos"] for x in r["uso"]], [2, 2])
        de_a = Hora.objects.filter(clase__grupo__nombre="A")
        self.assertGreaterEqual(min(de_a.values_list("numero", flat=True)), 4)

    def test_quien_da_una_materia_da_su_equivalente(self):
        suya = self.materia("B1", nombre="Cálculo", plan=self.otro, ht=4, hp=0)
        Materia.objects.filter(pk__in=[suya.pk, self.calculo.pk]).update(
            equivalencia=uuid.uuid4()
        )
        grupo = Grupo.objects.create(
            periodo=PERIODO, plan=self.otro, semestre=1, nombre="A"
        )
        grupo.clases.create(materia=suya)
        self.da(self.ana, self.calculo)
        self.armar()
        self.assertEqual(grupo.clases.get().docente, self.ana)

    def test_dos_grupos_que_ya_van_juntos_tienen_al_mismo_docente(self):
        self.abierto("A", "B")
        Turno.objects.update(hasta=8)
        self.da(self.ana, self.calculo)
        for grupo, salon in zip(
            Grupo.objects.all(), (self.aula, self.aula), strict=True
        ):
            for dia in (1, 2, 3, 4):
                r = self.poner(
                    f"grupos/{grupo.pk}/hora/", materia=self.calculo.pk, dia=dia,
                    numero=1, salon=salon.pk, va=True,
                )  # fmt: skip
                self.assertEqual(r.status_code, 200, r.data)
        armar.Armador(PERIODO, segundos=20).armar()
        clases = Clase.objects.filter(materia=self.calculo)
        self.assertEqual({c.docente_id for c in clases}, {self.ana.pk})
        # si van a la misma hora en otro salón, Ana no puede estar en las dos
        Hora.objects.filter(clase=clases[0], automatica=False).update(salon=self.taller)
        r = self.armar()
        self.assertEqual(
            {x["materia"]: x["por"] for x in r["sin_docente"]}["Cálculo"],
            "Quien la da no puede a las horas que le pusiste a mano.",
        )

    def test_si_alguien_cambia_algo_mientras_se_arma_no_se_pisa(self):
        grupo = self.abierto("A")
        a = armar.Armador(PERIODO, segundos=20)
        a.repartir()
        a.acomodar()
        self.poner(
            f"grupos/{grupo}/asignar/", materia=self.calculo.pk, docente=self.ana.pk
        )
        with self.assertRaises(armar.CambioMientrasError):
            a.guardar()
        self.assertEqual(Hora.objects.count(), 0)

    def test_a_mano_tampoco_se_pone_cuando_el_docente_no_puede(self):
        grupo = self.abierto("A")
        self.da(self.ana, self.calculo, no_puede=[101])
        self.poner(
            f"grupos/{grupo}/asignar/", materia=self.calculo.pk, docente=self.ana.pk
        )
        r = self.poner(
            f"grupos/{grupo}/hora/", materia=self.calculo.pk, dia=1, numero=1,
            salon=None, va=True,
        )  # fmt: skip
        self.assertEqual(
            r.data["non_field_errors"], ["ANA PRUEBA no puede el lunes de 7:00 a 7:50."]
        )


class SinDejarNadaFueraTest(_Armar):
    """Que ninguna materia se quede sin docente ni sin hora, si hay cómo."""

    def test_el_turno_es_lo_ideal_y_se_sale_de_el_si_hace_falta(self):
        tarde = Turno.objects.create(nombre="Tarde", desde=7, hasta=11)
        grupo = self.abierto("A")
        Grupo.objects.update(turno=tarde)
        self.da(self.beto, self.fisica)
        r = self.armar()
        self.assertEqual((r["puestas"], r["fuera_de_turno"]), (8, []))
        # Ana solo puede un rato antes: el grupo entra antes esos días
        ana = self.da(
            self.ana, self.calculo, no_puede=[h for h in TODAS if h % 100 > 6]
        )
        r = self.armar()
        self.assertEqual((r["puestas"], r["sin_docente"]), (8, []))
        [fuera] = r["fuera_de_turno"]
        self.assertEqual((fuera["grupo"], fuera["turno"]), (grupo, "Tarde"))
        # pero no tanto: a uno de la tarde no se le pone clase a las 7:00
        ana.no_puede = [h for h in TODAS if h % 100 > 2]
        ana.save()
        r = self.armar()
        self.assertEqual((r["puestas"], r["fuera_de_turno"]), (4, []))
        self.assertIn("ANA PRUEBA no tiene más horas cerca", r["faltan"][0]["por"])
        # si el turno lo elige el sistema, va en el que puede su docente
        Grupo.objects.update(turno=None)
        self.assertEqual(self.armar()["puestas"], 8)

    def test_los_grupos_tienen_un_rato_para_comer_si_se_puede(self):
        Turno.objects.update(hasta=8)
        grupo = self.abierto("A")
        # todo en dos días: seis clases el lunes y seis el martes
        solo = [h for h in TODAS if h // 100 > 2 or h % 100 > 8]
        larga = self.materia("A3", nombre="Química", ht=4, hp=0)
        Clase.objects.create(grupo_id=grupo, materia=larga)
        for docente, materias in (
            (self.ana, [self.calculo, self.fisica]),
            (self.beto, [larga]),
        ):
            self.da(docente, *materias, no_puede=solo)
        r = self.armar()
        self.assertEqual((r["horas"], r["puestas"]), (12, 12), r["faltan"])
        for dia in (1, 2):
            suyas = sorted(
                Hora.objects.filter(dia=dia).values_list("numero", flat=True)
            )
            self.assertEqual((len(suyas), suyas[-1] - suyas[0]), (6, 6), suyas)
        # no es obligatorio: si solo hay seis horas, van las seis seguidas
        Docencia.objects.update(
            no_puede=[h for h in TODAS if h // 100 > 2 or h % 100 > 6]
        )
        self.assertEqual(self.armar()["puestas"], 12)

    def test_un_docente_puede_tener_turno_partido(self):
        noche = Turno.objects.create(nombre="Noche", desde=13, hasta=17)
        for nombre, turno in (("A", self.manana), ("B", noche)):
            pk = self.abierto(nombre)
            Grupo.objects.filter(pk=pk).update(turno=turno)
        self.da(self.beto, self.fisica)
        # Ana viene solo dos días, en la mañana y otra vez en la noche
        medio = [h for h in TODAS if h // 100 > 2 or 5 < h % 100 < 13]
        self.da(self.ana, self.calculo, no_puede=medio)
        r = self.armar()
        self.assertEqual((r["puestas"], r["fuera_de_turno"]), (16, []))
        for dia in (1, 2):
            suyas = Hora.objects.filter(clase__docente=self.ana, dia=dia)
            numeros = set(suyas.values_list("numero", flat=True))
            self.assertLessEqual(min(numeros), 5)
            self.assertGreaterEqual(max(numeros), 13)

    def test_si_a_una_clase_no_le_queda_aula_se_dice(self):
        self.abierto("A")
        self.da(self.ana, self.calculo, self.fisica)
        with mock.patch.object(armar.Armador, "elegir_aulas"):
            r = self.armar()
        self.assertEqual(
            {(f["materia"], f["horas"], f["por"]) for f in r["faltan"]},
            {
                (m, h, "Ya tiene día y hora, pero no quedó un aula libre.")
                for m, h in (("Cálculo", 4), ("Física", 2))
            },
        )


class JuntosTest(_Armar):
    """Grupos de varias carreras que toman juntos una materia equivalente."""

    def setUp(self):
        super().setUp()
        self.suya = self.materia("B1", nombre="Cálculo", plan=self.otro, ht=4, hp=0)
        self.su_fisica = self.materia("B2", nombre="Física", plan=self.otro, ht=2, hp=2)
        self.su_fisica.laboratorios.add(self.taller)
        for a, b in ((self.suya, self.calculo), (self.su_fisica, self.fisica)):
            Materia.objects.filter(pk__in=[a.pk, b.pk]).update(
                equivalencia=uuid.uuid4()
            )
        self.uno = Grupo.objects.get(pk=self.abierto("A"))
        self.dos = Grupo.objects.create(
            periodo=PERIODO, plan=self.otro, semestre=1, nombre="A"
        )
        for m in (self.suya, self.su_fisica):
            self.dos.clases.create(materia=m)
        Grupo.objects.update(alumnos=18)
        self.da(self.ana, self.calculo, self.fisica)

    def armar_juntos(self):
        resultado = armar.Armador(PERIODO, segundos=20).armar()
        self.assertEqual(
            (resultado["puestas"], resultado["faltan"], resultado["sin_docente"]),
            (16, [], []),
        )
        # lo que coincide es la misma clase: mismo docente, mismo salón y caben
        a_esa_hora: dict[tuple, list] = {}
        for h in Hora.objects.select_related("clase__grupo", "salon"):
            a_esa_hora.setdefault((h.dia, h.numero), []).append(h)
        for horas in a_esa_hora.values():
            if len({h.salon_id for h in horas}) == 1 and len(horas) > 1:
                self.assertEqual(len({h.clase.docente_id for h in horas}), 1)
                caben = sum(h.clase.grupo.alumnos for h in horas)
                self.assertLessEqual(caben, horas[0].salon.lugares)
        return {j["materia"]: j for j in resultado["juntas"]}

    def horas_de(self, grupo, **de):
        horas = Hora.objects.filter(clase__grupo=grupo, **de)
        return set(horas.values_list("dia", "numero", "salon"))

    def test_la_toman_juntos_si_caben(self):
        # Ana da una vez lo que serían dos: con 8 horas le alcanza para los dos grupos
        Docencia.objects.update(
            no_puede=[h for h in TODAS if h // 100 > 4 or h % 100 > 2]
        )
        juntas = self.armar_juntos()
        self.assertEqual(set(juntas), {"Cálculo", "Física"})
        self.assertFalse(juntas["Física"]["practica_aparte"])
        self.assertEqual(self.horas_de(self.uno), self.horas_de(self.dos))
        self.assertEqual(
            set(Clase.objects.values_list("docente", flat=True)), {self.ana.pk}
        )
        r = self.cliente().get(f"{RUTA}horario/?periodo={PERIODO}&grupo={self.uno.pk}")
        self.assertEqual(r.data["horas"][0]["junto"], [str(self.dos)])

    def test_si_no_caben_en_el_laboratorio_solo_la_teoria(self):
        Salon.objects.filter(pk=self.taller.pk).update(lugares=20)
        juntas = self.armar_juntos()
        self.assertTrue(juntas["Física"]["practica_aparte"])
        teoria = {"clase__materia__nombre": "Física", "salon": self.aula}
        self.assertEqual(
            self.horas_de(self.uno, **teoria), self.horas_de(self.dos, **teoria)
        )
        practica = {"salon": self.taller}
        self.assertFalse(
            self.horas_de(self.uno, **practica) & self.horas_de(self.dos, **practica)
        )

    def test_no_se_juntan_si_no_caben_o_no_se_sabe(self):
        for cambio in ({"alumnos": 25}, {"alumnos": None}):
            Grupo.objects.update(**cambio)
            self.assertEqual(self.armar_juntos(), {})
        Grupo.objects.update(alumnos=18)
        Salon.objects.update(lugares=None)
        resultado = armar.Armador(PERIODO, segundos=20).armar()
        self.assertEqual(resultado["juntas"], [])

    def test_dos_grupos_de_la_misma_carrera_no_se_juntan(self):
        self.dos.clases.all().delete()
        self.dos.delete()
        self.abierto("B")
        Grupo.objects.update(alumnos=18)
        self.assertEqual(self.armar_juntos(), {})

    def test_con_docentes_distintos_puestos_a_mano_no_se_juntan(self):
        self.uno.clases.filter(materia=self.calculo).update(docente=self.ana)
        self.dos.clases.filter(materia=self.suya).update(docente=self.beto)
        self.assertEqual(set(self.armar_juntos()), {"Física"})

    def test_el_alumno_podria_llevarla_con_otro_docente_sin_empalmarse(self):
        # Beto da Cálculo al otro grupo: las cuatro materias tienen otra opción o no
        self.dos.clases.filter(materia=self.suya).update(docente=self.beto)
        r = armar.Armador(PERIODO, segundos=20).armar()
        self.assertEqual((r["puestas"], r["opciones"]), (16, {"con": 2, "de": 2}))
        for grupo, otro in ((self.uno, self.dos), (self.dos, self.uno)):
            datos = self.cliente().get(f"{RUTA}grupos/{grupo.pk}/").data["clases"]
            [calculo] = [c for c in datos if c["materia"]["nombre"] == "Cálculo"]
            [opcion] = calculo["tambien"]
            self.assertEqual((opcion["grupo"], opcion["se_empalma"]), (otro.pk, False))


class ArmadoTest(_Armar):
    def ver(self, usuario=None):
        return self.cliente(usuario).get(f"{RUTA}armado/", {"periodo": PERIODO})

    def mandar(self, **datos):
        with mock.patch("horarios.armado.subprocess.Popen") as popen:
            r = self.poner("armado/", periodo=PERIODO, **datos)
        return r, popen

    def test_se_manda_armar_aparte_y_solo_una_vez(self):
        self.assertEqual(self.mandar()[0].status_code, 400)  # sin grupos
        self.abierto("A")
        r, popen = self.mandar(sabado=True)
        self.assertEqual((r.status_code, r.data["armandose"]), (200, True), r.data)
        self.assertEqual(
            popen.call_args[0][0][1:], ["manage.py", "armar_horario", PERIODO]
        )
        r, popen = self.mandar()
        self.assertEqual(r.status_code, 400)
        popen.assert_not_called()
        self.assertEqual(self.poner("armado/quitar/", periodo=PERIODO).status_code, 400)

        with mock.patch("horarios.armar.SEGUNDOS", 20):
            call_command("armar_horario", PERIODO)
        r = self.ver()
        self.assertFalse(r.data["armandose"])
        self.assertTrue(r.data["sabado"])
        self.assertEqual(r.data["resultado"]["puestas"], 8)

    def test_no_se_arman_dos_semestres_a_la_vez(self):
        self.abierto("A")
        otro = Armado.objects.create(periodo="2027-2", empezo=timezone.now())
        self.assertEqual(self.mandar()[0].status_code, 400)
        Armado.objects.filter(pk=otro.pk).update(termino=timezone.now())
        self.assertEqual(self.mandar()[0].status_code, 200)

    def test_el_semestre_se_revisa_antes_de_lanzarlo(self):
        with mock.patch("horarios.armado.subprocess.Popen") as popen:
            r = self.poner("armado/", periodo="2027-1; ls")
        self.assertEqual(r.status_code, 400)
        popen.assert_not_called()

    def test_si_falla_o_se_interrumpe_lo_dice_y_se_puede_repetir(self):
        self.abierto("A")
        self.mandar()
        with (
            mock.patch("horarios.armar.Armador.armar", side_effect=RuntimeError),
            self.assertLogs("horarios.management.commands.armar_horario", "ERROR"),
        ):
            call_command("armar_horario", PERIODO)
        self.assertIn("Algo falló", self.ver().data["resultado"]["error"])
        self.assertEqual(self.mandar()[0].status_code, 200)
        hace_mucho = timezone.now() - timedelta(hours=1)
        Armado.objects.update(empezo=hace_mucho)
        self.assertIn("Se interrumpió", self.ver().data["resultado"]["error"])
        self.assertEqual(self.mandar()[0].status_code, 200)

    def test_publicado_ya_no_se_vuelve_a_armar(self):
        self.abierto("A")
        self.poner("armado/publicar/", periodo=PERIODO, publicado=True)
        self.assertIsNotNone(self.ver().data["publicado"])
        self.assertEqual(self.mandar()[0].status_code, 400)
        self.assertEqual(self.poner("armado/quitar/", periodo=PERIODO).status_code, 400)
        self.poner("armado/publicar/", periodo=PERIODO, publicado=False)
        self.assertEqual(self.mandar()[0].status_code, 200)

    def test_dice_que_conviene_revisar_antes(self):
        self.abierto("A")
        self.fisica.laboratorios.clear()
        self.da(self.ana, self.fisica)
        avisos = {a["que"]: a["quienes"] for a in self.ver().data["por_revisar"]}
        self.assertEqual(
            avisos,
            {
                "materias": ["Cálculo"],
                "grupos": ["IMTC 1.º A"],
                "laboratorios": ["Física de IMTC"],
                "horas": ["ANA PRUEBA"],
            },
        )

    def test_dice_si_algo_puesto_a_mano_es_cuando_el_docente_no_puede(self):
        grupo = self.abierto("A")
        una = {"materia": self.calculo.pk, "dia": 1, "numero": 1, "salon": None}
        self.poner(
            f"grupos/{grupo}/asignar/", materia=self.calculo.pk, docente=self.ana.pk
        )
        self.poner(f"grupos/{grupo}/hora/", va=True, **una)
        self.da(self.ana, no_puede=[101])  # lo dijo después
        avisos = {a["que"]: a["quienes"] for a in self.ver().data["por_revisar"]}
        self.assertEqual(avisos["deshoras"], ["ANA PRUEBA con IMTC 1.º A"])

    def test_dice_quien_lleva_de_mas_y_que_falta_por_completar(self):
        self.abierto("A")
        self.da(self.ana, self.calculo, horas_maximas=3)
        self.da(self.beto, self.fisica)
        self.da(self.ana, self.fisica)
        r = self.ver().data
        avisos = {a["que"]: a["quienes"] for a in r["por_revisar"]}
        self.assertEqual(avisos["maximas"], ["ANA PRUEBA, 4 h de 3"])
        self.assertEqual(avisos["varios"], ["Física"])
        self.assertEqual(
            r["sin_completar"], ["Cálculo de IMTC 1.º A", "Física de IMTC 1.º A"]
        )
        self.armar()
        self.assertEqual(self.ver().data["sin_completar"], ["Física de IMTC 1.º A"])

    def test_las_que_da_en_un_grupo_salen_en_lo_suyo(self):
        periodo = siguiente(semestre_de(timezone.localdate()))
        grupo = self.abierto("A", periodo=periodo)
        asignar = {"materia": self.calculo.pk, "docente": self.ana.pk}
        self.poner(f"grupos/{grupo}/asignar/", **asignar)
        ruta = f"{DOCENTES}{self.ana.pk}/"
        [suya] = self.cliente().get(ruta).data["materias"]
        self.assertEqual(
            (suya["nombre"], suya["de_a"], suya["grupos"]),
            ("Cálculo", None, ["IMTC 1.º A"]),
        )

    def test_solo_lo_manda_quien_arma(self):
        self.abierto("A")
        self.assertEqual(self.ver(self.mira).status_code, 200)
        for ruta in ("armado/", "armado/quitar/", "armado/publicar/", "turnos/"):
            r = self.poner(ruta, self.mira, periodo=PERIODO, publicado=True)
            self.assertEqual(r.status_code, 403, ruta)

    def test_los_turnos(self):
        r = self.poner("turnos/", nombre=" Tarde ", desde=6, hasta=12)
        self.assertEqual((r.status_code, r.data["horas"]), (201, "11:10 a 17:00"))
        r = self.poner("turnos/", nombre="tarde", desde=6, hasta=5)
        self.assertEqual(r.status_code, 400)
        r = self.poner("turnos/", nombre="Noche", desde=6, hasta=5)
        self.assertIn("hasta", r.data)
        grupo = self.abierto("A")
        r = self.cliente().patch(
            f"{RUTA}grupos/{grupo}/",
            {"turno": self.manana.pk, "alumnos": 32},
            format="json",
        )
        self.assertEqual((r.data["turno"], r.data["alumnos"]), (self.manana.pk, 32))
        r = self.cliente().delete(f"{RUTA}turnos/{self.manana.pk}/")
        self.assertEqual(r.status_code, 400)

    def test_una_materia_con_tan_pocas_seguidas_que_no_cabe(self):
        r = self.cliente().patch(
            f"{RUTA}materias/{self.calculo.pk}/",
            {"horas_teoria": 6, "seguidas": 1, "laboratorios": [self.taller.pk]},
            format="json",
        )
        self.assertIn("seguidas", r.data)


class DocentesTest(_Armar):
    """Lo que ve y dice cada docente con su cuenta."""

    def setUp(self):
        super().setUp()
        self.cuenta = User.objects.create_user("1", password="x")  # la de Ana
        Permisos.objects.create(usuario=self.cuenta, usa_docentes=True)

    def mio(self, **datos):
        return self.cliente(self.cuenta).get(f"{DOCENTES}mio/", datos)

    def test_ve_el_suyo_cuando_se_publica_y_nada_de_los_demas(self):
        self.abierto("A")
        self.da(self.ana, self.calculo)
        self.da(self.beto, self.fisica)
        self.armar()
        self.assertEqual(
            (self.mio().data["periodos"], self.mio().data["horas"]), ([], [])
        )
        hoja = f"{DOCENTES}mio/hoja/"
        cliente = self.cliente(self.cuenta)
        self.assertEqual(cliente.get(hoja, {"periodo": PERIODO}).status_code, 404)
        self.poner("armado/publicar/", periodo=PERIODO, publicado=True)
        datos = self.mio().data
        self.assertEqual((datos["periodo"], len(datos["horas"])), (PERIODO, 4))
        self.assertEqual({h["materia_nombre"] for h in datos["horas"]}, {"Cálculo"})
        r = cliente.get(hoja, {"periodo": PERIODO})
        self.assertEqual((r.status_code, r.content[:5]), (200, b"%PDF-"))
        for ruta in (
            "grupos/", "docentes/", "materias/", "salones/",
            f"horario/?periodo={PERIODO}&docente={self.beto.pk}", "armado/", "turnos/",
            f"hojas/?periodo={PERIODO}&de=docente", "proyeccion/", "equivalentes/",
        ):  # fmt: skip
            self.assertEqual(cliente.get(RUTA + ruta).status_code, 403, ruta)
        for ruta in ("", "periodos/", f"{self.beto.pk}/", "planeaciones/"):
            self.assertEqual(cliente.get(DOCENTES + ruta).status_code, 403, ruta)

    def test_dice_a_que_horas_puede_pero_no_que_materias_da(self):
        self.da(self.ana, self.calculo, horas_maximas=10)
        r = self.cliente(self.cuenta).patch(
            f"{DOCENTES}mio/",
            {
                "no_puede": [102, 101, 101],
                "prefiere": [201],
                "horas_maximas": 40,
                "materias": [
                    {"materia": self.calculo.pk, "de_a": 2},
                    {"materia": self.fisica.pk, "de_a": 1},
                ],
            },
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data["no_puede"], r.data["prefiere"]), ([101, 102], [201]))
        self.assertEqual(r.data["horas_maximas"], 10)
        [suya] = r.data["materias"]
        self.assertEqual((suya["materia"], suya["de_a"]), (self.calculo.pk, 2))
        r = self.cliente(self.cuenta).patch(
            f"{DOCENTES}mio/", {"no_puede": [799]}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_una_cuenta_que_no_es_de_un_empleado(self):
        self.assertEqual(
            self.cliente(self.mira).get(f"{DOCENTES}mio/").data, {"id": None}
        )
        r = self.cliente(self.mira).patch(f"{DOCENTES}mio/", {}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_quien_arma_anota_lo_de_cada_docente(self):
        ruta = f"{DOCENTES}{self.ana.pk}/"
        self.assertEqual(self.cliente().get(ruta).data["no_puede"], [])
        materias = [{"materia": self.calculo.pk, "de_a": 3}]
        r = self.cliente().patch(
            ruta, {"horas_maximas": 20, "materias": materias}, format="json"
        )
        self.assertEqual(r.data["horas_maximas"], 20)
        self.assertEqual(r.data["materias"][0]["de_a"], 3)
        self.assertEqual(
            [o["nombre"] for o in r.data["opciones"]], ["Cálculo", "Física"]
        )
        r = self.cliente(self.mira).patch(ruta, {}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_las_hojas_de_todos(self):
        ruta = f"{RUTA}hojas/"
        datos = {"periodo": PERIODO, "de": "docente"}
        self.assertEqual(self.cliente().get(ruta, datos).status_code, 404)
        self.abierto("A")
        self.da(self.ana, self.calculo, self.fisica)
        self.armar(sabado=True)
        for de in ("grupo", "docente", "salon"):
            r = self.cliente().get(ruta, {**datos, "de": de})
            self.assertEqual((r.status_code, r.content[:5]), (200, b"%PDF-"), de)

    def test_queda_en_la_bitacora(self):
        EstadoModulo.objects.update_or_create(
            clave="docentes", defaults={"activo": True}
        )
        self.cliente(self.cuenta).patch(
            f"{DOCENTES}mio/", {"no_puede": []}, format="json"
        )
        self.assertEqual(
            Evento.objects.latest("pk").accion, "Dijo a qué horas puede dar clases"
        )


class ProyeccionTest(_Armar):
    def test_cuenta_a_los_que_hoy_van_un_semestre_antes(self):
        este = semestre_de(timezone.localdate())
        for i, (semestre, carrera) in enumerate(
            [(1, "Mecatrónica")] * 3 + [(2, "Mecatrónica"), (1, "Sistemas"), (1, "")]
        ):
            Alumno.objects.create(
                matricula=str(i), nombre=f"ALUMNO {i}", carrera=carrera,
                plan="A34" if carrera else "", semestre=semestre,
            )  # fmt: skip
        Alumno.objects.create(
            matricula="9", nombre="SE FUE", carrera="Mecatrónica", plan="A34",
            semestre=1, estado=Alumno.Estado.BAJA,
        )  # fmt: skip

        def esperan(periodo):
            datos = {"plan": self.plan.pk, "periodo": periodo}
            return self.cliente().get(f"{RUTA}proyeccion/", datos).data

        self.assertEqual(
            esperan(siguiente(este)), {"semestres": {2: 3, 3: 1}, "sin_carrera": 1}
        )
        self.assertEqual(esperan(este)["semestres"], {1: 3, 2: 1})

    def test_al_abrir_los_grupos_se_reparten(self):
        semestres = [{"semestre": 1, "nombres": ["A", "B"], "alumnos": 65}]
        self.poner("grupos/", plan=self.plan.pk, periodo=PERIODO, semestres=semestres)
        self.assertEqual(
            sorted(Grupo.objects.values_list("nombre", "alumnos")),
            [("A", 33), ("B", 32)],
        )


class LoDeAntesTest(_Armar):
    def test_los_turnos_propuestos_cambian_solo_si_nadie_los_toco(self):
        Turno.objects.create(nombre="Vespertino", desde=6, hasta=12)
        Turno.objects.create(nombre="Nocturno", desde=12, hasta=17)
        Armado.objects.create(periodo=PERIODO, resultado={"horas": 8})
        M6.ajustar(apps, None)
        self.assertEqual(
            {t.nombre: (t.desde, t.hasta) for t in Turno.objects.all()},
            {"Mañana": (1, 5), "Vespertino": (7, 13), "Nocturno": (12, 17)},
        )
        self.assertEqual(Armado.objects.get().resultado, {})


class QuitarTest(_Armar):
    def test_quitar_lo_automatico_es_solo_del_semestre(self):
        self.abierto("A")
        self.armar()
        horario.quitar_lo_automatico("2031-1")
        self.assertEqual(Hora.objects.count(), 8)
