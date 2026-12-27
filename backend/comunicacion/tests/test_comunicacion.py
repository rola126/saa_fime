"""Pruebas de calendario interno, avisos oficiales, días inhábiles y receso TPM."""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient

from comunicacion.models import AvisoOficial, EventoCalendario, Publico
from constancias.models import Carrera, Permisos
from constancias.periodos import es_inhabil, habiles_despues
from mantenimiento.models import Rutina
from mantenimiento.rutinas import resumen as resumen_rutinas
from solicitudes.tests.test_solicitudes import PORTAL, Base


class ComunicacionTest(Base):
    """Permisos, segmentación de avisos/eventos, inhábiles y receso de rutinas."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.lector = User.objects.create_user("lector", password="x")
        Permisos.objects.create(usuario=cls.lector, usa_comunicacion=True)
        cls.editor = User.objects.create_user("editor", password="x")
        Permisos.objects.create(
            usuario=cls.editor, usa_comunicacion=True, publica_comunicacion=True
        )
        cls.carrera_isc = Carrera.objects.create(
            siglas="ISC", nombre="Ingeniería en Sistemas Computacionales"
        )
        cls.carrera_ime = Carrera.objects.create(
            siglas="IME", nombre="Ingeniería Mecánica Eléctrica"
        )

    def setUp(self):
        super().setUp()
        self.encender("comunicacion")
        self.encender("mantenimiento")

    def test_modulo_apagado_y_permisos_con_jwt(self):
        self.encender("comunicacion", activo=False)
        self.assertEqual(
            self.cliente(self.editor).get("/api/comunicacion/eventos/").status_code,
            403,
        )
        self.encender("comunicacion", activo=True)
        self.assertEqual(
            self.cliente(self.lector).get("/api/comunicacion/avisos/").status_code, 200
        )
        hoy = timezone.localdate()
        self.assertEqual(
            self.cliente(self.lector)
            .post(
                "/api/comunicacion/avisos/",
                {
                    "titulo": "No",
                    "cuerpo": "No",
                    "desde": str(hoy),
                    "hasta": str(hoy),
                },
                format="json",
            )
            .status_code,
            403,
        )
        ok = self.cliente(self.editor).post(
            "/api/comunicacion/eventos/",
            {
                "titulo": "Junta",
                "categoria": "academia",
                "inicio": str(hoy),
                "fin": str(hoy),
                "publico": "personal",
            },
            format="json",
        )
        self.assertEqual(ok.status_code, 201)
        portada = self.cliente(self.lector).get("/api/comunicacion/portada/")
        self.assertEqual(portada.status_code, 200)
        self.assertEqual(len(portada.data["eventos"]), 1)

    def test_portal_filtra_avisos_por_publico_carrera_y_semestre(self):
        hoy = timezone.localdate()
        self.ana.carrera = self.carrera_isc.nombre
        self.ana.semestre = 3
        self.ana.save(update_fields=["carrera", "semestre"])

        AvisoOficial.objects.create(
            titulo="Para todos",
            cuerpo="Texto",
            prioridad=AvisoOficial.Prioridad.IMPORTANTE,
            desde=hoy - timedelta(days=1),
            hasta=hoy + timedelta(days=1),
            publico=Publico.TODOS,
            creado_por=self.editor,
        )
        AvisoOficial.objects.create(
            titulo="Solo ISC 3",
            cuerpo="Texto",
            desde=hoy,
            hasta=hoy + timedelta(days=5),
            publico=Publico.ALUMNOS,
            carrera=self.carrera_isc,
            semestre=3,
            creado_por=self.editor,
        )
        AvisoOficial.objects.create(
            titulo="Solo IME",
            cuerpo="Texto",
            desde=hoy,
            hasta=hoy + timedelta(days=5),
            publico=Publico.ALUMNOS,
            carrera=self.carrera_ime,
            creado_por=self.editor,
        )
        AvisoOficial.objects.create(
            titulo="Solo personal",
            cuerpo="Texto",
            desde=hoy,
            hasta=hoy + timedelta(days=5),
            publico=Publico.PERSONAL,
            creado_por=self.editor,
        )
        EventoCalendario.objects.create(
            titulo="Entrega de becas",
            categoria=EventoCalendario.Categoria.EVENTO,
            inicio=hoy + timedelta(days=2),
            fin=hoy + timedelta(days=2),
            publico=Publico.ALUMNOS,
            creado_por=self.editor,
        )
        EventoCalendario.objects.create(
            titulo="Junta docente",
            categoria=EventoCalendario.Categoria.ACADEMIA,
            inicio=hoy + timedelta(days=2),
            fin=hoy + timedelta(days=2),
            publico=Publico.DOCENTES,
            creado_por=self.editor,
        )

        ana = self.dentro()
        data = ana.get(PORTAL).data
        self.assertEqual(
            [a["titulo"] for a in data["avisos"]], ["Para todos", "Solo ISC 3"]
        )
        self.assertEqual([e["titulo"] for e in data["eventos"]], ["Entrega de becas"])

    def test_dias_inhabiles_y_receso_en_rutinas(self):
        lunes = date(2027, 2, 1)
        EventoCalendario.objects.create(
            titulo="Día inhábil",
            categoria=EventoCalendario.Categoria.INHABIL,
            inicio=lunes,
            fin=lunes,
            creado_por=self.editor,
        )
        self.assertTrue(es_inhabil(lunes))
        # El viernes anterior + 1 día hábil brinca sábado, domingo y lunes inhábil.
        self.assertEqual(habiles_despues(date(2027, 1, 29), 1), date(2027, 2, 2))

        hoy = timezone.localdate()
        Rutina.objects.create(
            titulo="Limpiar taller",
            lugar="Taller 1",
            categoria="limpieza",
            puntos="Barrer",
            cada=7,
            toca=hoy - timedelta(days=1),
        )
        EventoCalendario.objects.create(
            titulo="Vacaciones de prueba",
            categoria=EventoCalendario.Categoria.VACACIONES,
            inicio=hoy - timedelta(days=2),
            fin=hoy + timedelta(days=2),
            creado_por=self.editor,
        )
        res = resumen_rutinas()
        self.assertEqual(res[0]["atrasadas"], 0)

        r_receso = self.cliente(self.admin).get("/api/mantenimiento/rutinas/receso/")
        self.assertEqual(r_receso.status_code, 200)
        self.assertEqual(r_receso.data, {"inhabil": True})

        r_resumen = self.cliente(self.admin).get("/api/mantenimiento/rutinas/resumen/")
        self.assertIsInstance(r_resumen.data, list)

        # Con el módulo apagado no hay días inhábiles.
        self.encender("comunicacion", activo=False)
        self.assertFalse(es_inhabil(lunes))
        self.assertEqual(habiles_despues(date(2027, 1, 29), 1), lunes)
        self.assertEqual(APIClient().get("/api/comunicacion/portada/").status_code, 401)
