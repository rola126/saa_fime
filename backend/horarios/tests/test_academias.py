"""Las academias: quién convoca, quién va, quién fue y qué se acordó."""

from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command

from acceso.models import EstadoModulo
from comunicacion.models import EventoCalendario
from constancias.models import Empleado, Permisos
from evidencias.convocatorias import de_cada_quien
from horarios import academias
from horarios.models import Academia, Asistente, Clase, Hora, Reunion
from oficios.models import Minuta
from oficios.serializers import MinutaDetalleSerializer

from .test_horarios import DOCENTES, PERIODO, _Base

HOY = date(2027, 3, 1)  # lunes
MARTES = date(2027, 3, 2)


class AcademiasTest(_Base):
    def setUp(self):
        hoy = mock.patch("django.utils.timezone.localdate", return_value=HOY)
        hoy.start()
        self.addCleanup(hoy.stop)
        self.caro = Empleado.objects.create(expediente="3", nombre="CARO PRUEBA")
        self.cuentas = {}
        for empleado in (self.ana, self.beto, self.caro):
            cuenta = User.objects.create_user(empleado.expediente, password="x")
            Permisos.objects.create(usuario=cuenta, usa_docentes=True)
            self.cuentas[empleado] = cuenta
        r = self.poner(
            "academias/",
            periodo=PERIODO,
            nombre=" Ciencias  Básicas ",
            coordina=self.ana.pk,
            miembros=[self.beto.pk],
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.academia = Academia.objects.get()

    def de(self, empleado=None):
        return self.cliente(self.cuentas.get(empleado))

    def convocar(self, de=None, **datos):
        datos = {
            "fecha": str(MARTES),
            "desde": "12:00",
            "hasta": "13:00",
            "lugar": "Aula 3",
            "asunto": "Revisar las cartas descriptivas",
            **datos,
        }
        ruta = f"{DOCENTES}academias/{self.academia.pk}/reuniones/"
        return self.de(de or self.ana).post(ruta, datos, format="json")

    def hacer(self, que, de=None, **datos):
        ruta = f"{DOCENTES}reuniones/{Reunion.objects.latest('pk').pk}/{que}/"
        return self.de(de or self.ana).post(ruta, datos, format="json")

    def academias(self, de=None, periodo=PERIODO):
        """Las que ve alguien en un semestre."""
        ruta = f"{DOCENTES}academias/?periodo={periodo}"
        return self.de(de).get(ruta).data["academias"]

    def ver(self, de=None):
        """La última reunión, como la ve alguien."""
        [academia] = self.academias(de)
        return academia["reuniones"][-1]

    def lista(self, *fueron, de=None, acuerdos="Usar el mismo formato"):
        fueron = [e.pk for e in fueron]
        return self.hacer("lista", de, fueron=fueron, acuerdos=acuerdos)

    def test_quien_la_coordina_es_parte_y_no_hay_dos_con_el_mismo_nombre(self):
        self.assertEqual(self.academia.nombre, "Ciencias Básicas")
        self.assertCountEqual(self.academia.miembros.all(), [self.ana, self.beto])
        r = self.poner(
            "academias/", periodo=PERIODO, nombre="ciencias básicas", miembros=[]
        )
        self.assertEqual((r.status_code, list(r.data)), (400, ["nombre"]))
        # Al quitar a todos, quien coordina se queda.
        ruta = f"{DOCENTES}academias/{self.academia.pk}/"
        self.de().patch(ruta, {"miembros": []}, format="json")
        self.assertCountEqual(self.academia.miembros.all(), [self.ana])

    def test_cada_quien_ve_las_suyas_y_solo_las_arma_quien_arma_horarios(self):
        for quien, ve in ((None, 1), (self.ana, 1), (self.beto, 1), (self.caro, 0)):
            self.assertEqual(len(self.academias(quien)), ve)
        r = self.cliente(self.mira).get(f"{DOCENTES}academias/")
        self.assertEqual(len(r.data["academias"]), 1)
        ruta = f"{DOCENTES}academias/{self.academia.pk}/"
        for quien in (self.cuentas[self.ana], self.mira):
            cliente = self.cliente(quien)
            datos = {"periodo": PERIODO, "nombre": "Otra", "miembros": []}
            r = cliente.post(f"{DOCENTES}academias/", datos, format="json")
            self.assertEqual(r.status_code, 403)
            self.assertEqual(cliente.patch(ruta, datos, format="json").status_code, 403)
            self.assertEqual(cliente.delete(ruta).status_code, 403)

    def test_convoca_quien_coordina_o_quien_arma_los_horarios(self):
        for quien, codigo in (
            (self.ana, 201),
            (None, 201),
            (self.beto, 403),
            (self.caro, 404),
        ):
            cuenta = self.cuentas.get(quien, self.escolar)
            ruta = f"{DOCENTES}academias/{self.academia.pk}/reuniones/"
            datos = {
                "fecha": "2027-03-02",
                "desde": "12:00",
                "hasta": "13:00",
                "lugar": "Aula 3",
                "asunto": "Algo",
            }
            r = self.cliente(cuenta).post(ruta, datos, format="json")
            self.assertEqual(r.status_code, codigo)
        for accion in ("cancelar", "lista"):
            r = self.hacer(accion, self.beto, fueron=[self.beto.pk], acuerdos="x")
            self.assertEqual(r.status_code, 403)

    def test_ni_en_el_pasado_ni_al_reves(self):
        for datos, campo in (
            ({"fecha": "2027-02-28"}, "fecha"),
            ({"hasta": "12:00"}, "hasta"),
            ({"asunto": " "}, "asunto"),
        ):
            r = self.convocar(**datos)
            self.assertEqual((r.status_code, list(r.data)), (400, [campo]))

    def test_cada_quien_contesta_por_si_mismo(self):
        self.convocar()
        self.assertEqual(self.hacer("contestar", self.beto, va=True).status_code, 204)
        self.assertEqual(self.hacer("contestar", self.ana, va=False).status_code, 204)
        self.assertEqual(self.hacer("contestar", self.beto, va=False).status_code, 204)
        van = {p["nombre"]: p["va"] for p in self.ver()["personas"]}
        self.assertEqual(van, {"ANA PRUEBA": False, "BETO PRUEBA": False})
        self.assertIs(self.ver(self.beto)["voy"], False)
        # Ni quien no es de la academia ni quien no es docente.
        self.assertEqual(self.hacer("contestar", self.caro, va=True).status_code, 404)
        ruta = f"{DOCENTES}reuniones/{Reunion.objects.get().pk}/contestar/"
        self.academia.miembros.clear()
        r = self.cliente(self.escolar).post(ruta, {"va": True}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_si_cambia_el_dia_o_la_hora_se_vuelve_a_preguntar(self):
        self.convocar()
        self.hacer("contestar", self.beto, va=True)
        ruta = f"{DOCENTES}reuniones/{Reunion.objects.get().pk}/"
        cliente = self.de(self.ana)
        r = cliente.patch(ruta, {"lugar": "Aula 4"}, format="json")
        self.assertEqual(r.status_code, 204)
        self.assertIs(self.ver(self.beto)["voy"], True)
        cliente.patch(ruta, {"desde": "11:00"}, format="json")
        self.assertIsNone(self.ver(self.beto)["voy"])
        r = self.de(self.beto).patch(ruta, {"lugar": "x"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_la_cancelada_se_queda_a_la_vista_y_ya_no_se_contesta(self):
        self.convocar()
        self.assertEqual(self.hacer("cancelar").status_code, 204)
        [mia] = self.de(self.beto).get(f"{DOCENTES}mio/reuniones/").data
        self.assertTrue(mia["cancelada"])
        for accion, datos in (
            ("contestar", {"va": True}),
            ("cancelar", {}),
            ("lista", {"fueron": [self.ana.pk], "acuerdos": "x"}),
        ):
            self.assertEqual(self.hacer(accion, **datos).status_code, 400)

    def test_avisa_quien_da_clase_a_esa_hora_o_si_es_inhabil(self):
        grupo = self.grupo_con_clase()
        self.convocar(desde="7:30", hasta="8:00")
        self.assertEqual(
            self.ver(self.ana)["avisos"], ["BETO PRUEBA da clase a esa hora."]
        )
        # Al docente que no convoca no se le dice, y justo al salir ya no choca.
        self.assertEqual(self.ver(self.beto)["avisos"], [])
        self.convocar(desde="7:50", hasta="9:00")
        self.assertEqual(self.ver(self.ana)["avisos"], [])
        # Lo que puso el sistema y no se ha publicado todavía puede cambiar.
        grupo.horas.update(automatica=True)
        self.convocar(desde="7:00", hasta="9:00")
        self.assertEqual(self.ver(self.ana)["avisos"], [])
        EstadoModulo.objects.create(clave="comunicacion", activo=True)
        EventoCalendario.objects.create(
            titulo="Inhábil", categoria="inhabil", inicio=MARTES, fin=MARTES,
            creado_por=self.escolar,
        )  # fmt: skip
        self.assertEqual(
            self.ver(self.ana)["avisos"], ["Ese día es inhábil o de vacaciones."]
        )

    def grupo_con_clase(self) -> Clase:
        """BETO da la primera clase del martes, de 7:00 a 7:50."""
        self.materia("A1")
        self.abierto("A", periodo=PERIODO)
        clase = Clase.objects.get()
        Clase.objects.update(docente=self.beto)
        Hora.objects.create(clase=clase, dia=2, numero=1)
        return clase

    def test_al_pasar_lista_nace_su_minuta_y_se_corrige_hasta_que_la_aprueben(self):
        self.convocar(fecha=str(HOY))
        self.hacer("contestar", self.beto, va=True)
        self.assertEqual(self.lista(self.ana).status_code, 204)
        minuta = Minuta.objects.get()

        def fueron():
            return [a.nombre for a in minuta.asistentes.filter(fue=True)]

        self.assertEqual(
            (minuta.folio, minuta.tipo, fueron(), minuta.convoco),
            ("MIN-0001/2027", "academia", ["ANA PRUEBA"], "ANA PRUEBA"),
        )
        self.assertEqual(self.lista(self.beto, self.ana).status_code, 204)
        self.assertEqual(fueron(), ["ANA PRUEBA", "BETO PRUEBA"])
        self.assertTrue(minuta.puntos.exists())
        # En Oficios se le escribe, pero su lista y su hora son de la academia.
        en_oficios = MinutaDetalleSerializer(minuta, {"asistentes": []}, partial=True)
        self.assertFalse(en_oficios.is_valid())
        en_oficios = MinutaDetalleSerializer(minuta, {"resumen": "X"}, partial=True)
        self.assertTrue(en_oficios.is_valid(), en_oficios.errors)
        # Quien entra después no aparece en la que ya pasó.
        self.academia.miembros.add(self.caro)
        vista = self.ver()
        self.assertEqual((vista["folio"], len(vista["personas"])), (minuta.folio, 2))
        self.assertEqual(self.lista(self.caro).status_code, 400)
        ruta = f"{DOCENTES}reuniones/{Reunion.objects.get().pk}/minuta/"
        self.assertTrue(self.de(self.beto).get(ruta).content.startswith(b"%PDF"))
        self.assertEqual(self.hacer("cancelar").status_code, 400)
        Minuta.objects.update(estado="aprobada")
        self.assertEqual(self.lista(self.ana).status_code, 400)
        # Si la cancelan en Oficios, se hace otra.
        Minuta.objects.update(estado="cancelada")
        self.assertEqual(self.de(self.beto).get(ruta).status_code, 404)
        self.assertEqual(self.lista(self.ana).status_code, 204)
        self.assertEqual(self.ver()["folio"], "MIN-0002/2027")

    def test_no_se_pasa_lista_antes_ni_de_quien_no_es(self):
        self.convocar()
        self.assertEqual(self.lista(self.ana).status_code, 400)  # es mañana
        Reunion.objects.update(fecha=HOY)
        self.assertEqual(self.lista(self.caro).status_code, 400)
        self.assertEqual(self.lista().status_code, 400)
        self.assertEqual(self.lista(self.ana, acuerdos=" ").status_code, 400)
        self.assertFalse(Minuta.objects.exists())

    def test_haber_ido_cuenta_como_evidencia_del_ptc(self):
        for dias in (7, 0):
            self.convocar(fecha=str(HOY))
            self.lista(self.ana)
            fecha = HOY - timedelta(days=dias)
            Reunion.objects.filter(fecha=HOY).update(fecha=fecha)
        papeles = {e: de_cada_quien([e])[e.pk][0] for e in (self.ana, self.beto)}
        [papel] = papeles[self.ana]
        self.assertEqual(
            (papel.tipo, papel.nombre, papel.fecha, papel.termino, papel.de),
            (
                "colegiado",
                "Academia de Ciencias Básicas",
                HOY - timedelta(days=7),
                HOY,
                "Academias",
            ),
        )
        self.assertEqual(papeles[self.beto], [])
        hoja = academias.constancia(self.ana, self.academia)
        self.assertTrue(hoja.startswith(b"%PDF"))
        Minuta.objects.update(estado="cancelada")
        self.assertEqual(de_cada_quien([self.ana])[self.ana.pk][0], [])

    def test_cada_semestre_tiene_sus_miembros(self):
        self.poner("academias/", periodo=PERIODO, nombre="Control", miembros=[])
        nueva = {"periodo": "2027-2", "nombre": "CONTROL", "miembros": [self.caro.pk]}
        self.assertEqual(self.poner("academias/", **nueva).status_code, 201)
        ruta = f"{DOCENTES}academias/?periodo=2027-2"
        self.assertEqual(
            self.de().get(ruta).data["por_traer"],
            {"de": "Enero – junio 2027", "nombres": ["Ciencias Básicas"]},
        )
        for traidas in (1, 0):  # la segunda vez ya no hay qué traer
            r = self.poner("academias/traer/", periodo="2027-2")
            self.assertEqual(r.data, {"traidas": traidas})
        otra = Academia.objects.get(periodo="2027-2", nombre="Ciencias Básicas")
        self.assertEqual(otra.coordina, self.ana)
        r = self.de().patch(
            f"{DOCENTES}academias/{otra.pk}/",
            {"miembros": [self.caro.pk], "periodo": PERIODO},
            format="json",
        )
        self.assertEqual((r.status_code, r.data["periodo"]), (200, "2027-2"))
        self.assertCountEqual(otra.miembros.all(), [self.ana, self.caro])
        # Lo del semestre anterior queda como estaba, y cada quien ve en el que está.
        self.assertCountEqual(self.academia.miembros.all(), [self.ana, self.beto])
        self.assertEqual(len(self.academias(self.beto, "2027-2")), 1)
        vista = self.de(self.beto).get(ruta).data
        self.assertEqual([p["clave"] for p in vista["periodos"]], [PERIODO])
        self.assertEqual(vista["por_traer"], {"de": "", "nombres": []})
        vista = self.de(self.caro).get(f"{DOCENTES}academias/").data
        self.assertEqual((vista["periodo"], len(vista["academias"])), ("2027-2", 2))
        for quien in (self.ana, self.beto):
            r = self.de(quien).post(
                f"{DOCENTES}academias/traer/", {"periodo": "2028-1"}
            )
            self.assertEqual(r.status_code, 403)

    def test_se_convoca_a_los_miembros_del_semestre_de_ese_dia(self):
        r = self.convocar(fecha="2027-08-10")
        self.assertEqual((r.status_code, list(r.data)), (400, ["fecha"]))
        self.convocar(fecha="2027-07-31")
        ruta = f"{DOCENTES}reuniones/{Reunion.objects.get().pk}/"
        r = self.de(self.ana).patch(ruta, {"fecha": "2027-08-10"}, format="json")
        self.assertEqual(r.status_code, 400)
        # La de antes de empezar el semestre sí puede ser con los que entran.
        Academia.objects.update(periodo="2027-2")
        self.assertEqual(self.convocar(fecha="2027-07-31").status_code, 201)

    def test_se_empieza_con_el_semestre_que_va(self):
        def entrada(hoy, de=None):
            with mock.patch("django.utils.timezone.localdate", return_value=hoy):
                vista = self.de(de).get(f"{DOCENTES}academias/").data
            return vista["periodo"], vista["termino"]

        self.assertEqual(entrada(HOY), (PERIODO, False))
        # Al acabar diciembre, el que sigue; en agosto, el nuevo, aunque esté vacío.
        self.assertEqual(entrada(date(2026, 12, 28)), (PERIODO, False))
        self.assertEqual(entrada(date(2027, 8, 2)), ("2027-2", False))
        # El docente, el último en que estuvo.
        self.assertEqual(entrada(date(2027, 8, 2), self.beto), (PERIODO, True))
        self.assertEqual(entrada(HOY, self.caro)[0], "")

    def test_la_que_ya_tuvo_reuniones_no_se_quita(self):
        ruta = f"{DOCENTES}academias/{self.academia.pk}/"
        self.convocar()
        self.assertEqual(self.de().delete(ruta).status_code, 400)
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertFalse(Reunion.objects.exists() or Asistente.objects.exists())
        self.assertEqual(self.de().delete(ruta).status_code, 204)
