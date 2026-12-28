"""Pruebas del módulo de reservas de espacios y recursos."""

from datetime import date, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from comunicacion.models import EventoCalendario
from constancias.models import Carrera, Permisos, PlanEstudios
from constancias.periodos import semestre_de
from horarios.models import Clase, Grupo, Hora, Materia, Salon
from reservas.models import Recurso, Reserva

User = get_user_model()


def _lunes_proximo(hoy: date | None = None) -> date:
    base = hoy or timezone.localdate()
    dias = (7 - base.weekday()) % 7
    if dias == 0:
        dias = 7
    return base + timedelta(days=dias)


class ReservasAPITest(TestCase):
    """Reglas, permisos, choques con Horarios, PDF, Excel e integraciones."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin_res", password="x", is_staff=True
        )
        cls.gestor = User.objects.create_user(
            username="gestor_res", password="x", first_name="Ana", last_name="Ruiz"
        )
        Permisos.objects.create(
            usuario=cls.gestor, usa_reservas=True, maneja_reservas=True
        )
        cls.usuario = User.objects.create_user(
            username="docente_res", password="x", first_name="Luis", last_name="Mena"
        )
        Permisos.objects.create(usuario=cls.usuario, usa_reservas=True)
        cls.sin_permiso = User.objects.create_user(username="otro_res", password="x")
        cls.salon = Salon.objects.create(
            nombre="Aula 101-RES", tipo=Salon.Tipo.AULA, lugares=35
        )
        cls.carrera, _ = Carrera.objects.get_or_create(
            nombre="Ingeniería Mecatrónica", defaults={"siglas": "IMTC"}
        )
        cls.plan, _ = PlanEstudios.objects.get_or_create(
            carrera=cls.carrera,
            clave="RES-26",
            defaults={"duracion_semestres": 9},
        )
        cls.materia = Materia.objects.create(
            plan=cls.plan,
            clave="MAT-RES",
            nombre="Circuitos Eléctricos",
            semestre=3,
            horas_teoria=3,
            horas_practica=0,
        )

    def _encender(self, *claves: str):
        for clave in claves:
            EstadoModulo.objects.update_or_create(
                clave=clave, defaults={"activo": True}
            )

    def _cli(self, usuario) -> APIClient:
        cli = APIClient()
        token = str(RefreshToken.for_user(usuario).access_token)
        cli.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cli

    def test_siembra_cuatro_recursos_iniciales(self):
        nombres = set(Recurso.objects.values_list("nombre", flat=True))
        self.assertTrue(
            {
                "Auditorio FIME",
                "Sala de juntas Dirección",
                "Proyector portátil 1",
                "Equipo de sonido portátil",
            }.issubset(nombres)
        )

    def test_modulo_apagado_y_permisos_con_jwt(self):
        EstadoModulo.objects.update_or_create(
            clave="reservas", defaults={"activo": False}
        )
        r = self._cli(self.admin).get("/api/reservas/reservas/")
        self.assertEqual(r.status_code, 403)

        self._encender("reservas")
        r = self._cli(self.sin_permiso).get("/api/reservas/reservas/")
        self.assertEqual(r.status_code, 403)

        r = self._cli(self.usuario).post(
            "/api/reservas/recursos/",
            {"nombre": "Sala X", "tipo": "espacio"},
            format="json",
        )
        self.assertEqual(r.status_code, 403)

        r = self._cli(self.usuario).get("/api/reservas/reservas/excel/")
        self.assertEqual(r.status_code, 403)

    def test_disponibilidad_y_choque_con_clase_e_inhabil(self):
        self._encender("reservas", "horarios", "comunicacion")
        lunes = _lunes_proximo()
        periodo = f"{lunes.year}-1V" if lunes.month == 7 else semestre_de(lunes)
        grupo = Grupo.objects.create(
            periodo=periodo, plan=self.plan, semestre=3, nombre="A", alumnos=30
        )
        clase = Clase.objects.create(grupo=grupo, materia=self.materia)
        # Clase 2 = 07:50 a 08:40 (lunes = dia 1)
        Hora.objects.create(
            clase=clase, dia=1, numero=2, salon=self.salon, automatica=False
        )
        espacio = Recurso.objects.create(
            nombre="Aula Vinculada RES",
            tipo=Recurso.Tipo.ESPACIO,
            salon=self.salon,
            capacidad=35,
            requiere_autorizacion=True,
        )

        cli = self._cli(self.usuario)
        disp = cli.get(
            f"/api/reservas/disponibilidad/?recurso={espacio.pk}&fecha={lunes}"
        )
        self.assertEqual(disp.status_code, 200)
        self.assertFalse(disp.data["es_inhabil"])
        self.assertEqual(len(disp.data["ocupados"]), 1)
        self.assertEqual(disp.data["ocupados"][0]["inicio"], "07:50")
        self.assertEqual(disp.data["ocupados"][0]["fin"], "08:40")

        # Empalme con la clase -> 400
        choque = cli.post(
            "/api/reservas/reservas/",
            {
                "recurso": espacio.pk,
                "fecha": str(lunes),
                "hora_inicio": "08:00",
                "hora_fin": "09:00",
                "motivo": "Asesoría grupal",
            },
            format="json",
        )
        self.assertEqual(choque.status_code, 400)
        self.assertIn("Circuitos Eléctricos", str(choque.data))

        # Pegada sin empalme -> 201 pendiente
        ok = cli.post(
            "/api/reservas/reservas/",
            {
                "recurso": espacio.pk,
                "fecha": str(lunes),
                "hora_inicio": "08:40",
                "hora_fin": "09:40",
                "motivo": "Asesoría sin choque",
                "asistentes": 20,
            },
            format="json",
        )
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertEqual(ok.data["estado"], "pendiente")

        # Supera capacidad -> 400
        cap = cli.post(
            "/api/reservas/reservas/",
            {
                "recurso": espacio.pk,
                "fecha": str(lunes),
                "hora_inicio": "10:00",
                "hora_fin": "11:00",
                "motivo": "Conferencia",
                "asistentes": 80,
            },
            format="json",
        )
        self.assertEqual(cap.status_code, 400)
        self.assertIn("asistentes", cap.data)

        # Día inhábil libera el horario de clases
        EventoCalendario.objects.create(
            titulo="Suspensión de labores",
            categoria=EventoCalendario.Categoria.INHABIL,
            inicio=lunes,
            fin=lunes,
            creado_por=self.admin,
        )
        disp_inh = cli.get(
            f"/api/reservas/disponibilidad/?recurso={espacio.pk}&fecha={lunes}"
        )
        self.assertTrue(disp_inh.data["es_inhabil"])
        self.assertEqual([x["tipo"] for x in disp_inh.data["ocupados"]], ["reserva"])

        en_inhabil = cli.post(
            "/api/reservas/reservas/",
            {
                "recurso": espacio.pk,
                "fecha": str(lunes),
                "hora_inicio": "07:50",
                "hora_fin": "08:40",
                "motivo": "Mantenimiento especial",
            },
            format="json",
        )
        self.assertEqual(en_inhabil.status_code, 201, en_inhabil.data)

    def test_flujo_completo_choques_entre_reservas_pdf_y_excel(self):
        self._encender("reservas")
        proyector = Recurso.objects.get(nombre="Proyector portátil 1")
        fecha = timezone.localdate() + timedelta(days=1)
        cli_u = self._cli(self.usuario)
        cli_g = self._cli(self.gestor)

        r1 = cli_u.post(
            "/api/reservas/reservas/",
            {
                "recurso": proyector.pk,
                "fecha": str(fecha),
                "hora_inicio": "10:00",
                "hora_fin": "11:00",
                "motivo": "Examen de titulación",
                "area": "Mecatrónica",
            },
            format="json",
        )
        self.assertEqual(r1.status_code, 201)
        rid = r1.data["id"]

        # Choque con otra reserva -> 400
        choque = cli_u.post(
            "/api/reservas/reservas/",
            {
                "recurso": proyector.pk,
                "fecha": str(fecha),
                "hora_inicio": "10:30",
                "hora_fin": "11:30",
                "motivo": "Clase muestra",
            },
            format="json",
        )
        self.assertEqual(choque.status_code, 400)

        # Contigua -> 201
        r2 = cli_u.post(
            "/api/reservas/reservas/",
            {
                "recurso": proyector.pk,
                "fecha": str(fecha),
                "hora_inicio": "11:00",
                "hora_fin": "12:00",
                "motivo": "Junta de academia",
            },
            format="json",
        )
        self.assertEqual(r2.status_code, 201)
        rid2 = r2.data["id"]

        # Usuario no puede aprobar
        self.assertEqual(
            cli_u.post(f"/api/reservas/reservas/{rid}/aprobar/").status_code, 403
        )
        # Gestor rechaza sin motivo -> 400
        self.assertEqual(
            cli_g.post(
                f"/api/reservas/reservas/{rid2}/rechazar/",
                {"motivo": "   "},
                format="json",
            ).status_code,
            400,
        )
        # Gestor rechaza r2 -> horario queda libre
        rech = cli_g.post(
            f"/api/reservas/reservas/{rid2}/rechazar/",
            {"motivo": "Se reprograma"},
            format="json",
        )
        self.assertEqual(rech.status_code, 200)
        self.assertEqual(rech.data["estado"], "rechazada")

        # Gestor aprueba, entrega y verifica estado en catálogo
        self.assertEqual(
            cli_g.post(f"/api/reservas/reservas/{rid}/aprobar/").status_code, 200
        )
        ent = cli_g.post(f"/api/reservas/reservas/{rid}/entregar/")
        self.assertEqual(ent.status_code, 200)
        self.assertEqual(ent.data["estado"], "en_uso")

        catalogo = cli_u.get("/api/reservas/recursos/")
        item = next(x for x in catalogo.data if x["id"] == proyector.pk)
        self.assertIsNotNone(item["en_uso_ahora"])
        self.assertEqual(item["en_uso_ahora"]["folio"], r1.data["folio"])

        # PDF y Excel sin caché
        pdf = cli_u.get(f"/api/reservas/reservas/{rid}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertEqual(pdf["Cache-Control"], "private, no-store")

        xls = cli_g.get("/api/reservas/reservas/excel/")
        self.assertEqual(xls.status_code, 200)
        self.assertEqual(xls["Cache-Control"], "private, no-store")

        # Devuelve con nota
        dev = cli_g.post(
            f"/api/reservas/reservas/{rid}/devolver/",
            {"nota_devolucion": "Completo con control y cable"},
            format="json",
        )
        self.assertEqual(dev.status_code, 200)
        self.assertEqual(dev.data["estado"], "devuelta")

    def test_auto_aprobacion_retrasada_busqueda_tablero_y_vaciar(self):
        self._encender("reservas", "tablero")
        libre = Recurso.objects.create(
            nombre="Cubículo Libre RES",
            tipo=Recurso.Tipo.ESPACIO,
            requiere_autorizacion=False,
        )
        ayer = timezone.localdate() - timedelta(days=1)
        cli_u = self._cli(self.usuario)
        r = cli_u.post(
            "/api/reservas/reservas/",
            {
                "recurso": libre.pk,
                "fecha": str(ayer),
                "hora_inicio": "09:00",
                "hora_fin": "10:00",
                "motivo": "Revisión tesis única",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["estado"], "aprobada")
        rid = r.data["id"]

        cli_g = self._cli(self.gestor)
        cli_g.post(f"/api/reservas/reservas/{rid}/entregar/")
        resumen = cli_u.get("/api/reservas/resumen/").data
        self.assertEqual(resumen["en_uso"], 1)
        self.assertEqual(resumen["retrasadas"], 1)

        # Buscador universal
        busq = cli_u.get(f"/api/buscar/?q={r.data['folio']}")
        self.assertEqual(busq.status_code, 200)
        grupos = [x["grupo"] for x in busq.data["resultados"]]
        self.assertIn("Reservas", grupos)

        # Tablero ejecutivo y su PDF
        hoy = timezone.localdate()
        tab = self._cli(self.admin).get(
            f"/api/tablero/resumen/?desde={ayer}&hasta={hoy}"
        )
        self.assertEqual(tab.status_code, 200)
        self.assertIn("reservas", tab.data["secciones"])
        self.assertEqual(tab.data["secciones"]["reservas"]["retrasadas"], 1)
        tab_pdf = self._cli(self.admin).get(
            f"/api/tablero/informe.pdf?desde={ayer}&hasta={hoy}"
        )
        self.assertTrue(tab_pdf.content.startswith(b"%PDF-"))

        # Cancelar con motivo y probar vaciar_documentos (conserva Recurso)
        cli_g.post(
            f"/api/reservas/reservas/{rid}/cancelar/",
            {"motivo": "Cierre de prueba"},
            format="json",
        )
        antes_recursos = Recurso.objects.count()
        out = StringIO()
        call_command("vaciar_documentos", "--confirmar", stdout=out)
        self.assertEqual(Reserva.objects.count(), 0)
        self.assertEqual(Recurso.objects.count(), antes_recursos)

    def test_solicitante_edita_y_cancela_solo_suya_pendiente(self):
        self._encender("reservas")
        auditorio = Recurso.objects.get(nombre="Auditorio FIME")
        fecha = timezone.localdate() + timedelta(days=2)
        cli_u = self._cli(self.usuario)
        r = cli_u.post(
            "/api/reservas/reservas/",
            {
                "recurso": auditorio.pk,
                "fecha": str(fecha),
                "hora_inicio": "12:00",
                "hora_fin": "13:00",
                "motivo": "Coloquio",
            },
            format="json",
        )
        rid = r.data["id"]
        upd = cli_u.patch(
            f"/api/reservas/reservas/{rid}/",
            {"motivo": "Coloquio anual"},
            format="json",
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.data["motivo"], "Coloquio anual")

        # Cancelación sin motivo -> 400; con motivo -> 200
        self.assertEqual(
            cli_u.post(
                f"/api/reservas/reservas/{rid}/cancelar/", {}, format="json"
            ).status_code,
            400,
        )
        canc = cli_u.post(
            f"/api/reservas/reservas/{rid}/cancelar/",
            {"motivo": "Cambio de fecha"},
            format="json",
        )
        self.assertEqual(canc.status_code, 200)
        self.assertEqual(canc.data["estado"], "cancelada")
