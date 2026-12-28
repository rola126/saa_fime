"""Pruebas del módulo de Oficios y minutas."""

import io
from datetime import date, timedelta

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from constancias.models import Permisos, Puesto
from oficios.models import Acuerdo, Minuta, Oficio, SerieOficio


class OficiosTest(TestCase):
    """Consecutivo anual, permisos, PDFs, acuses, Excel e integraciones."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.admin = User.objects.create_user("admin_of", password="x", is_staff=True)
        cls.gestor = User.objects.create_user("gest_of", password="x")
        Permisos.objects.create(
            usuario=cls.gestor, usa_oficios=True, maneja_oficios=True
        )
        cls.lector = User.objects.create_user("lec_of", password="x")
        Permisos.objects.create(usuario=cls.lector, usa_oficios=True)
        cls.otro = User.objects.create_user("otro_of", password="x")
        Permisos.objects.create(usuario=cls.otro, usa_oficios=True)
        cls.sin_permiso = User.objects.create_user("sin_of", password="x")
        Permisos.objects.create(usuario=cls.sin_permiso)

        cls.dir_serie = SerieOficio.objects.get(prefijo="FIME/DIR")
        cls.puesto = Puesto.objects.create(
            cargo="Director de la FIME", nombre="Dr. Juan Ejemplo"
        )

    def _cli(self, usuario) -> APIClient:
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

    def test_cuatro_series_iniciales(self):
        prefijos = list(
            SerieOficio.objects.order_by("orden").values_list("prefijo", flat=True)
        )
        self.assertEqual(prefijos, ["FIME/DIR", "FIME/SA", "FIME/SADM", "FIME/REC"])

    def test_modulo_apagado_y_permisos(self):
        self._apagar("oficios")
        self.assertEqual(
            self._cli(self.admin).get("/api/oficios/oficios/").status_code, 403
        )

        self._encender("oficios")
        self.assertEqual(
            self._cli(self.sin_permiso).get("/api/oficios/oficios/").status_code, 403
        )
        cli_lec = self._cli(self.lector)
        self.assertEqual(cli_lec.get("/api/oficios/oficios/").status_code, 200)
        self.assertEqual(
            cli_lec.post(
                "/api/oficios/oficios/",
                {
                    "serie": self.dir_serie.pk,
                    "destinatario": "Alguien",
                    "asunto": "Prueba",
                },
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(cli_lec.get("/api/oficios/oficios/excel/").status_code, 403)

    def test_folio_consecutivo_anual_pdf_acuse_cancelacion_y_excel(self):
        self._encender("oficios")
        cli = self._cli(self.gestor)
        r1 = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2026-12-20",
                "destinatario": "Mtro. Roberto Díaz",
                "cargo_destinatario": "Coordinador Académico",
                "dependencia": "UAdeC",
                "asunto": "Reunión de cierre",
                "cuerpo": "Por medio de la presente se le convoca.\n\nSaludos.",
                "firmante": self.puesto.pk,
            },
            format="json",
        )
        self.assertEqual(r1.status_code, 201, r1.data)
        self.assertEqual(r1.data["folio"], "FIME/DIR/0001/2026")
        self.assertEqual(r1.data["firmante_nombre"], "Dr. Juan Ejemplo")

        r2 = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2026-12-21",
                "destinatario": "Dra. Laura Gómez",
                "asunto": "Invitación",
            },
            format="json",
        )
        self.assertEqual(r2.data["folio"], "FIME/DIR/0002/2026")

        # Nuevo año reinicia el consecutivo
        r3 = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2027-01-05",
                "destinatario": "Ing. Carlos Ruiz",
                "asunto": "Inicio de semestre",
            },
            format="json",
        )
        self.assertEqual(r3.data["folio"], "FIME/DIR/0001/2027")

        oid = r1.data["id"]
        # PDF oficial membretado
        pdf_resp = self._cli(self.lector).get(f"/api/oficios/oficios/{oid}/pdf/")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))
        self.assertEqual(pdf_resp["Cache-Control"], "private, no-store")

        # Acuse PDF: rechaza archivo falso y acepta PDF válido
        malo = SimpleUploadedFile("fake.pdf", b"texto", content_type="application/pdf")
        self.assertEqual(
            cli.post(
                f"/api/oficios/oficios/{oid}/acuse/",
                {"archivo": malo},
                format="multipart",
            ).status_code,
            400,
        )
        bueno = SimpleUploadedFile(
            "acuse.pdf", b"%PDF-1.4\nfirma", content_type="application/pdf"
        )
        up = cli.post(
            f"/api/oficios/oficios/{oid}/acuse/",
            {"archivo": bueno},
            format="multipart",
        )
        self.assertEqual(up.status_code, 200)
        self.assertTrue(up.data["con_acuse"])

        # Seguimiento y cancelación con motivo obligatorio
        self.assertEqual(
            cli.post(f"/api/oficios/oficios/{oid}/marcar-enviado/", format="json").data[
                "estado"
            ],
            "enviado",
        )
        self.assertEqual(
            cli.post(
                f"/api/oficios/oficios/{oid}/cancelar/", {"motivo": " "}, format="json"
            ).status_code,
            400,
        )
        can = cli.post(
            f"/api/oficios/oficios/{oid}/cancelar/",
            {"motivo": "Duplicado"},
            format="json",
        )
        self.assertEqual(can.status_code, 200)
        self.assertEqual(can.data["estado"], "cancelado")
        self.assertEqual(can.data["folio"], "FIME/DIR/0001/2026")

        # Excel
        xls = cli.get("/api/oficios/oficios/excel/")
        self.assertEqual(xls.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(xls.content))
        self.assertEqual(wb.sheetnames, ["Oficios"])

    def test_minutas_acuerdos_responsable_e_integraciones(self):
        self._encender("oficios", "tablero")
        cli = self._cli(self.gestor)
        hoy = timezone.localdate()

        m = cli.post(
            "/api/oficios/minutas/",
            {
                "titulo": "Junta de directivos",
                "tipo": "direccion",
                "fecha": str(hoy),
                "lugar": "Sala de juntas",
                "asistentes": "Director\nSecretario Académico",
                "orden_del_dia": "1. Avances\n2. Pendientes",
                "resumen": "Se acordó actualizar los talleres.",
            },
            format="json",
        )
        self.assertEqual(m.status_code, 201, m.data)
        self.assertEqual(m.data["folio"], f"MIN-0001/{hoy.year}")
        mid = m.data["id"]

        # Agregar acuerdo vencido asignado a lector
        ac = cli.post(
            "/api/oficios/acuerdos/",
            {
                "minuta": mid,
                "descripcion": "Revisar extintores de laboratorios",
                "responsable": self.lector.pk,
                "fecha_limite": str(hoy - timedelta(days=2)),
            },
            format="json",
        )
        self.assertEqual(ac.status_code, 201, ac.data)
        self.assertTrue(ac.data["vencido"])
        aid = ac.data["id"]

        # Otro usuario sin maneja_oficios no puede editar acuerdo ajeno
        self.assertEqual(
            self._cli(self.otro)
            .patch(
                f"/api/oficios/acuerdos/{aid}/",
                {"estado": "cumplido"},
                format="json",
            )
            .status_code,
            403,
        )

        # El responsable sí puede avanzar y cumplir su acuerdo
        upd = self._cli(self.lector).patch(
            f"/api/oficios/acuerdos/{aid}/",
            {"estado": "cumplido", "nota_avance": "Todos vigentes"},
            format="json",
        )
        self.assertEqual(upd.status_code, 200, upd.data)
        self.assertIsNotNone(upd.data["cumplido_en"])

        # Aprobar minuta y descargar PDF
        ap = cli.post(f"/api/oficios/minutas/{mid}/aprobar/", format="json")
        self.assertEqual(ap.status_code, 200)
        self.assertEqual(ap.data["estado"], "aprobada")
        pdf_m = self._cli(self.lector).get(f"/api/oficios/minutas/{mid}/pdf/")
        self.assertEqual(pdf_m.status_code, 200)
        self.assertTrue(pdf_m.content.startswith(b"%PDF-"))

        # Excel de acuerdos
        ax = cli.get("/api/oficios/acuerdos/excel/?estado=todos")
        self.assertEqual(ax.status_code, 200)

        # Buscador universal y Tablero ejecutivo
        busq = self._cli(self.admin).get("/api/buscar/?q=directivos")
        self.assertTrue(any(x["grupo"] == "Minutas" for x in busq.data["resultados"]))
        tab = self._cli(self.admin).get(
            f"/api/tablero/resumen/?desde={hoy - timedelta(days=2)}&hasta={hoy}"
        )
        self.assertIn("oficios", tab.data["secciones"])
        self.assertEqual(tab.data["secciones"]["oficios"]["minutas_periodo"], 1)
        desde = date.today() - timedelta(days=2)
        tab_pdf = self._cli(self.admin).get(
            f"/api/tablero/informe.pdf?desde={desde}&hasta={hoy}"
        )
        self.assertTrue(tab_pdf.content.startswith(b"%PDF-"))

        # vaciar_documentos borra oficios/minutas/acuerdos pero conserva las 4 series
        Oficio.objects.create(
            serie=self.dir_serie,
            anio=hoy.year,
            consecutivo=9,
            folio=f"FIME/DIR/0009/{hoy.year}",
            fecha=hoy,
            destinatario="X",
            asunto="Y",
        )
        call_command("vaciar_documentos", "--confirmar", stdout=io.StringIO())
        self.assertEqual(Acuerdo.objects.count(), 0)
        self.assertEqual(Minuta.objects.count(), 0)
        self.assertEqual(Oficio.objects.count(), 0)
        self.assertEqual(SerieOficio.objects.count(), 4)
