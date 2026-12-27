from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from constancias.models import (
    INTERRUPTORES,
    GrupoPermisos,
    Permisos,
    permisos_de,
)
from mantenimiento.models import Equipo, Solicitud

RUTA = "/api/mantenimiento/"


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec = User.objects.create_user("sec", password="x")
        cls.otra = User.objects.create_user("otra", password="x")
        cls.tecnico = User.objects.create_user("tec", password="x", first_name="Raúl")
        Permisos.objects.create(usuario=cls.tecnico, mantenimiento=True)

    def cliente(self, usuario):
        cliente = APIClient()
        cliente.force_authenticate(usuario)
        return cliente

    def reportar(self, usuario, **extra):
        datos = {"titulo": "No enfría", "lugar": "Aula 12", "categoria": "clima"}
        r = self.cliente(usuario).post(RUTA, {**datos, **extra}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def atender(self, usuario, pk, **datos):
        return self.cliente(usuario).post(f"{RUTA}{pk}/atender/", datos, format="json")


class MantenimientoTest(_Base):
    def test_sin_sesion_no_se_entra(self):
        self.assertEqual(APIClient().get(RUTA).status_code, 401)
        self.assertEqual(APIClient().post(f"{RUTA}1/atender/").status_code, 401)

    def test_nace_nueva_y_a_nombre_de_quien_la_reporta(self):
        datos = self.reportar(
            self.sec, estado="terminada", responsable="Yo", reportada_por="admin"
        )
        self.assertEqual((datos["estado"], datos["responsable"]), ("nueva", ""))
        self.assertEqual(datos["reportada_por"], "sec")
        self.assertEqual(datos["folio"], f"M-{datos['id']:04d}")

    def test_cada_quien_ve_lo_suyo_y_quien_atiende_ve_todo(self):
        pk = self.reportar(self.sec)["id"]
        for usuario, cuantas in ((self.sec, 1), (self.otra, 0), (self.tecnico, 1)):
            cliente = self.cliente(usuario)
            self.assertEqual(cliente.get(RUTA).data["count"], cuantas)
            estado = 200 if cuantas else 404
            self.assertEqual(cliente.get(f"{RUTA}{pk}/").status_code, estado)

    def test_la_limpieza_se_pide_y_se_ve_aparte_de_las_fallas(self):
        docente = User.objects.create_user("docente", password="x")
        propios = Permisos.objects.create(usuario=docente)
        propios.grupos.add(GrupoPermisos.objects.get(nombre="Docentes"))
        suyos = permisos_de(docente)
        dados = [campo for campo in INTERRUPTORES if getattr(suyos, campo)]
        self.assertEqual(dados, ["usa_mantenimiento"])

        pedida = self.reportar(docente, titulo="Trapear", categoria="limpieza")
        falla = self.reportar(self.sec)
        for tipo, folios in (
            ("limpieza", [pedida["folio"]]),
            ("fallas", [falla["folio"]]),
            ("", [pedida["folio"], falla["folio"]]),
        ):
            r = self.cliente(self.tecnico).get(
                RUTA, {"tipo": tipo, "estado": "abiertas"}
            )
            self.assertEqual([s["folio"] for s in r.data["results"]], folios)
        # Él sigue la suya y nada más.
        r = self.cliente(docente).get(RUTA)
        self.assertEqual([s["folio"] for s in r.data["results"]], [pedida["folio"]])

    def test_solo_la_mueve_quien_atiende(self):
        pk = self.reportar(self.sec)["id"]
        r = self.atender(self.sec, pk, estado="terminada", nota="ya")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(Solicitud.objects.get().estado, "nueva")
        for usuario in (self.tecnico, self.admin):
            r = self.atender(usuario, pk, estado="en_proceso", responsable="Raúl")
            self.assertEqual(r.status_code, 200, r.data)

    def test_cerrarla_exige_nota_y_todo_queda_en_el_historial(self):
        pk = self.reportar(self.sec)["id"]
        self.atender(self.tecnico, pk, estado="en_proceso", responsable="Clima Norte")
        for estado in ("terminada", "descartada"):
            r = self.atender(self.tecnico, pk, estado=estado, nota="  ")
            self.assertEqual((r.status_code, list(r.data)), (400, ["nota"]))
        r = self.atender(
            self.tecnico,
            pk,
            estado="terminada",
            responsable="Clima Norte",
            nota="Se cambió el capacitor.",
        )
        self.assertEqual((r.data["estado"], r.data["responsable"]),
                         ("terminada", "Clima Norte"))  # fmt: skip
        self.assertEqual(
            [(a["estado"], a["nota"], a["usuario"]) for a in r.data["avances"]],
            [
                ("en_proceso", "", "Raúl"),
                ("terminada", "Se cambió el capacitor.", "Raúl"),
            ],
        )

    def test_abiertas_con_lo_urgente_y_lo_mas_viejo_primero(self):
        vieja = self.reportar(self.sec)["id"]
        nueva = self.reportar(self.sec)["id"]
        urgente = self.reportar(self.sec, urgente=True, lugar="Laboratorio")["id"]
        cerrada = self.reportar(self.sec)["id"]
        self.atender(self.admin, cerrada, estado="descartada", nota="Repetida")

        def ids(consulta):
            datos = self.cliente(self.admin).get(f"{RUTA}?{consulta}").data
            return [s["id"] for s in datos["results"]]

        self.assertEqual(ids("estado=abiertas"), [urgente, vieja, nueva])
        self.assertEqual(ids("estado=cerradas"), [cerrada])
        self.assertEqual(ids("q=laborat"), [urgente])
        self.assertEqual(len(ids("")), 4)


class EquipoTest(_Base):
    """Se reporta en su equipo; por eso se sabe qué sirve y cuánto ha costado."""

    EQUIPOS = f"{RUTA}equipos/"

    def equipo(self, nombre="Torno", lugar="Taller de máquinas", **extra):
        datos = {"nombre": nombre, "lugar": lugar, **extra}
        r = self.cliente(self.tecnico).post(self.EQUIPOS, datos, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data["id"]

    def ver(self, pk, usuario=None):
        return self.cliente(usuario or self.tecnico).get(f"{self.EQUIPOS}{pk}/").data

    def hay(self, consulta=""):
        r = self.cliente(self.tecnico).get(f"{self.EQUIPOS}?{consulta}")
        return [e["nombre"] for e in r.data["results"]]

    def mover(self, pk, accion, usuario=None, **datos):
        ruta = f"{self.EQUIPOS}{pk}/{accion}/"
        return self.cliente(usuario or self.tecnico).post(ruta, datos, format="json")

    def test_esta_por_reparar_mientras_tenga_una_falla_abierta(self):
        self.equipo("Fresadora")
        pk = self.equipo(falla="No prende")
        self.assertEqual(self.hay("estado=por_reparar"), ["Torno"])
        r = self.cliente(self.tecnico).get(f"{RUTA}?q=torno")
        self.assertEqual([f["titulo"] for f in r.data["results"]], ["No prende"])
        self.assertEqual(self.hay("estado=sirve"), ["Fresadora"])
        falla = self.ver(pk)["fallas"][0]
        self.assertEqual(
            (falla["titulo"], falla["lugar"], falla["equipo_nombre"]),
            ("No prende", "Taller de máquinas", "Torno"),
        )
        for costo, estado in (("350.50", "en_proceso"), ("100", "terminada")):
            r = self.atender(
                self.tecnico, falla["id"], estado=estado, nota="Fusible", costo=costo
            )
            self.assertEqual(r.status_code, 200, r.data)
        visto = self.ver(pk)
        self.assertEqual((visto["por_reparar"], visto["gastado"]), (False, "450.50"))
        r = self.atender(self.tecnico, falla["id"], estado="en_proceso", costo="-1")
        self.assertEqual((r.status_code, list(r.data)), (400, ["costo"]))

    def test_quien_solo_reporta_lo_consulta_pero_no_lo_lleva(self):
        pk = self.equipo()
        falla = self.reportar(self.sec, equipo=pk)
        self.atender(self.tecnico, falla["id"], estado="en_proceso", costo="80")
        visto = self.ver(pk, self.sec)
        self.assertEqual((visto["por_reparar"], visto["fallas"]), (True, []))
        self.assertNotIn("gastado", visto)
        suya = self.cliente(self.sec).get(f"{RUTA}{falla['id']}/").data
        self.assertNotIn("costo", suya["avances"][0])
        cliente = self.cliente(self.sec)
        otro = {"nombre": "Otro", "lugar": "Aquí"}
        for r in (
            cliente.post(self.EQUIPOS, otro, format="json"),
            cliente.patch(f"{self.EQUIPOS}{pk}/", otro, format="json"),
            cliente.get(f"{self.EQUIPOS}resumen/"),
            self.mover(pk, "baja", self.sec, motivo="Ya no"),
            self.mover(pk, "alta", self.sec),
        ):
            self.assertEqual(r.status_code, 403)

    def test_de_baja_se_dice_por_que_y_ya_no_se_reporta(self):
        pk = self.equipo(falla="Se quemó")
        self.assertEqual(self.mover(pk, "baja", motivo=" ").status_code, 400)
        r = self.mover(pk, "baja", motivo="Sale más caro repararlo")
        self.assertEqual((r.status_code, r.data["por_reparar"]), (200, False))
        self.assertEqual(r.data["fallas"][0]["estado"], "descartada")
        nota = Solicitud.objects.get().avances.get().nota
        self.assertEqual(nota, "El equipo se dio de baja: Sale más caro repararlo")
        self.assertEqual((self.hay(), self.hay("estado=baja")), ([], ["Torno"]))
        falla = {"titulo": "x", "lugar": "y", "categoria": "otro", "equipo": pk}
        r = self.cliente(self.sec).post(RUTA, falla, format="json")
        self.assertEqual((r.status_code, list(r.data)), (400, ["equipo"]))
        r = self.mover(pk, "alta")
        self.assertEqual((r.data["baja"], r.data["motivo_baja"]), (None, ""))
        self.assertEqual(self.hay(), ["Torno"])

    def test_el_numero_no_se_repite_y_el_taller_se_escribe_igual(self):
        pk = self.equipo(numero="UA-100")
        self.equipo("Sin número"), self.equipo("Otro sin número")
        datos = {"nombre": "Copia", "lugar": "x", "numero": "ua-100"}
        r = self.cliente(self.tecnico).post(self.EQUIPOS, datos, format="json")
        self.assertEqual((r.status_code, list(r.data)), (400, ["numero"]))
        ruta = f"{self.EQUIPOS}{pk}/"
        cambio = {"numero": "UA-100", "lugar": "taller  de MÁQUINAS", "falla": "x"}
        r = self.cliente(self.tecnico).patch(ruta, cambio, format="json")
        self.assertEqual((r.status_code, r.data["por_reparar"]), (200, False), r.data)
        lugares = Equipo.objects.values_list("lugar", flat=True).distinct().order_by()
        self.assertEqual(list(lugares), ["Taller de máquinas"])
        solo = f"{self.EQUIPOS}{self.equipo('Prensa', 'soldadura')}/"
        r = self.cliente(self.tecnico).patch(
            solo, {"lugar": "Soldadura"}, format="json"
        )
        self.assertEqual(r.data["lugar"], "Soldadura")

    def test_busca_y_resume_por_taller(self):
        self.equipo(materias="Manufactura", numero="UA-7", marca="Titan 1440")
        self.equipo("Osciloscopio", "Laboratorio de electrónica", falla="Sin punta")
        self.equipo("Multímetro", "Laboratorio de electrónica")
        for consulta in ("q=MANUFACTURA", "q=ua-7", "q=titan", "q=torno maquinas"):
            with self.subTest(consulta):
                esperado = [] if "torno" in consulta else ["Torno"]
                self.assertEqual(self.hay(consulta), esperado)
        self.assertEqual(self.hay("lugar=Laboratorio de electrónica&estado=sirve"),
                         ["Multímetro"])  # fmt: skip
        r = self.cliente(self.tecnico).get(f"{self.EQUIPOS}resumen/")
        self.assertEqual(
            r.data,
            [
                {
                    "lugar": "Laboratorio de electrónica",
                    "total": 2,
                    "por_reparar": 1,
                    "gastado": "0.00",
                },
                {
                    "lugar": "Taller de máquinas",
                    "total": 1,
                    "por_reparar": 0,
                    "gastado": "0.00",
                },
            ],
        )
