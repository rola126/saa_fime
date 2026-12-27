from datetime import date, timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from acceso.models import Evento
from constancias.models import GrupoPermisos, Permisos
from mantenimiento import rutinas
from mantenimiento.models import Equipo, Revision, Rutina, Solicitud

from .test_mantenimiento import RUTA, _Base

RUTINAS = f"{RUTA}rutinas/"


class RutinasTest(_Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.docente = User.objects.create_user("doc", password="x", first_name="Laura")
        propios = Permisos.objects.create(usuario=cls.docente)
        propios.grupos.add(GrupoPermisos.objects.get(nombre="Docentes"))
        cls.torno = Equipo.objects.create(nombre="Torno", lugar="Taller de máquinas")
        cls.hoy = timezone.localdate()

    def programar(self, codigo=201, usuario=None, **extra):
        datos = {
            "titulo": "Limpiar y revisar",
            "lugar": "Laboratorio 1",
            "categoria": "laboratorio",
            "puntos": " Guarda puesta \n\nCables  sanos\nCables sanos",
            "cada": 7,
            "toca": self.hoy,
            "quien": self.docente.pk,
            **extra,
        }
        cliente = self.cliente(usuario or self.tecnico)
        r = cliente.post(RUTINAS, datos, format="json")
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def hacer(self, rutina, usuario=None, **datos):
        cliente = self.cliente(usuario or self.docente)
        datos = {"toca": rutina["toca"], **datos}
        return cliente.post(f"{RUTINAS}{rutina['id']}/hacer/", datos, format="json")

    def lista(self, usuario, **filtros):
        r = self.cliente(usuario).get(RUTINAS, filtros)
        return [x["titulo"] for x in r.data["results"]]

    def test_la_programa_quien_atiende_y_la_ve_a_quien_le_toca(self):
        suya = self.programar()
        self.assertEqual(suya["puntos"], "Guarda puesta\nCables sanos")
        self.assertEqual(
            (suya["quien_nombre"], suya["cada_texto"]), ("Laura", "Cada semana")
        )
        self.programar(
            titulo="Extintores", quien=None, toca=self.hoy + timedelta(days=9)
        )
        self.programar(403, self.docente)
        for ruta in ("resumen", "personas"):
            r = self.cliente(self.docente).get(f"{RUTINAS}{ruta}/")
            self.assertEqual(r.status_code, 403)
        r = self.cliente(self.docente).patch(
            f"{RUTINAS}{suya['id']}/", {"cada": 1}, format="json"
        )
        self.assertEqual(r.status_code, 403)

        self.assertEqual(self.lista(self.tecnico), ["Limpiar y revisar", "Extintores"])
        self.assertEqual(
            self.lista(self.tecnico, estado="tocan"), ["Limpiar y revisar"]
        )
        self.assertEqual(self.lista(self.tecnico, q="laura"), ["Limpiar y revisar"])
        self.assertEqual(self.lista(self.docente), ["Limpiar y revisar"])
        self.assertEqual(self.lista(self.sec), [])
        self.assertEqual(self.hacer(suya, self.sec).status_code, 404)
        # Se le encarga a quien puede entrar al módulo.
        r = self.cliente(self.tecnico).get(f"{RUTINAS}personas/")
        self.assertEqual([p["nombre"] for p in r.data], ["admin", "Laura"])

    def test_no_nace_atrasada_ni_sin_que_revisar(self):
        ayer = self.hoy - timedelta(days=1)
        for mal in (
            {"toca": ayer},
            {"puntos": " \n "},
            {"puntos": "x" * 121},
            {"cada": 5},
        ):
            self.assertEqual(list(self.programar(400, **mal)), list(mal))
        # Pero la que ya va atrasada sí se puede corregir.
        rutina = self.programar()
        Rutina.objects.update(toca=ayer)
        cambio = {"toca": ayer, "titulo": "Otra"}
        r = self.cliente(self.tecnico).patch(
            f"{RUTINAS}{rutina['id']}/", cambio, format="json"
        )
        self.assertEqual(r.status_code, 200, r.data)

    def test_al_hacerla_se_programa_la_siguiente_una_sola_vez(self):
        rutina = self.programar()
        r = self.hacer(rutina, nota="Todo bien")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["toca"], str(rutinas.siguiente(self.hoy, 7)))
        self.assertEqual(r.data["revisiones"][0]["nota"], "Todo bien")
        self.assertEqual(r.data["reportadas"], [])
        self.assertEqual(
            Evento.objects.first().accion, "Hizo una rutina de mantenimiento"
        )
        # Dos toques al botón, o dos personas a la vez.
        self.assertEqual(self.hacer(rutina).status_code, 400)
        self.assertEqual(Revision.objects.count(), 1)

    def test_si_cae_en_fin_de_semana_pasa_al_lunes(self):
        viernes = date(2027, 1, 15)
        self.assertEqual(rutinas.siguiente(viernes, 1), date(2027, 1, 18))
        self.assertEqual(rutinas.siguiente(viernes, 7), date(2027, 1, 22))
        self.assertEqual(rutinas.siguiente(viernes, 30), date(2027, 2, 15))

    def test_lo_que_sale_mal_queda_reportado_y_no_se_repite(self):
        rutina = self.programar(equipo=self.torno.pk, lugar="Otro", cada=1)
        self.assertEqual(rutina["lugar"], "Taller de máquinas")
        mal = {"punto": "Guarda puesta", "falla": "Falta la guarda", "urgente": True}
        # Lo que no es de la rutina, o no dice qué tiene, no guarda nada.
        for otro in ({"punto": "Inventado"}, {"falla": ""}):
            self.assertEqual(self.hacer(rutina, mal=[{**mal, **otro}]).status_code, 400)
        self.assertEqual(Rutina.objects.get().toca, self.hoy)

        r = self.hacer(rutina, mal=[mal])
        falla = Solicitud.objects.get()
        self.assertEqual(r.data["reportadas"], [falla.folio])
        self.assertEqual(
            (falla.titulo, falla.equipo, falla.categoria, falla.urgente),
            ("Falta la guarda", self.torno, "laboratorio", True),
        )
        self.assertEqual(falla.reportada_por, self.docente)
        self.assertEqual(
            r.data["fallas"], [{"punto": "Guarda puesta", "folio": falla.folio}]
        )
        # Mañana sigue mal: no se reporta otra vez, ni hay que volver a escribirlo.
        r = self.hacer(r.data, mal=[{"punto": "Guarda puesta"}])
        self.assertEqual((r.status_code, r.data["reportadas"]), (200, []))
        self.assertEqual(r.data["revisiones"][0]["mal"], "Guarda puesta")
        # Se arregló y volvió a fallar: es otra.
        self.atender(self.tecnico, falla.pk, estado="terminada", nota="Puesta")
        self.assertEqual(len(self.hacer(r.data, mal=[mal]).data["reportadas"]), 1)

    def test_lo_que_se_descubre_al_limpiar_es_una_falla(self):
        rutina = self.programar(categoria="limpieza")
        self.hacer(rutina, mal=[{"punto": "Cables sanos", "falla": "Uno pelado"}])
        self.assertEqual(Solicitud.objects.get().categoria, "otro")

    def test_pausada_o_con_el_equipo_de_baja_no_toca(self):
        rutina = self.programar(equipo=self.torno.pk)
        uno, tecnico = f"{RUTINAS}{rutina['id']}/", self.cliente(self.tecnico)
        torno = f"{RUTA}equipos/{self.torno.pk}/"
        tecnico.patch(torno, {"lugar": "Taller 2"}, format="json")
        self.assertEqual(Rutina.objects.get().lugar, "Taller 2")
        tecnico.post(f"{torno}baja/", {"motivo": "Se vendió"}, format="json")
        self.assertEqual(self.lista(self.docente, estado="tocan"), [])
        self.assertEqual(len(self.lista(self.docente, estado="pausadas")), 1)
        self.assertEqual(self.hacer(rutina).status_code, 400)
        tecnico.post(f"{torno}alta/")
        self.assertEqual(len(self.lista(self.docente, estado="tocan")), 1)

        tecnico.patch(uno, {"activa": False}, format="json")
        self.assertEqual(self.lista(self.tecnico), [])
        self.assertEqual(self.hacer(rutina).status_code, 400)
        # Al volver a programarla, no sale atrasada por lo que estuvo pausada.
        Rutina.objects.update(toca=self.hoy - timedelta(days=60))
        r = tecnico.patch(uno, {"activa": True}, format="json")
        self.assertEqual(r.data["toca"], str(self.hoy))

    def test_el_resumen_dice_que_tanto_se_hacen_a_tiempo(self):
        def dia(hace):
            return self.hoy - timedelta(days=hace)

        semanal = Rutina.objects.get(pk=self.programar()["id"])
        self.programar(titulo="Otra", lugar="LABORATORIO 1", quien=None)
        self.programar(lugar="Aula 3", quien=None)
        for tocaba, hecha in ((14, 14), (21, 21), (28, 26), (90, 90)):
            v = semanal.revisiones.create(tocaba=dia(tocaba), usuario=self.docente)
            Revision.objects.filter(pk=v.pk).update(
                fecha=timezone.now() - timedelta(days=hecha)
            )
        Rutina.objects.filter(pk=semanal.pk).update(toca=dia(7))
        r = self.cliente(self.tecnico).get(f"{RUTINAS}resumen/")
        # Dos a tiempo, una dos días tarde y la que tocaba hace una semana.
        self.assertEqual(
            r.data,
            [
                {"lugar": "Aula 3", "total": 1, "atrasadas": 0, "a_tiempo": None},
                {"lugar": "Laboratorio 1", "total": 2, "atrasadas": 1, "a_tiempo": 50},
            ],
        )
