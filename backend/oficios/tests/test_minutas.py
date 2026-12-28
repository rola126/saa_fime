"""Las juntas: convocar, contestar, levantar la minuta y cerrarla."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from constancias.models import Empleado, Permisos
from oficios.models import Acuerdo, Minuta

RUTA = "/api/oficios/minutas/"
ACUERDOS = "/api/oficios/acuerdos/"


class MinutasTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        EstadoModulo.objects.update_or_create(
            clave="oficios", defaults={"activo": True}
        )
        cls.gestor = User.objects.create_user("gestor", password="x")
        Permisos.objects.create(
            usuario=cls.gestor, usa_oficios=True, maneja_oficios=True
        )
        cls.cuentas = {}
        cls.gente = {}
        for clave, nombre in (("e1", "ANA PRUEBA"), ("e2", "BETO PRUEBA")):
            cls.cuentas[clave] = User.objects.create_user(clave, password="x")
            Permisos.objects.create(usuario=cls.cuentas[clave], usa_oficios=True)
            # Su usuario es su número de expediente, aunque cambien las mayúsculas.
            cls.gente[clave] = Empleado.objects.create(
                expediente=clave.upper(), nombre=nombre
            )
        cls.hoy = timezone.localdate()

    def de(self, usuario=None):
        cliente = APIClient()
        token = RefreshToken.for_user(usuario or self.gestor).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def crear(self, **mas):
        datos = {
            "titulo": "Junta semanal", "fecha": str(self.hoy), "hora_inicio": "10:00",
            "hora_fin": "11:00", "lugar": "Sala",
            "asistentes": [{"empleado": self.gente["e1"].pk, "fue": True}],
            "puntos": [{"titulo": "Talleres"}, {"titulo": "Avisos"}], **mas,
        }  # fmt: skip
        return self.de().post(RUTA, datos, format="json")

    def accion(self, pk, que, usuario=None, **datos):
        return self.de(usuario).post(f"{RUTA}{pk}/{que}/", datos, format="json")

    def cambiar(self, pk, **datos):
        return self.de().patch(f"{RUTA}{pk}/", datos, format="json")

    def acordar(self, minuta, **mas):
        datos = {"minuta": minuta, "descripcion": "Revisar", **mas}
        return self.de().post(ACUERDOS, datos, format="json")

    def test_cada_quien_ve_solo_las_suyas(self):
        suya = self.crear().data["id"]
        for quien, cuantas, estado in (("e1", 1, 200), ("e2", 0, 404)):
            cliente = self.de(self.cuentas[quien])
            self.assertEqual(cliente.get(RUTA).data["count"], cuantas)
            for ruta in (f"{RUTA}{suya}/", f"{RUTA}{suya}/pdf/"):
                self.assertEqual(cliente.get(ruta).status_code, estado)
        self.acordar(suya)
        e2 = self.de(self.cuentas["e2"])
        self.assertEqual(e2.get(ACUERDOS).data["count"], 0)
        resumen = e2.get("/api/oficios/resumen/").data
        self.assertEqual(
            (resumen["acuerdos_pendientes"], resumen["minutas_anio"]), (0, 0)
        )
        self.assertEqual(e2.get("/api/buscar/?q=semanal").data["resultados"], [])
        self.assertEqual(e2.get("/api/oficios/opciones/").data["empleados"], [])
        # Con un acuerdo a su nombre ya la ve, pero no la cambia.
        self.acordar(suya, responsable=self.cuentas["e2"].pk)
        self.assertEqual(e2.get(RUTA).data["count"], 1)
        r = e2.patch(f"{RUTA}{suya}/", {"titulo": "Otra"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_quien_no_fue_no_ve_la_minuta(self):
        gente = [{"empleado": self.gente["e1"].pk, "fue": False}]
        self.crear(asistentes=gente)
        ana = self.de(self.cuentas["e1"])
        self.assertEqual(ana.get(RUTA).data["count"], 0)
        # Antes de la junta sí: tiene que contestar.
        self.crear(asistentes=gente, convocar=True)
        self.assertEqual(ana.get(RUTA).data["count"], 1)

    def test_se_corrige_y_los_puntos_conservan_sus_acuerdos(self):
        m = self.crear().data
        uno, dos = m["puntos"]
        self.acordar(m["id"], punto=dos["id"])
        r = self.cambiar(
            m["id"],
            puntos=[{**dos, "desarrollo": "Se leyó"}, {"titulo": "Nuevo"}],
            asistentes=[
                {"empleado": self.gente["e2"].pk, "fue": True},
                {"nombre": "Invitado", "fue": False},
            ],
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([p["titulo"] for p in r.data["puntos"]], ["Avisos", "Nuevo"])
        self.assertEqual(r.data["acuerdos"][0]["punto"], dos["id"])
        self.assertEqual(
            [(a["nombre"], a["fue"]) for a in r.data["asistentes"]],
            [("BETO PRUEBA", True), ("Invitado", False)],
        )
        otra = self.crear().data
        for mal in (
            {"asistentes": [{"fue": True}]},
            {"asistentes": [{"empleado": self.gente["e1"].pk}] * 2},
            {"fecha": str(self.hoy.replace(year=self.hoy.year - 1, day=1))},
        ):
            self.assertEqual(self.cambiar(otra["id"], **mal).status_code, 400, mal)
        # El punto de otra junta no se roba ni se usa.
        r = self.cambiar(otra["id"], puntos=[{"id": dos["id"], "titulo": "Ajeno"}])
        self.assertNotEqual(r.data["puntos"][0]["id"], dos["id"])
        self.assertEqual(self.acordar(otra["id"], punto=dos["id"]).status_code, 400)

    def test_aprobada_solo_se_mueve_el_avance(self):
        pk = self.crear().data["id"]
        acuerdo = f"{ACUERDOS}{self.acordar(pk).data['id']}/"
        self.assertEqual(self.accion(pk, "aprobar").status_code, 200)
        self.assertEqual(self.accion(pk, "aprobar").status_code, 400)
        self.assertEqual(self.cambiar(pk, titulo="Otra").status_code, 400)
        self.assertEqual(self.acordar(pk).status_code, 400)
        self.assertEqual(self.de().delete(acuerdo).status_code, 400)
        cambio = {"descripcion": "Otra cosa", "estado": "cumplido"}
        r = self.de().patch(acuerdo, cambio, format="json")
        self.assertEqual(
            (r.data["descripcion"], r.data["estado"]), ("Revisar", "cumplido")
        )

    def test_al_cancelarla_ya_no_se_pide_lo_pendiente(self):
        pk = self.crear().data["id"]
        self.acordar(pk)
        self.assertEqual(self.accion(pk, "cancelar").status_code, 200)
        self.assertEqual(Acuerdo.objects.get().estado, "cancelado")

    def test_se_convoca_se_contesta_y_se_levanta(self):
        maniana = self.hoy + timedelta(days=1)
        for falta in ({"lugar": ""}, {"hora_fin": None}, {"asistentes": []},
                      {"fecha": str(self.hoy - timedelta(days=1))}):  # fmt: skip
            r = self.crear(**{"convocar": True, "fecha": str(maniana), **falta})
            self.assertEqual((r.status_code, list(r.data)), (400, list(falta)))
        gente = [{"empleado": e.pk} for e in self.gente.values()]
        m = self.crear(convocar=True, asistentes=gente).data
        self.assertEqual(m["estado"], "convocada")
        pk = m["id"]
        ana, beto = self.cuentas.values()
        [mia] = self.de(ana).get(f"{RUTA}proximas/").data
        self.assertEqual((mia["voy"], mia["asunto"]), (None, "• Talleres\n• Avisos"))
        self.assertEqual(self.accion(pk, "contestar", ana, va=True).status_code, 204)
        self.assertEqual(self.accion(pk, "contestar", beto, va=False).status_code, 204)
        self.assertEqual(self.accion(pk, "contestar", va=True).status_code, 400)
        self.assertEqual(self.acordar(pk).status_code, 400)
        self.assertEqual(self.accion(pk, "aprobar").status_code, 400)
        pdf = self.de(ana).get(f"{RUTA}{pk}/pdf/")
        self.assertEqual(pdf.content[:5], b"%PDF-")
        # Corregir el lugar no borra lo contestado; cambiar el día, sí.
        r = self.cambiar(pk, lugar="Auditorio", asistentes=gente)
        self.assertEqual([a["va"] for a in r.data["asistentes"]], [True, False])
        r = self.accion(pk, "levantar")
        self.assertEqual(r.data["estado"], "borrador")
        self.assertEqual([a["fue"] for a in r.data["asistentes"]], [True, False])
        self.assertEqual(self.de(ana).get(f"{RUTA}proximas/").data, [])

    def test_lleva_asunto_comentarios_y_de_cual_es_continuacion(self):
        antes = self.crear(titulo="La de antes", tipo="consejo").data["id"]
        self.acordar(antes, descripcion="Quedó abierto")
        m = self.crear(
            convocar=True, asunto="Arranque", comentarios="Traer <lista>",
            continua_de=antes,
        ).data  # fmt: skip
        # Trae lo pendiente de la que continúa, aunque sea de otro tipo.
        self.assertEqual(len(m["pendientes"]), 1)
        self.assertIn("La de antes", m["continua_de_texto"])
        ana = self.de(self.cuentas["e1"])
        [mia] = ana.get(f"{RUTA}proximas/").data
        for dice in ("Arranque", "• Avisos", "Traer <lista>", "La de antes"):
            self.assertIn(dice, mia["asunto"])
        self.assertEqual(ana.get(f"{RUTA}{m['id']}/pdf/").status_code, 200)
        juntas = self.de().get("/api/oficios/opciones/").data["juntas"]
        self.assertEqual([j["id"] for j in juntas], [antes])
        self.assertEqual(ana.get("/api/oficios/opciones/").data["juntas"], [])
        # Ni una que no se ha hecho, ni ella misma.
        self.assertEqual(self.crear(continua_de=m["id"]).status_code, 400)
        self.assertEqual(self.cambiar(antes, continua_de=antes).status_code, 400)

    def test_en_varias_hojas_se_repite_el_titulo_y_van_numeradas(self):
        def pie_y_titulo(**mas):
            """Lo que se dibuja fuera del texto: números de hoja y título repetido."""
            pk = self.crear(**mas).data["id"]
            lienzo = "oficios.pdf._LienzoOficio."
            with (
                mock.patch(lienzo + "drawRightString") as numeros,
                mock.patch(lienzo + "drawString") as titulos,
            ):
                self.assertEqual(self.de().get(f"{RUTA}{pk}/pdf/").status_code, 200)
            return tuple(
                [c.args[2] for c in m.call_args_list] for m in (numeros, titulos)
            )

        self.assertEqual(pie_y_titulo(), ([], []))
        numeros, titulos = pie_y_titulo(titulo="Junta " * 33, resumen="Dicho.\n" * 90)
        total = len(numeros)
        self.assertGreater(total, 1)
        esperado = [f"Página {n} de {total}" for n in range(1, total + 1)]
        self.assertEqual(numeros, esperado)
        self.assertEqual(len(titulos), total - 1)  # en la primera ya va en grande
        self.assertTrue(titulos[0].startswith("Minuta MIN-0002/"))
        self.assertTrue(titulos[0].endswith("…"))

    def test_si_cambia_el_dia_se_vuelve_a_preguntar(self):
        pk = self.crear(convocar=True).data["id"]
        self.accion(pk, "contestar", self.cuentas["e1"], va=True)
        maniana = Minuta.objects.get().fecha + timedelta(days=1)
        if maniana.year != self.hoy.year:
            self.skipTest("Mañana ya es otro año y el folio no cambia de año.")
        r = self.cambiar(pk, fecha=str(maniana))
        self.assertIsNone(r.data["asistentes"][0]["va"])
        self.assertEqual(self.accion(pk, "levantar").status_code, 400)

    def test_trae_lo_pendiente_de_juntas_anteriores_del_mismo_tipo(self):
        for titulo, tipo in (("Una", "direccion"), ("Otra", "consejo")):
            pk = self.crear(titulo=titulo, tipo=tipo).data["id"]
            self.acordar(pk, descripcion=f"De {titulo}")
            hecho = self.acordar(pk, descripcion="Ya").data["id"]
            Acuerdo.objects.filter(pk=hecho).update(estado="cumplido")
        nueva = self.crear().data
        self.assertEqual([a["descripcion"] for a in nueva["pendientes"]], ["De Una"])
        r = self.de(self.cuentas["e1"]).get(f"{RUTA}{nueva['id']}/")
        self.assertEqual(r.data["pendientes"], [])
        # Ya aprobada no se trae nada.
        self.assertEqual(self.accion(nueva["id"], "aprobar").data["pendientes"], [])

    def test_la_lista_es_ligera_y_no_consulta_de_mas(self):
        cliente, cuantas = self.de(), []
        for nuevas in (1, 5):
            for _ in range(nuevas):
                self.acordar(self.crear().data["id"])
            with CaptureQueriesContext(connection) as consultas:
                lista = cliente.get(RUTA).data["results"]
            cuantas.append(len(consultas))
        self.assertEqual(cuantas[0], cuantas[1])
        self.assertFalse({"resumen", "asistentes", "puntos"} & set(lista[0]))
