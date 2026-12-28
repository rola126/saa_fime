"""Pruebas del módulo de Oficios y minutas (redactor tipo Word)."""

import io
import zipfile
from datetime import date, timedelta

import openpyxl
from defusedxml import ElementTree as DefusedET
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image, ImageDraw
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from constancias.models import Permisos, Puesto
from oficios.models import (
    Acuerdo,
    ArchivoPdfOficio,
    FirmaPuesto,
    Minuta,
    Oficio,
    OficioFirmante,
    PlantillaOficio,
    SerieOficio,
)


def _crear_firma_png() -> bytes:
    img = Image.new("RGB", (180, 70), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.line([(20, 45), (70, 20), (120, 50), (160, 25)], fill=(20, 40, 120), width=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _validar_docx(contenido: bytes) -> tuple[str, list[str]]:
    """Verifica que el .docx sea ZIP válido, todos los XML parseen y docPr sea único."""
    with zipfile.ZipFile(io.BytesIO(contenido), "r") as zf:
        nombres = zf.namelist()
        doc_pr_ids: list[str] = []
        document_xml = ""
        for nombre in nombres:
            if nombre.endswith((".xml", ".rels")):
                raw = zf.read(nombre)
                raiz = DefusedET.fromstring(raw)
                if nombre == "word/document.xml":
                    document_xml = raw.decode("utf-8")
                for el in raiz.iter():
                    if el.tag.endswith("}docPr"):
                        doc_pr_ids.append(el.attrib["id"])
        if len(doc_pr_ids) != len(set(doc_pr_ids)):
            raise AssertionError(f"IDs wp:docPr duplicados: {doc_pr_ids}")
        return document_xml, nombres


class OficiosTest(TestCase):
    """Consecutivo, borradores, formato, firmantes, firmas PNG, QR, DOCX y minutas."""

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
        cls.puesto2 = Puesto.objects.create(
            cargo="Secretario Académico", nombre="Mtro. Pedro Dos"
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

    def test_cuatro_series_y_cinco_machotes_iniciales(self):
        prefijos = list(
            SerieOficio.objects.order_by("orden").values_list("prefijo", flat=True)
        )
        self.assertEqual(prefijos, ["FIME/DIR", "FIME/SA", "FIME/SADM", "FIME/REC"])
        self.assertEqual(PlantillaOficio.objects.count(), 5)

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
        self.assertEqual(
            cli_lec.post(
                "/api/oficios/plantillas/",
                {"nombre": "No permitido"},
                format="json",
            ).status_code,
            403,
        )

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
        lector = self._cli(self.lector)
        # Quien solo entra ve nada más los oficios que hizo.
        for ruta in (f"{oid}/", f"{oid}/pdf/", f"{oid}/docx/", f"{oid}/acuse/"):
            resp = lector.get(f"/api/oficios/oficios/{ruta}")
            self.assertEqual(resp.status_code, 404, ruta)
        self.assertEqual(lector.get("/api/oficios/oficios/").data["count"], 0)
        self.assertEqual(lector.get("/api/oficios/resumen/").data["oficios_anio"], 0)
        opciones = lector.get("/api/oficios/opciones/").data
        self.assertEqual(opciones["destinatarios_recientes"], [])
        folio = Oficio.objects.get(pk=oid).folio
        hallados = lector.get("/api/buscar/", {"q": folio}).data["resultados"]
        self.assertEqual(hallados, [])
        Oficio.objects.filter(pk=oid).update(creado_por=self.lector)
        pdf_resp = lector.get(f"/api/oficios/oficios/{oid}/pdf/")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))
        self.assertEqual(pdf_resp["Cache-Control"], "private, no-store")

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

        xls = cli.get("/api/oficios/oficios/excel/")
        self.assertEqual(xls.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(xls.content))
        self.assertEqual(wb.sheetnames, ["Oficios"])
        encabezados = [c.value for c in wb["Oficios"][1]]
        self.assertIn("Firmantes", encabezados)

    def test_borrador_sin_folio_edicion_emision_y_borrado(self):
        self._encender("oficios")
        cli = self._cli(self.gestor)
        b1 = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2026-12-28",
                "estado": "borrador",
                "destinatario": "Ing. Mario Uno",
                "asunto": "Borrador inicial",
                "cuerpo": "Texto previo",
            },
            format="json",
        )
        self.assertEqual(b1.status_code, 201, b1.data)
        self.assertIsNone(b1.data["folio"])
        self.assertIsNone(b1.data["consecutivo"])
        bid = b1.data["id"]

        # Borrar un borrador funciona y no deja huecos
        self.assertEqual(cli.delete(f"/api/oficios/oficios/{bid}/").status_code, 204)

        b2 = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2026-12-28",
                "estado": "borrador",
                "destinatario": "Ing. Ana Dos",
                "asunto": "Borrador corregible",
                "cuerpo": "Versión 1",
            },
            format="json",
        )
        bid2 = b2.data["id"]
        upd = cli.patch(
            f"/api/oficios/oficios/{bid2}/",
            {"asunto": "Borrador final", "cuerpo": "Versión 2"},
            format="json",
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.data["asunto"], "Borrador final")

        # Resumen cuenta borradores por separado
        res = cli.get("/api/oficios/resumen/").data
        self.assertEqual(res["borradores"], 1)

        # No se puede marcar enviado sin emitir
        self.assertEqual(
            cli.post(
                f"/api/oficios/oficios/{bid2}/marcar-enviado/", format="json"
            ).status_code,
            400,
        )

        # Emitir asigna folio 0001/2026 y ya no deja eliminar
        em = cli.post(f"/api/oficios/oficios/{bid2}/emitir/", format="json")
        self.assertEqual(em.status_code, 200, em.data)
        self.assertEqual(em.data["folio"], "FIME/DIR/0001/2026")
        self.assertEqual(em.data["estado"], "emitido")
        self.assertEqual(cli.delete(f"/api/oficios/oficios/{bid2}/").status_code, 400)

    def test_multiples_firmantes_formato_rico_pdf_y_docx(self):
        self._encender("oficios")
        cli = self._cli(self.gestor)
        cuerpo_rico = (
            "[sangria] Estimados **integrantes** & *colegas* <comisión> "
            "__importante__:\n\n"
            "[centro] Texto centrado de aviso\n\n"
            "## Programa del evento\n\n"
            "- Punto uno\n"
            "- Punto dos\n\n"
            "1. Primer paso\n"
            "2. Segundo paso\n\n"
            "| Integrante | Rol |\n"
            "| --- | --- |\n"
            "| Ana Pérez | Coordinadora |\n"
            "| Luis Gómez | Logística |\n\n"
            "---\n\n"
            "[salto]\n\n"
            "[derecha] Anexo en segunda página."
        )
        for total in (1, 2, 3, 4):
            firmantes = [
                {
                    "encabezado": "Vo. Bo." if i == 2 else "Por la Comisión",
                    "puesto": self.puesto.pk if i == 1 else None,
                    "nombre": f"Firmante Número {i}",
                    "cargo": f"Cargo {i}",
                    "usar_firma_digital": False,
                }
                for i in range(1, total + 1)
            ]
            resp = cli.post(
                "/api/oficios/oficios/",
                {
                    "serie": self.dir_serie.pk,
                    "fecha": "2026-12-28",
                    "destinatario": "Comunidad FIME",
                    "asunto": f"Evento con {total} firmantes",
                    "cuerpo": cuerpo_rico,
                    "con_copia": "Archivo.\nSecretaría.",
                    "firmantes": firmantes,
                },
                format="json",
            )
            self.assertEqual(resp.status_code, 201, resp.data)
            oid = resp.data["id"]
            self.assertEqual(len(resp.data["firmantes"]), total)

            pdf_r = cli.get(f"/api/oficios/oficios/{oid}/pdf/")
            self.assertEqual(pdf_r.status_code, 200)
            self.assertTrue(pdf_r.content.startswith(b"%PDF-"))

            docx_r = self._cli(self.gestor).get(f"/api/oficios/oficios/{oid}/docx/")
            self.assertEqual(docx_r.status_code, 200)
            self.assertIn(
                "wordprocessingml.document",
                docx_r["Content-Type"],
            )
            doc_xml, nombres = _validar_docx(docx_r.content)
            self.assertIn("word/header1.xml", nombres)
            self.assertIn("word/footer1.xml", nombres)
            self.assertIn("Ana Pérez", doc_xml)
            for i in range(1, total + 1):
                self.assertIn(f"Firmante Número {i}", doc_xml)

    def test_firma_digital_png_y_congelamiento_al_emitir(self):
        self._encender("oficios")
        cli = self._cli(self.gestor)

        # Rechaza archivo inválido
        invalida = SimpleUploadedFile("x.png", b"no-es-png", content_type="image/png")
        self.assertEqual(
            cli.post(
                f"/api/oficios/firmas/{self.puesto.pk}/",
                {"archivo": invalida},
                format="multipart",
            ).status_code,
            400,
        )

        # Sube firma válida y quita fondo blanco
        valida = SimpleUploadedFile(
            "firma.png", _crear_firma_png(), content_type="image/png"
        )
        up = cli.post(
            f"/api/oficios/firmas/{self.puesto.pk}/",
            {"archivo": valida, "quitar_fondo": "true"},
            format="multipart",
        )
        self.assertEqual(up.status_code, 200, up.data)
        self.assertTrue(up.data["con_firma"])

        get_r = self._cli(self.lector).get(f"/api/oficios/firmas/{self.puesto.pk}/")
        self.assertEqual(get_r.status_code, 200)
        self.assertEqual(get_r["Content-Type"], "image/png")

        opc = cli.get("/api/oficios/opciones/").data
        puesto_opc = next(p for p in opc["puestos"] if p["id"] == self.puesto.pk)
        self.assertTrue(puesto_opc["con_firma"])

        # Emite oficio usando firma digital
        of = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2026-12-28",
                "destinatario": "Rectoría",
                "asunto": "Con firma digital",
                "cuerpo": "Texto de prueba.",
                "firmantes": [
                    {
                        "encabezado": "",
                        "puesto": self.puesto.pk,
                        "nombre": self.puesto.nombre,
                        "cargo": self.puesto.cargo,
                        "usar_firma_digital": True,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(of.status_code, 201, of.data)
        oid = of.data["id"]
        firmante_db = OficioFirmante.objects.get(oficio_id=oid)
        self.assertIsNotNone(firmante_db.firma_imagen)

        # Borra la firma del puesto: el oficio emitido conserva su snapshot PNG
        self.assertEqual(
            cli.delete(f"/api/oficios/firmas/{self.puesto.pk}/").status_code, 204
        )
        self.assertEqual(FirmaPuesto.objects.count(), 0)
        firmante_db.refresh_from_db()
        self.assertIsNotNone(firmante_db.firma_imagen)

        docx_r = cli.get(f"/api/oficios/oficios/{oid}/docx/")
        _, nombres = _validar_docx(docx_r.content)
        self.assertIn("word/media/firma_1.png", nombres)
        self.assertTrue(
            cli.get(f"/api/oficios/oficios/{oid}/pdf/").content.startswith(b"%PDF-")
        )

    @override_settings(SELLO_CLAVE="clave-hmac-prueba-oficios")
    def test_verificacion_qr_hmac_y_bloqueo_edicion(self):
        self._encender("oficios")
        cli = self._cli(self.gestor)
        of = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2026-12-28",
                "destinatario": "Control Escolar",
                "asunto": "Oficio verificable",
                "cuerpo": "Contenido sellado.",
                "con_validacion": True,
                "firmantes": [
                    {
                        "encabezado": "Atentamente",
                        "puesto": self.puesto.pk,
                        "nombre": self.puesto.nombre,
                        "cargo": self.puesto.cargo,
                        "usar_firma_digital": False,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(of.status_code, 201, of.data)
        oid = of.data["id"]
        codigo = of.data["codigo_visible"]
        self.assertTrue(codigo)

        # Bloquea editar el contenido de un oficio sellado con QR
        self.assertEqual(
            cli.patch(
                f"/api/oficios/oficios/{oid}/",
                {"asunto": "Intento de cambio"},
                format="json",
            ).status_code,
            400,
        )

        # Público: vigente
        anon = APIClient()
        ver = anon.get(f"/api/verificar/{codigo}/")
        self.assertEqual(ver.status_code, 200)
        self.assertEqual(ver.data["estado"], "vigente")
        self.assertTrue(ver.data["valido"])
        self.assertIn("T", ver.data["documento"]["fecha"])

        # Cancelado -> cancelado
        cli.post(
            f"/api/oficios/oficios/{oid}/cancelar/",
            {"motivo": "Corrección de fecha"},
            format="json",
        )
        ver_can = anon.get(f"/api/verificar/{codigo}/")
        self.assertEqual(ver_can.data["estado"], "cancelado")
        self.assertFalse(ver_can.data["valido"])

        # Alteración de datos -> alterado
        Oficio.objects.filter(pk=oid).update(asunto="Manipulado")
        ver_alt = anon.get(f"/api/verificar/{codigo}/")
        self.assertEqual(ver_alt.data["estado"], "alterado")

        # Alteración del PDF congelado -> alterado
        Oficio.objects.filter(pk=oid).update(asunto="Oficio verificable")
        ArchivoPdfOficio.objects.filter(oficio_id=oid).update(
            contenido=b"%PDF-alterado"
        )
        self.assertEqual(
            anon.get(f"/api/verificar/{codigo}/").data["estado"], "alterado"
        )

    def test_duplicar_vista_previa_machotes_y_destinatarios_recientes(self):
        self._encender("oficios")
        cli = self._cli(self.gestor)
        # Vista previa no guarda nada ni gasta folio
        prev = cli.post(
            "/api/oficios/oficios/vista-previa/",
            {
                "serie": self.dir_serie.pk,
                "asunto": "Solo prueba",
                "destinatario": "Nadie",
                "cuerpo": "**Hola**",
                "con_validacion": True,
                "firmantes": [
                    {
                        "encabezado": "Vo. Bo.",
                        "puesto": self.puesto.pk,
                        "nombre": self.puesto.nombre,
                        "cargo": self.puesto.cargo,
                        "usar_firma_digital": False,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(prev.status_code, 200)
        self.assertTrue(prev.content.startswith(b"%PDF-"))
        self.assertEqual(Oficio.objects.count(), 0)

        # Crear oficio y duplicar como borrador
        orig = cli.post(
            "/api/oficios/oficios/",
            {
                "serie": self.dir_serie.pk,
                "fecha": "2026-12-28",
                "destinatario": "Mtro. Destinatario Frecuente",
                "cargo_destinatario": "Jefe de Área",
                "dependencia": "UAdeC",
                "asunto": "Original",
                "cuerpo": "Texto base",
                "firmantes": [
                    {"puesto": self.puesto.pk, "encabezado": ""},
                    {"puesto": self.puesto2.pk, "encabezado": "Vo. Bo."},
                ],
            },
            format="json",
        ).data
        dup = cli.post(f"/api/oficios/oficios/{orig['id']}/duplicar/", format="json")
        self.assertEqual(dup.status_code, 201)
        self.assertIsNone(dup.data["folio"])
        self.assertEqual(dup.data["estado"], "borrador")
        self.assertEqual(len(dup.data["firmantes"]), 2)

        opc = cli.get("/api/oficios/opciones/").data
        self.assertTrue(
            any(
                d["destinatario"] == "Mtro. Destinatario Frecuente"
                for d in opc["destinatarios_recientes"]
            )
        )

        # CRUD de machotes
        tpl = cli.post(
            "/api/oficios/plantillas/",
            {
                "nombre": "Machote propio",
                "descripcion": "Uso interno",
                "asunto": "Asunto",
                "cuerpo": "Cuerpo",
                "firmantes_base": [{"encabezado": "Vo. Bo.", "nombre": "Juan"}],
            },
            format="json",
        )
        self.assertEqual(tpl.status_code, 201, tpl.data)
        tid = tpl.data["id"]
        self.assertEqual(
            cli.patch(
                f"/api/oficios/plantillas/{tid}/",
                {"activa": False},
                format="json",
            ).data["activa"],
            False,
        )
        self.assertEqual(cli.delete(f"/api/oficios/plantillas/{tid}/").status_code, 204)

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
                "asistentes": [{"nombre": "Director", "fue": True}],
                "puntos": [{"titulo": "Avances"}, {"titulo": "Pendientes"}],
                "resumen": "Se acordó actualizar los talleres.",
            },
            format="json",
        )
        self.assertEqual(m.status_code, 201, m.data)
        self.assertEqual(m.data["folio"], f"MIN-0001/{hoy.year}")
        mid = m.data["id"]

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

        self.assertEqual(
            self._cli(self.otro)
            .patch(
                f"/api/oficios/acuerdos/{aid}/",
                {"estado": "cumplido"},
                format="json",
            )
            .status_code,
            404,
        )

        upd = self._cli(self.lector).patch(
            f"/api/oficios/acuerdos/{aid}/",
            {"estado": "cumplido", "nota_avance": "Todos vigentes"},
            format="json",
        )
        self.assertEqual(upd.status_code, 200, upd.data)
        self.assertIsNotNone(upd.data["cumplido_en"])

        ap = cli.post(f"/api/oficios/minutas/{mid}/aprobar/", format="json")
        self.assertEqual(ap.status_code, 200)
        self.assertEqual(ap.data["estado"], "aprobada")
        pdf_m = self._cli(self.lector).get(f"/api/oficios/minutas/{mid}/pdf/")
        self.assertEqual(pdf_m.status_code, 200)
        self.assertTrue(pdf_m.content.startswith(b"%PDF-"))

        ax = cli.get("/api/oficios/acuerdos/excel/?estado=todos")
        self.assertEqual(ax.status_code, 200)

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


class VaciarOficiosTest(TestCase):
    """vaciar_documentos limpia oficios/firmantes/PDFs y conserva catálogos."""

    def test_vaciar_conserva_series_machotes_y_firmas(self):
        call_command("cargar_inicial", stdout=io.StringIO())
        hoy = timezone.localdate()
        serie = SerieOficio.objects.get(prefijo="FIME/DIR")
        puesto = Puesto.objects.create(cargo="Director", nombre="Dr. Test")
        FirmaPuesto.objects.create(puesto=puesto, imagen=_crear_firma_png())
        oficio = Oficio.objects.create(
            serie=serie,
            anio=hoy.year,
            consecutivo=9,
            folio=f"FIME/DIR/0009/{hoy.year}",
            fecha=hoy,
            destinatario="X",
            asunto="Y",
        )
        OficioFirmante.objects.create(oficio=oficio, orden=1, nombre="Dr. Test")
        ArchivoPdfOficio.objects.create(oficio=oficio, contenido=b"%PDF-1.4")
        minuta = Minuta.objects.create(
            anio=hoy.year,
            consecutivo=1,
            folio=f"MIN-0001/{hoy.year}",
            titulo="Junta",
            fecha=hoy,
        )
        Acuerdo.objects.create(minuta=minuta, descripcion="Acuerdo 1")

        call_command("vaciar_documentos", "--confirmar", stdout=io.StringIO())

        self.assertEqual(Acuerdo.objects.count(), 0)
        self.assertEqual(Minuta.objects.count(), 0)
        self.assertEqual(ArchivoPdfOficio.objects.count(), 0)
        self.assertEqual(OficioFirmante.objects.count(), 0)
        self.assertEqual(Oficio.objects.count(), 0)
        self.assertEqual(SerieOficio.objects.count(), 4)
        self.assertEqual(PlantillaOficio.objects.count(), 5)
        self.assertEqual(FirmaPuesto.objects.count(), 1)
