from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from constancias.models import Permisos
from mantenimiento.models import Solicitud

RUTA = "/api/mantenimiento/"


class MantenimientoTest(TestCase):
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
