"""Pruebas completas del módulo Badges (Open Badges 3.0)."""

import io
import json
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import load_workbook
from PIL import Image, PngImagePlugin
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from badges.crypto import (
    verificar_credencial_json,
    verificar_jwt,
)
from badges.imagen import extraer_de_png
from badges.models import Credencial, Insignia
from constancias.models import Alumno, Carrera, Empleado, Permisos, PlanEstudios
from constancias.tests import personal
from privacidad.expediente import _hojas
from solicitudes.models import Cuenta


def _png_prueba(ancho=120, alto=80, color=(40, 120, 200)) -> bytes:
    img = Image.new("RGB", (ancho, alto), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class BadgesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        carrera = Carrera.objects.create(nombre="Sistemas", siglas="ISC")
        PlanEstudios.objects.create(carrera=carrera, clave="A01", duracion_semestres=9)
        cls.admin = User.objects.create_user("admin_bg", password="x", is_staff=True)
        cls.lector = personal("lector_bg", password="x")
        Permisos.objects.filter(usuario=cls.lector).update(usa_badges=True)
        cls.gestor = personal("gestor_bg", password="x")
        Permisos.objects.filter(usuario=cls.gestor).update(
            usa_badges=True, maneja_badges=True
        )
        cls.alumno = Alumno.objects.create(
            matricula="25001122",
            nombre="ANA LÓPEZ PÉREZ",
            carrera="Sistemas",
            plan="A01",
            semestre=4,
            correo="ana@uadec.edu.mx",
        )
        cls.alumno2 = Alumno.objects.create(
            matricula="25003344",
            nombre="LUIS MARTÍNEZ",
            carrera="Sistemas",
            plan="A01",
            semestre=6,
            correo="luis@uadec.edu.mx",
        )
        cls.empleado = Empleado.objects.create(
            expediente="EMP-901",
            nombre="ING. MARÍA TORRES",
            puesto="Docente",
        )

    def _cliente_jwt(self, usuario) -> APIClient:
        cliente = APIClient()
        token = str(RefreshToken.for_user(usuario).access_token)
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def _encender(self, *claves):
        for clave in claves:
            EstadoModulo.objects.update_or_create(
                clave=clave, defaults={"activo": True}
            )

    def _crear_python(self, cliente=None) -> dict:
        c = cliente or self._cliente_jwt(self.gestor)
        r = c.post(
            "/api/badges/insignias/",
            {
                "nombre": "Programador Jr. en Python",
                "tipo": "MicroCredential",
                "descripcion": "Domina fundamentos, estructuras de datos y scripts.",
                "criterios": "Aprobar proyecto práctico y evaluación técnica.",
                "etiquetas": "Python, Programación, Backend",
                "color_acento": "#d9b44f",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def test_catalogo_arranca_limpio_y_modulo_apagado(self):
        self.assertEqual(Insignia.objects.count(), 0)
        self.assertEqual(Credencial.objects.count(), 0)

        cliente = self._cliente_jwt(self.admin)
        r = cliente.get("/api/badges/insignias/")
        self.assertEqual(r.status_code, 403)
        self.assertIn("apagado", str(r.data["detail"]))

        anon = APIClient()
        self.assertEqual(anon.get("/.well-known/did.json").status_code, 404)
        self.assertEqual(anon.get("/api/badges/publico/emisor/").status_code, 404)

    def test_permisos_y_catalogo_con_imagen(self):
        self._encender("badges")
        lector = self._cliente_jwt(self.lector)
        gestor = self._cliente_jwt(self.gestor)

        self.assertEqual(lector.get("/api/badges/insignias/").status_code, 200)
        r_deneg = lector.post(
            "/api/badges/insignias/",
            {
                "nombre": "No permitida",
                "descripcion": "d",
                "criterios": "c",
            },
            format="json",
        )
        self.assertEqual(r_deneg.status_code, 403)
        self.assertEqual(lector.get("/api/badges/credenciales/excel/").status_code, 403)

        ins = self._crear_python(gestor)
        self.assertEqual(ins["clave"], "programador-jr-en-python")
        self.assertFalse(ins["con_imagen"])

        # Subir archivo inválido -> 400
        malo = SimpleUploadedFile("malo.png", b"no-es-png", content_type="image/png")
        r_malo = gestor.post(
            f"/api/badges/insignias/{ins['id']}/imagen/",
            {"imagen": malo},
            format="multipart",
        )
        self.assertEqual(r_malo.status_code, 400)

        # Subir PNG válido -> normalizado 512x512
        bueno = SimpleUploadedFile(
            "python.png", _png_prueba(), content_type="image/png"
        )
        r_ok = gestor.post(
            f"/api/badges/insignias/{ins['id']}/imagen/",
            {"imagen": bueno},
            format="multipart",
        )
        self.assertEqual(r_ok.status_code, 200, r_ok.data)
        self.assertTrue(r_ok.data["con_imagen"])

        anon = APIClient()
        r_img = anon.get(f"/api/badges/publico/insignias/{ins['clave']}/imagen.png")
        self.assertEqual(r_img.status_code, 200)
        with Image.open(io.BytesIO(r_img.content)) as im:
            self.assertEqual(im.size, (512, 512))

        # Quitar imagen vuelve al emblema FIME generado
        r_del = gestor.delete(f"/api/badges/insignias/{ins['id']}/imagen/")
        self.assertEqual(r_del.status_code, 204)
        r_auto = anon.get(f"/api/badges/publico/insignias/{ins['clave']}/imagen.png")
        self.assertEqual(r_auto.status_code, 200)
        with Image.open(io.BytesIO(r_auto.content)) as im:
            self.assertEqual(im.size, (512, 512))

    def test_did_web_y_emision_criptografica_ob3(self):
        self._encender("badges")
        anon = APIClient()
        r_did = anon.get("/.well-known/did.json")
        self.assertEqual(r_did.status_code, 200)
        self.assertTrue(r_did.data["id"].startswith("did:web:"))
        jwk = r_did.data["verificationMethod"][0]["publicKeyJwk"]
        self.assertEqual((jwk["kty"], jwk["crv"]), ("OKP", "Ed25519"))

        gestor = self._cliente_jwt(self.gestor)
        ins = self._crear_python(gestor)

        # Alumno
        r_al = gestor.post(
            "/api/badges/credenciales/",
            {
                "insignia": ins["id"],
                "matricula": self.alumno.matricula,
                "evidencia_url": "https://github.com/ejemplo/proyecto-python",
                "evidencia_nota": "Proyecto final aprobado con 98.",
            },
            format="json",
        )
        self.assertEqual(r_al.status_code, 201, r_al.data)
        codigo = r_al.data["codigo"]
        cred_json = r_al.data["credencial_json"]
        jwt_tok = r_al.data["jwt_firmado"]

        self.assertIn("OpenBadgeCredential", cred_json["type"])
        self.assertEqual(
            cred_json["@context"][0], "https://www.w3.org/ns/credentials/v2"
        )
        self.assertEqual(cred_json["proof"]["cryptosuite"], "eddsa-jcs-2022")
        self.assertTrue(
            cred_json["credentialSubject"]["identifier"][0]["identityHash"].startswith(
                "sha256$"
            )
        )
        self.assertTrue(verificar_credencial_json(cred_json))
        dec = verificar_jwt(jwt_tok)
        self.assertIsNotNone(dec)
        self.assertEqual(dec["credentialSubject"]["name"], self.alumno.nombre)

        # Empleado y externo
        r_emp = gestor.post(
            "/api/badges/credenciales/",
            {"insignia": ins["id"], "expediente": self.empleado.expediente},
            format="json",
        )
        self.assertEqual(r_emp.status_code, 201, r_emp.data)
        self.assertEqual(r_emp.data["tipo_receptor"], "empleado")

        r_ext = gestor.post(
            "/api/badges/credenciales/",
            {
                "insignia": ins["id"],
                "receptor_nombre": "Carlos Externo",
                "receptor_correo": "carlos@ejemplo.org",
            },
            format="json",
        )
        self.assertEqual(r_ext.status_code, 201, r_ext.data)
        self.assertEqual(r_ext.data["tipo_receptor"], "externo")

        # Emisión masiva: omite duplicado de alumno1, emite a alumno2, reporta error
        r_mas = gestor.post(
            "/api/badges/credenciales/masivo/",
            {
                "insignia": ins["id"],
                "matriculas": [self.alumno.matricula, self.alumno2.matricula, "999999"],
                "externos": [
                    {"nombre": "Carlos Externo", "correo": "carlos@ejemplo.org"}
                ],
            },
            format="json",
        )
        self.assertEqual(r_mas.status_code, 201, r_mas.data)
        self.assertEqual(r_mas.data["emitidas_count"], 1)
        self.assertEqual(len(r_mas.data["omitidas"]), 2)
        self.assertEqual(len(r_mas.data["errores"]), 1)

        # Verificación pública válida (no expone correo)
        r_ver = anon.get(f"/api/badges/publico/verificar/{codigo}/")
        self.assertEqual(r_ver.status_code, 200)
        self.assertTrue(r_ver.data["valido"])
        self.assertEqual(r_ver.data["estado"], "vigente")
        self.assertNotIn("receptor_correo", r_ver.data["credencial"])
        self.assertIn(
            "linkedin.com/profile/add", r_ver.data["credencial"]["url_linkedin"]
        )

        # Detección de alteración en BD
        cred_obj = Credencial.objects.get(codigo=codigo)
        alterado = dict(cred_obj.credencial_json)
        alterado["name"] = "OTRA INSIGNIA FALSA"
        Credencial.objects.filter(pk=cred_obj.pk).update(credencial_json=alterado)
        r_alt = anon.get(f"/api/badges/publico/verificar/{codigo}/")
        self.assertFalse(r_alt.data["valido"])
        self.assertEqual(r_alt.data["estado"], "alterada")

    def test_png_horneado_jwt_pdf_excel_y_revocacion(self):
        self._encender("badges")
        gestor = self._cliente_jwt(self.gestor)
        anon = APIClient()
        ins = self._crear_python(gestor)

        r_al = gestor.post(
            "/api/badges/credenciales/",
            {"insignia": ins["id"], "matricula": self.alumno.matricula},
            format="json",
        )
        cred_id = r_al.data["id"]
        codigo = r_al.data["codigo"]

        # Baked PNG round-trip
        r_png = anon.get(
            f"/api/badges/publico/credenciales/{codigo}/imagen.png?descargar=1"
        )
        self.assertEqual(r_png.status_code, 200)
        self.assertEqual(r_png["Content-Type"], "image/png")
        extraido = extraer_de_png(r_png.content)
        self.assertIsNotNone(extraido)

        subido = SimpleUploadedFile(
            "badge.png", r_png.content, content_type="image/png"
        )
        r_ver_png = anon.post(
            "/api/badges/publico/verificar-archivo/",
            {"archivo": subido},
            format="multipart",
        )
        self.assertEqual(r_ver_png.status_code, 200, r_ver_png.data)
        self.assertTrue(r_ver_png.data["valido"])
        self.assertEqual(r_ver_png.data["estado"], "vigente")

        # PNG alterado debe fallar verificación criptográfica
        datos_alt = json.loads(extraido)
        datos_alt["credentialSubject"]["name"] = "IMPOSTOR"
        img_alt = Image.open(io.BytesIO(_png_prueba()))
        info = PngImagePlugin.PngInfo()
        info.add_itxt("openbadgecredential", json.dumps(datos_alt))
        buf = io.BytesIO()
        img_alt.save(buf, format="PNG", pnginfo=info)
        malo = SimpleUploadedFile(
            "alterado.png", buf.getvalue(), content_type="image/png"
        )
        r_ver_malo = anon.post(
            "/api/badges/publico/verificar-archivo/",
            {"archivo": malo},
            format="multipart",
        )
        self.assertFalse(r_ver_malo.data["valido"])
        self.assertEqual(r_ver_malo.data["estado"], "alterada")

        # VC-JWT endpoint + verificador
        r_jwt = anon.get(f"/api/badges/publico/credenciales/{codigo}/jwt/")
        self.assertEqual(r_jwt.status_code, 200)
        self.assertIn("vc+jwt", r_jwt["Content-Type"])
        r_ver_jwt = anon.post(
            "/api/badges/publico/verificar-archivo/",
            {"jwt": r_jwt.content.decode("utf-8")},
            format="json",
        )
        self.assertTrue(r_ver_jwt.data["valido"])

        # PDF y Excel
        r_pdf = anon.get(f"/api/badges/publico/credenciales/{codigo}/pdf/")
        self.assertEqual(r_pdf.status_code, 200)
        self.assertTrue(r_pdf.content.startswith(b"%PDF-"))
        self.assertEqual(r_pdf["Cache-Control"], "private, no-store")

        r_xlsx = gestor.get("/api/badges/credenciales/excel/")
        self.assertEqual(r_xlsx.status_code, 200)
        self.assertEqual(r_xlsx["Cache-Control"], "private, no-store")
        libro = load_workbook(io.BytesIO(r_xlsx.content))
        self.assertEqual(libro.active.max_row, 2)

        # Revocación obligatoria con motivo y lista OBv3
        r_sin = gestor.post(
            f"/api/badges/credenciales/{cred_id}/revocar/",
            {"motivo": ""},
            format="json",
        )
        self.assertEqual(r_sin.status_code, 400)
        r_rev = gestor.post(
            f"/api/badges/credenciales/{cred_id}/revocar/",
            {"motivo": "Error en registro de evaluación."},
            format="json",
        )
        self.assertEqual(r_rev.status_code, 200)
        self.assertEqual(r_rev.data["estado"], "revocada")

        # Segunda revocación rechazada
        self.assertEqual(
            gestor.post(
                f"/api/badges/credenciales/{cred_id}/revocar/",
                {"motivo": "Otra vez"},
                format="json",
            ).status_code,
            400,
        )

        # Aparece en lista pública 1EdTechRevocationList y marca inválida
        r_list = anon.get("/api/badges/publico/revocaciones/")
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(r_list.data["type"], "1EdTechRevocationList")
        self.assertEqual(len(r_list.data["revokedAssertions"]), 1)
        self.assertEqual(
            r_list.data["revokedAssertions"][0]["revocationReason"],
            "Error en registro de evaluación.",
        )
        r_ver_rev = anon.get(f"/api/badges/publico/verificar/{codigo}/")
        self.assertFalse(r_ver_rev.data["valido"])
        self.assertEqual(r_ver_rev.data["estado"], "revocada")

    @override_settings(
        ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1", "alumnos.fime.test"],
        DOMINIO_ALUMNOS="alumnos.fime.test",
        DIRECCION_ALUMNOS="https://alumnos.fime.test",
    )
    def test_integraciones_portal_busqueda_expediente_arco_tablero_y_vaciar(self):
        self._encender("badges", "solicitudes", "tablero")
        Permisos.objects.filter(usuario=self.admin).update(usa_tablero=True)
        gestor = self._cliente_jwt(self.gestor)
        admin = self._cliente_jwt(self.admin)
        ins = self._crear_python(gestor)

        r_al = gestor.post(
            "/api/badges/credenciales/",
            {"insignia": ins["id"], "matricula": self.alumno.matricula},
            format="json",
        )
        folio = r_al.data["folio"]
        codigo = r_al.data["codigo"]

        # Buscador universal por folio BG- y por nombre de insignia
        r_bus = gestor.get(f"/api/buscar/?q={folio}")
        self.assertEqual(r_bus.status_code, 200)
        self.assertTrue(any(x["grupo"] == "Badges" for x in r_bus.data["resultados"]))

        # Expediente 360°
        r_exp = gestor.get(f"/api/expediente/{self.alumno.matricula}/")
        self.assertEqual(r_exp.status_code, 200)
        self.assertEqual(len(r_exp.data["badges"]), 1)

        # Portal del alumno
        cuenta = Cuenta.objects.create(alumno=self.alumno, contrasena="x")
        c_alumno = APIClient()
        c_alumno.force_authenticate(user=cuenta)
        r_portal = c_alumno.get("/api/portal/")
        self.assertEqual(r_portal.status_code, 200)
        self.assertEqual(len(r_portal.data["badges"]), 1)

        # Hoja ARCO
        hojas = _hojas(self.alumno)
        self.assertIn("Insignias", hojas)
        self.assertEqual(len(hojas["Insignias"][1]), 1)

        # Tablero y PDF ejecutivo
        hoy = date.today()
        desde = (hoy - timedelta(days=5)).isoformat()
        hasta = hoy.isoformat()
        r_tab = admin.get(f"/api/tablero/resumen/?desde={desde}&hasta={hasta}")
        self.assertEqual(r_tab.status_code, 200)
        self.assertEqual(r_tab.data["secciones"]["badges"]["emitidas_periodo"], 1)
        r_tab_pdf = admin.get(f"/api/tablero/informe.pdf?desde={desde}&hasta={hasta}")
        self.assertEqual(r_tab_pdf.status_code, 200)
        self.assertTrue(r_tab_pdf.content.startswith(b"%PDF-"))

        # Dominio de alumnos: permite públicos, bloquea CRUD de personal
        ext = APIClient()
        self.assertEqual(
            ext.get("/.well-known/did.json", HTTP_HOST="alumnos.fime.test").status_code,
            200,
        )
        self.assertEqual(
            ext.get(
                f"/api/badges/publico/verificar/{codigo}/",
                HTTP_HOST="alumnos.fime.test",
            ).status_code,
            200,
        )
        self.assertEqual(
            ext.get(
                "/api/badges/insignias/", HTTP_HOST="alumnos.fime.test"
            ).status_code,
            404,
        )

        # vaciar_documentos borra Credencial pero conserva Insignia
        call_command("vaciar_documentos", "--confirmar", stdout=io.StringIO())
        self.assertEqual(Credencial.objects.count(), 0)
        self.assertEqual(Insignia.objects.count(), 1)

        # Verificar que el comando generar_llave_badges funciona
        salida = io.StringIO()
        call_command("generar_llave_badges", stdout=salida)
        self.assertIn("BADGES_LLAVE_PRIVADA=", salida.getvalue())

    def test_fecha_vencimiento_y_revocar_portal_apagado(self):
        self._encender("badges", "solicitudes")
        gestor = self._cliente_jwt(self.gestor)
        ins = self._crear_python(gestor)
        ayer = (timezone.now() - timedelta(days=1)).isoformat()
        r = gestor.post(
            "/api/badges/credenciales/",
            {
                "insignia": ins["id"],
                "matricula": self.alumno.matricula,
                "vence_en": ayer,
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["estado"], "vencida")
        r_ver = APIClient().get(f"/api/badges/publico/verificar/{r.data['codigo']}/")
        self.assertFalse(r_ver.data["valido"])
        self.assertEqual(r_ver.data["estado"], "vencida")
