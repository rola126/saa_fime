"""Pruebas completas del módulo de actividades extracurriculares."""

import io
from datetime import date, timedelta
from decimal import Decimal

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from constancias.models import Alumno, Carrera, Permisos
from extracurriculares.models import (
    ActividadAE,
    AreaAE,
    AsistenciaAE,
    InscripcionAE,
    LiberacionAE,
    SesionAE,
)
from extracurriculares.services import inscribir_alumno, progreso_alumno
from privacidad.expediente import en_excel
from solicitudes.acceso import guardar_contrasena

CLAVE_PORTAL = "Alumno-Prueba-2027"


class ExtracurricularesTest(TestCase):
    """Reglas de negocio, permisos, portal, PDF/Excel e integraciones."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.imtc, _ = Carrera.objects.get_or_create(
            nombre="Ingeniería Mecatrónica", defaults={"siglas": "IMTC"}
        )
        cls.isc, _ = Carrera.objects.get_or_create(
            nombre="Ingeniería en Sistemas", defaults={"siglas": "ISC"}
        )
        cls.alumno = Alumno.objects.create(
            matricula="25001122",
            nombre="Ana Torres",
            carrera="Ingeniería Mecatrónica",
            plan="A34",
            semestre=4,
            estado=Alumno.Estado.ACTIVO,
        )
        cls.alumno_isc = Alumno.objects.create(
            matricula="25003344",
            nombre="Luis Pérez",
            carrera="Ingeniería en Sistemas",
            plan="A34",
            semestre=2,
            estado=Alumno.Estado.ACTIVO,
        )
        cls.admin = User.objects.create_user("admin_ae", password="x", is_staff=True)
        cls.encargado = User.objects.create_user("enc_ae", password="x")
        Permisos.objects.create(usuario=cls.encargado, usa_extracurriculares=True)
        cls.coord = User.objects.create_user("coord_ae", password="x")
        Permisos.objects.create(
            usuario=cls.coord,
            usa_extracurriculares=True,
            coordina_extracurriculares=True,
        )
        cls.secretario = User.objects.create_user("sec_ae", password="x")
        Permisos.objects.create(
            usuario=cls.secretario,
            usa_extracurriculares=True,
            libera_extracurriculares=True,
        )
        cls.otro = User.objects.create_user("otro_ae", password="x")
        Permisos.objects.create(usuario=cls.otro)

        cls.deporte = AreaAE.objects.get(clave="salud_deporte")
        cls.cultura = AreaAE.objects.get(clave="arte_cultura")
        cls.ambiente = AreaAE.objects.get(clave="medio_ambiente")
        cls.social = AreaAE.objects.get(clave="responsabilidad_social")

    def _cli(self, usuario) -> APIClient:
        """Cliente con JWT real para probar candados de SesionPorModulo."""
        cli = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cli.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cli

    def _encender(self, *claves):
        for clave in claves:
            EstadoModulo.objects.update_or_create(
                clave=clave, defaults={"activo": True}
            )

    def _apagar(self, clave):
        EstadoModulo.objects.update_or_create(clave=clave, defaults={"activo": False})

    def _crear_actividad(
        self,
        area=None,
        nombre="Actividad prueba",
        horas="20",
        estado=ActividadAE.Estado.APROBADA,
        periodo="2027-1",
        cupo=None,
        carreras=(),
        creada_por=None,
    ):
        hoy = timezone.localdate()
        act = ActividadAE.objects.create(
            area=area or self.deporte,
            nombre=nombre,
            periodo=periodo,
            horas_valor=Decimal(horas),
            modalidad=ActividadAE.Modalidad.PRESENCIAL,
            fecha_inicio=hoy,
            fecha_fin=hoy + timedelta(days=5),
            cupo_maximo=cupo,
            estado=estado,
            creada_por=creada_por or self.encargado,
        )
        if carreras:
            act.carreras.set(carreras)
        return act

    def _acreditar(self, alumno, area, horas, nombre="Taller", periodo="2027-1"):
        act = self._crear_actividad(
            area=area, nombre=nombre, horas=str(min(40, int(horas))), periodo=periodo
        )
        insc, _ = inscribir_alumno(alumno, act, por=self.admin)
        sesion = SesionAE.objects.create(
            actividad=act,
            titulo="Sesión única",
            fecha=timezone.localdate(),
            horas_valor=Decimal(str(min(40, int(horas)))),
        )
        AsistenciaAE.objects.create(
            inscripcion=insc,
            sesion=sesion,
            asistio=True,
            horas_acreditadas=Decimal(str(min(40, int(horas)))),
            registrada_por=self.admin,
        )
        return act, insc, sesion

    def test_seis_areas_oficiales_sembradas(self):
        self.assertEqual(AreaAE.objects.count(), 6)
        claves = list(AreaAE.objects.order_by("orden").values_list("clave", flat=True))
        self.assertEqual(
            claves,
            [
                "salud_deporte",
                "arte_cultura",
                "medio_ambiente",
                "responsabilidad_social",
                "academicas_formacion",
                "investigacion_desarrollo",
            ],
        )
        self.assertTrue(all(a.tope_horas == 40 for a in AreaAE.objects.all()))

    def test_modulo_apagado_bloquea_api_y_portal(self):
        self._apagar("extracurriculares")
        self._encender("solicitudes")
        r = self._cli(self.admin).get("/api/extracurriculares/areas/")
        self.assertEqual(r.status_code, 403)
        r = self._cli(self.coord).get("/api/extracurriculares/resumen/")
        self.assertEqual(r.status_code, 403)

        guardar_contrasena(self.alumno, CLAVE_PORTAL)
        portal = APIClient()
        login = portal.post(
            "/api/portal/entrar/",
            {"matricula": self.alumno.matricula, "contrasena": CLAVE_PORTAL},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        self.assertIsNone(login.data["extracurriculares"])
        r_insc = portal.post(
            "/api/extracurriculares/portal/inscribirse/",
            {"actividad": 1},
            format="json",
        )
        self.assertEqual(r_insc.status_code, 404)

    def test_permisos_proponer_aprobar_y_liberar(self):
        self._encender("extracurriculares")
        hoy = str(timezone.localdate())
        cli_enc = self._cli(self.encargado)
        prop = cli_enc.post(
            "/api/extracurriculares/actividades/",
            {
                "area": self.deporte.pk,
                "nombre": "Torneo de ajedrez",
                "periodo": "2027-1",
                "horas_valor": "10",
                "fecha_inicio": hoy,
                "fecha_fin": hoy,
            },
            format="json",
        )
        self.assertEqual(prop.status_code, 201, prop.data)
        self.assertEqual(prop.data["estado"], "pendiente")
        act_id = prop.data["id"]

        # Sin permiso de coordinar ni liberar -> 403
        self.assertEqual(
            cli_enc.post(
                f"/api/extracurriculares/actividades/{act_id}/aprobar/", format="json"
            ).status_code,
            403,
        )
        self.assertEqual(cli_enc.get("/api/extracurriculares/avance/").status_code, 403)
        self.assertEqual(
            cli_enc.post(
                "/api/extracurriculares/liberar/", {}, format="json"
            ).status_code,
            403,
        )

        # Coordinador aprueba y ve reportes, pero no libera
        cli_coord = self._cli(self.coord)
        ap = cli_coord.post(
            f"/api/extracurriculares/actividades/{act_id}/aprobar/", format="json"
        )
        self.assertEqual(ap.status_code, 200)
        self.assertEqual(ap.data["estado"], "aprobada")
        self.assertEqual(
            cli_coord.get("/api/extracurriculares/avance/").status_code, 200
        )
        self.assertEqual(
            cli_coord.post(
                "/api/extracurriculares/liberar/",
                {"alumnos": [self.alumno.pk], "periodo": "2027-1"},
                format="json",
            ).status_code,
            403,
        )

        # Secretario (libera_extracurriculares) también puede rechazar/aprobar
        rech = cli_coord.post(
            f"/api/extracurriculares/actividades/{act_id}/rechazar/",
            {"motivo": "Ajustar fechas"},
            format="json",
        )
        self.assertEqual(rech.status_code, 200)
        self.assertEqual(rech.data["estado"], "rechazada")
        cli_sec = self._cli(self.secretario)
        ap2 = cli_sec.post(
            f"/api/extracurriculares/actividades/{act_id}/aprobar/", format="json"
        )
        self.assertEqual(ap2.status_code, 200)
        self.assertEqual(ap2.data["estado"], "aprobada")

        # Usuario sin permisos del módulo -> 403
        self.assertEqual(
            self._cli(self.otro).get("/api/extracurriculares/areas/").status_code, 403
        )

    def test_tope_40_horas_perdidas_y_acumulacion_combinada(self):
        self._encender("extracurriculares")
        # 30 h + 20 h = 50 h en Salud y Deporte -> 40 válidas, 10 perdidas
        self._acreditar(self.alumno, self.deporte, 30, nombre="Futbol")
        self._acreditar(self.alumno, self.deporte, 20, nombre="Basquet")
        prog = progreso_alumno(self.alumno, "2027-1")
        self.assertEqual(prog["horas_validas_totales"], 40.0)
        self.assertEqual(prog["horas_perdidas_totales"], 10.0)
        self.assertEqual(prog["niveles_acreditables"], 1)

        # Combinación entre áreas: 20 Cultura + 20 Ambiente = 40 -> AE1 en otro alumno
        self._acreditar(self.alumno_isc, self.cultura, 20, nombre="Coro")
        self._acreditar(self.alumno_isc, self.ambiente, 20, nombre="Reforestación")
        prog2 = progreso_alumno(self.alumno_isc, "2027-1")
        self.assertEqual(prog2["horas_validas_totales"], 40.0)
        self.assertEqual(prog2["horas_perdidas_totales"], 0.0)
        self.assertEqual(prog2["niveles_acreditables"], 1)

    def test_inscripcion_con_area_cubierta_avisa_pero_no_bloquea(self):
        self._encender("extracurriculares", "solicitudes")
        self._acreditar(self.alumno, self.deporte, 40, nombre="Natación")
        extra = self._crear_actividad(
            area=self.deporte, nombre="Voleibol extra", horas="10"
        )
        guardar_contrasena(self.alumno, CLAVE_PORTAL)
        portal = APIClient()
        portal.post(
            "/api/portal/entrar/",
            {"matricula": self.alumno.matricula, "contrasena": CLAVE_PORTAL},
            format="json",
        )
        r = portal.post(
            "/api/extracurriculares/portal/inscribirse/",
            {"actividad": extra.pk},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIn("Ya cubriste las 40 horas de Salud y Deporte", r.data["aviso_ae"])
        self.assertIn("no se contabilizarán", r.data["aviso_ae"])
        self.assertTrue(
            InscripcionAE.objects.filter(
                alumno=self.alumno,
                actividad=extra,
                estado=InscripcionAE.Estado.ACTIVA,
            ).exists()
        )

        # Cancelar sin asistencia funciona; con asistencia se bloquea desde portal
        insc = InscripcionAE.objects.get(alumno=self.alumno, actividad=extra)
        r_can = portal.post(
            "/api/extracurriculares/portal/cancelar-inscripcion/",
            {"inscripcion": insc.pk},
            format="json",
        )
        self.assertEqual(r_can.status_code, 200)
        # Reactivación funciona
        r_re = portal.post(
            "/api/extracurriculares/portal/inscribirse/",
            {"actividad": extra.pk},
            format="json",
        )
        self.assertEqual(r_re.status_code, 200)

        primera = InscripcionAE.objects.filter(
            alumno=self.alumno, actividad__nombre="Natación"
        ).get()
        r_no = portal.post(
            "/api/extracurriculares/portal/cancelar-inscripcion/",
            {"inscripcion": primera.pk},
            format="json",
        )
        self.assertEqual(r_no.status_code, 400)

    def test_cupo_y_carrera_se_validan(self):
        self._encender("extracurriculares")
        solo_imtc = self._crear_actividad(
            area=self.cultura, nombre="Solo IMTC", cupo=1, carreras=[self.imtc]
        )
        cli = self._cli(self.admin)
        # Carrera distinta rechazada
        r1 = cli.post(
            f"/api/extracurriculares/actividades/{solo_imtc.pk}/inscribir/",
            {"matricula": self.alumno_isc.matricula},
            format="json",
        )
        self.assertEqual(r1.status_code, 400)
        # Carrera permitida entra y llena el cupo
        r2 = cli.post(
            f"/api/extracurriculares/actividades/{solo_imtc.pk}/inscribir/",
            {"matricula": self.alumno.matricula},
            format="json",
        )
        self.assertEqual(r2.status_code, 201)
        otro_imtc = Alumno.objects.create(
            matricula="25009999",
            nombre="Sofía Lara",
            carrera="Ingeniería Mecatrónica",
            estado=Alumno.Estado.ACTIVO,
        )
        r3 = cli.post(
            f"/api/extracurriculares/actividades/{solo_imtc.pk}/inscribir/",
            {"matricula": otro_imtc.matricula},
            format="json",
        )
        self.assertEqual(r3.status_code, 400)

    def test_maximo_dos_liberaciones_por_semestre_y_siguiente_semestre(self):
        self._encender("extracurriculares")
        # 120 h válidas en 3 áreas distintas -> alcanza AE1, AE2 y AE3
        self._acreditar(self.alumno, self.deporte, 40, nombre="A1")
        self._acreditar(self.alumno, self.cultura, 40, nombre="A2")
        self._acreditar(self.alumno, self.ambiente, 40, nombre="A3")

        cli_sec = self._cli(self.secretario)
        r1 = cli_sec.post(
            "/api/extracurriculares/liberar/",
            {"alumnos": [self.alumno.pk], "periodo": "2027-1", "cantidad": 2},
            format="json",
        )
        self.assertEqual(r1.status_code, 201, r1.data)
        self.assertEqual(
            [lib["clave"] for lib in r1.data["liberaciones"]], ["AE1", "AE2"]
        )

        # Tercera en el mismo semestre 2027-1 se rechaza
        r2 = cli_sec.post(
            "/api/extracurriculares/liberar/",
            {"alumnos": [self.alumno.pk], "periodo": "2027-1", "cantidad": 1},
            format="json",
        )
        self.assertEqual(r2.status_code, 400)

        # En 2027-2 sí permite AE3
        r3 = cli_sec.post(
            "/api/extracurriculares/liberar/",
            {"alumnos": [self.alumno.pk], "periodo": "2027-2", "cantidad": 1},
            format="json",
        )
        self.assertEqual(r3.status_code, 201, r3.data)
        self.assertEqual(r3.data["liberaciones"][0]["clave"], "AE3")

        lib_id = r3.data["liberaciones"][0]["id"]
        pdf_resp = cli_sec.get(f"/api/extracurriculares/liberaciones/{lib_id}/pdf/")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))
        self.assertEqual(pdf_resp["Cache-Control"], "private, no-store")

    def test_programa_pdf_valida_archivo(self):
        self._encender("extracurriculares")
        act = self._crear_actividad(nombre="Con programa")
        cli = self._cli(self.encargado)
        malo = SimpleUploadedFile(
            "fake.pdf", b"no es pdf", content_type="application/pdf"
        )
        r_bad = cli.post(
            f"/api/extracurriculares/actividades/{act.pk}/programa/",
            {"archivo": malo},
            format="multipart",
        )
        self.assertEqual(r_bad.status_code, 400)
        bueno = SimpleUploadedFile(
            "prog.pdf", b"%PDF-1.4\ncontenido", content_type="application/pdf"
        )
        r_ok = cli.post(
            f"/api/extracurriculares/actividades/{act.pk}/programa/",
            {"archivo": bueno},
            format="multipart",
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertTrue(r_ok.data["con_programa"])

    def test_reportes_excel_y_integraciones_generales(self):
        self._encender("extracurriculares", "tablero")
        self._acreditar(self.alumno, self.deporte, 40, nombre="Robótica Verde")
        self._acreditar(self.alumno, self.social, 10, nombre="Brigada")
        # Forzar rezago del alumno ISC (sin horas)
        cli = self._cli(self.admin)

        av = cli.get("/api/extracurriculares/avance/?periodo=2027-1")
        self.assertEqual(av.status_code, 200)
        self.assertEqual(av.data["total_alumnos"], 2)

        av_x = cli.get("/api/extracurriculares/avance.xlsx?periodo=2027-1")
        self.assertEqual(av_x.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(av_x.content))
        self.assertEqual(wb.sheetnames, ["Por carrera", "Por área", "Alumnos"])

        rz = cli.get("/api/extracurriculares/rezago/?periodo=2027-1")
        self.assertEqual(rz.status_code, 200)
        self.assertEqual(rz.data["total"], 1)
        self.assertEqual(rz.data["alumnos"][0]["matricula"], self.alumno_isc.matricula)

        rz_x = cli.get("/api/extracurriculares/rezago.xlsx?periodo=2027-1")
        self.assertEqual(rz_x.status_code, 200)

        # Buscador universal y expediente 360°
        busq = cli.get("/api/buscar/?q=Robótica")
        self.assertEqual(busq.status_code, 200)
        self.assertTrue(
            any(x["grupo"] == "Extracurriculares" for x in busq.data["resultados"])
        )
        exp = cli.get(f"/api/expediente/{self.alumno.matricula}/")
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(
            exp.data["extracurriculares"]["progreso"]["horas_validas_totales"], 50.0
        )

        # Excel ARCO incluye hoja Extracurriculares
        arco = en_excel(self.alumno)
        wb_arco = openpyxl.load_workbook(io.BytesIO(arco.content))
        self.assertIn("Extracurriculares", wb_arco.sheetnames)

        # Tablero ejecutivo y su PDF
        hoy = date.today()
        tab = cli.get(
            f"/api/tablero/resumen/?desde={hoy - timedelta(days=5)}&hasta={hoy}"
        )
        self.assertEqual(tab.status_code, 200)
        self.assertIn("extracurriculares", tab.data["secciones"])
        tab_pdf = cli.get(
            f"/api/tablero/informe.pdf?desde={hoy - timedelta(days=5)}&hasta={hoy}"
        )
        self.assertEqual(tab_pdf.status_code, 200)
        self.assertTrue(tab_pdf.content.startswith(b"%PDF-"))

        # vaciar_documentos borra registros AE pero conserva las 6 áreas
        LiberacionAE.objects.create(
            alumno=self.alumno,
            nivel=1,
            periodo="2027-1",
            horas_acumuladas=Decimal("40.00"),
            liberada_por=self.admin,
        )
        call_command("vaciar_documentos", "--confirmar", stdout=io.StringIO())
        self.assertEqual(ActividadAE.objects.count(), 0)
        self.assertEqual(InscripcionAE.objects.count(), 0)
        self.assertEqual(LiberacionAE.objects.count(), 0)
        self.assertEqual(AreaAE.objects.count(), 6)
