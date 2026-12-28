"""Pruebas integrales del módulo Cursos y diplomados (LMS ligero)."""

from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from badges.models import Credencial, Insignia
from constancias.models import Alumno, Permisos
from cursos.models import (
    AvanceLeccion,
    CuentaExterna,
    Curso,
    EntregaCurso,
    InscripcionCurso,
    IntentoEvaluacion,
)
from pagos.models import Concepto, Ficha, Pago, Tercero
from solicitudes.acceso import guardar_contrasena

PDF_VALIDO = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _encender(*claves: str) -> None:
    for clave in claves:
        EstadoModulo.objects.update_or_create(clave=clave, defaults={"activo": True})


def _jwt(user: User) -> APIClient:
    c = APIClient()
    token = RefreshToken.for_user(user).access_token
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return c


class CursosTest(TestCase):
    """Cubre catálogo limpio, seguridad, LMS gratis/de pago, QR, Badges y ARCO."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.gestor = User.objects.create_user("gestor", password="x")
        Permisos.objects.create(usuario=cls.gestor, usa_cursos=True, maneja_cursos=True)
        cls.lector = User.objects.create_user("lector", password="x")
        Permisos.objects.create(usuario=cls.lector, usa_cursos=True)
        cls.sin_permiso = User.objects.create_user("otro", password="x")
        Permisos.objects.create(usuario=cls.sin_permiso)
        cls.caja = User.objects.create_user("caja", password="x")
        Permisos.objects.create(usuario=cls.caja, usa_pagos=True, confirma_pagos=True)

        cls.alumno = Alumno.objects.create(
            matricula="25001122",
            nombre="ANA LÓPEZ PÉREZ",
            carrera="Ingeniería en Sistemas Computacionales",
            correo="ana@uadec.edu.mx",
        )
        guardar_contrasena(cls.alumno, "ClaveAlumno123")

        cls.concepto = Concepto.objects.create(
            clave=77,
            nombre="Diplomado Python FIME",
            precio=Decimal("1500.00"),
            para=["alumno", "exalumno", "externo"],
            activo=True,
        )
        cls.insignia = Insignia.objects.create(
            clave="programador-jr-python",
            nombre="Programador Jr. en Python",
            tipo=Insignia.Tipo.MICROCREDENTIAL,
            descripcion="Fundamentos de Python.",
            criterios="Completar curso y proyecto.",
            activa=True,
            creada_por=cls.admin,
        )

    def _crear_curso_completo(self, *, con_costo=False, con_badge=True, cupo=None):
        staff = _jwt(self.gestor)
        r = staff.post(
            "/api/cursos/catalogo/",
            {
                "clave": "python-jr-2027" if not con_costo else "diplomado-py-pago",
                "titulo": "Python Jr. FIME" if not con_costo else "Diplomado Python",
                "tipo": "curso" if not con_costo else "diplomado",
                "modalidad": "en_linea",
                "descripcion": "Curso práctico de Python.",
                "instructor_nombre": "Ing. Roberto Díaz",
                "duracion_horas": 20,
                "cupo": cupo,
                "concepto": self.concepto.id if con_costo else None,
                "insignia": self.insignia.id if con_badge else None,
                "requiere_proyecto": not con_costo,
                "instrucciones_proyecto": "Sube repositorio o PDF.",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        curso_id = r.data["id"]

        mod = staff.post(
            f"/api/cursos/catalogo/{curso_id}/modulos/",
            {"titulo": "Módulo 1", "orden": 1},
            format="json",
        )
        self.assertEqual(mod.status_code, 201)
        lec = staff.post(
            f"/api/cursos/modulos/{mod.data['id']}/lecciones/",
            {
                "titulo": "Introducción",
                "contenido": "Bienvenida.",
                "video_url": "https://www.youtube.com/watch?v=ejemplo123",
                "duracion_min": 20,
                "orden": 1,
                "obligatoria": True,
            },
            format="json",
        )
        self.assertEqual(lec.status_code, 201, lec.data)
        ev = staff.post(
            f"/api/cursos/catalogo/{curso_id}/evaluaciones/",
            {
                "titulo": "Evaluación final",
                "calificacion_minima": 70,
                "intentos_maximos": 2,
                "orden": 1,
            },
            format="json",
        )
        self.assertEqual(ev.status_code, 201)
        preg = staff.post(
            f"/api/cursos/evaluaciones/{ev.data['id']}/preguntas/",
            {
                "enunciado": "¿Qué palabra define una función en Python?",
                "opciones": ["func", "def", "function"],
                "correcta": 1,
                "orden": 1,
            },
            format="json",
        )
        self.assertEqual(preg.status_code, 201)
        pub = staff.post(
            f"/api/cursos/catalogo/{curso_id}/publicar/",
            {"publicado": True},
            format="json",
        )
        self.assertEqual(pub.status_code, 200)
        return curso_id, mod.data["id"], lec.data["id"], ev.data["id"], preg.data["id"]

    def test_modulo_apagado_de_fabrica_y_catalogo_vacio(self):
        self.assertEqual(Curso.objects.count(), 0)
        self.assertEqual(_jwt(self.admin).get("/api/cursos/catalogo/").status_code, 403)
        self.assertEqual(
            APIClient().get("/api/cursos/publico/catalogo/").status_code, 404
        )
        _encender("cursos")
        self.assertEqual(
            _jwt(self.sin_permiso).get("/api/cursos/catalogo/").status_code, 403
        )
        res = APIClient().get("/api/cursos/publico/catalogo/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, [])

    def test_validaciones_pdf_y_urls_inseguras(self):
        _encender("cursos")
        _, _, lec_id, _, _ = self._crear_curso_completo()
        staff = _jwt(self.gestor)
        # Rechazar javascript: y ftp://
        r = staff.patch(
            f"/api/cursos/lecciones/{lec_id}/",
            {"video_url": "javascript:alert(1)"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        r = staff.patch(
            f"/api/cursos/lecciones/{lec_id}/",
            {"enlace_url": "ftp://servidor.local/archivo"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        # Rechazar no-PDF
        malo = SimpleUploadedFile(
            "virus.pdf", b"NOT_A_PDF", content_type="application/pdf"
        )
        r = staff.post(
            f"/api/cursos/lecciones/{lec_id}/pdf/",
            {"archivo": malo},
            format="multipart",
        )
        self.assertEqual(r.status_code, 400)
        # Aceptar PDF válido, descargar y eliminar
        bueno = SimpleUploadedFile(
            "guia.pdf", PDF_VALIDO, content_type="application/pdf"
        )
        r = staff.post(
            f"/api/cursos/lecciones/{lec_id}/pdf/",
            {"archivo": bueno},
            format="multipart",
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["con_pdf"])
        descarga = staff.get(f"/api/cursos/lecciones/{lec_id}/pdf/")
        self.assertEqual(descarga.status_code, 200)
        self.assertTrue(descarga.content.startswith(b"%PDF-"))
        self.assertEqual(descarga["X-Content-Type-Options"], "nosniff")
        borrado = staff.delete(f"/api/cursos/lecciones/{lec_id}/pdf/")
        self.assertEqual(borrado.status_code, 204)

    def test_flujo_completo_gratuito_alumno_con_badge_y_verificacion_qr(self):
        _encender("cursos", "solicitudes", "badges", "tablero")
        curso_id, _, lec_id, ev_id, preg_id = self._crear_curso_completo(
            con_costo=False, con_badge=True
        )
        staff = _jwt(self.gestor)
        bueno = SimpleUploadedFile(
            "guia.pdf", PDF_VALIDO, content_type="application/pdf"
        )
        staff.post(
            f"/api/cursos/lecciones/{lec_id}/pdf/",
            {"archivo": bueno},
            format="multipart",
        )

        # Alumno inicia sesión en /api/portal/entrar/
        alumno_cli = APIClient()
        ent = alumno_cli.post(
            "/api/portal/entrar/",
            {"matricula": "25001122", "contrasena": "ClaveAlumno123"},
            format="json",
        )
        self.assertEqual(ent.status_code, 200)

        # Se inscribe en curso gratuito
        ins_res = alumno_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "python-jr-2027"},
            format="json",
        )
        self.assertEqual(ins_res.status_code, 201)
        self.assertEqual(ins_res.data["estado"], "activa")
        ins_id = ins_res.data["id"]

        # Aula NO filtra índice de respuesta correcta
        aula = alumno_cli.get("/api/cursos/aula/cursos/python-jr-2027/")
        self.assertEqual(aula.status_code, 200)
        pregunta = aula.data["evaluaciones"][0]["preguntas"][0]
        self.assertNotIn("correcta", pregunta)

        # Descarga PDF de lección
        pdf_lec = alumno_cli.get(f"/api/cursos/aula/lecciones/{lec_id}/pdf/")
        self.assertEqual(pdf_lec.status_code, 200)

        # Completa lección obligatoria
        comp = alumno_cli.post(
            f"/api/cursos/aula/lecciones/{lec_id}/completar/",
            {"completada": True},
            format="json",
        )
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.data["progreso"]["porcentaje_lecciones"], 100)
        self.assertEqual(comp.data["estado_inscripcion"], "activa")

        # Intento 1 reprobado, intento 2 aprobado
        mal = alumno_cli.post(
            f"/api/cursos/aula/evaluaciones/{ev_id}/intentar/",
            {"respuestas": {str(preg_id): 0}},
            format="json",
        )
        self.assertEqual(mal.status_code, 200)
        self.assertFalse(mal.data["intento"]["aprobado"])
        bien = alumno_cli.post(
            f"/api/cursos/aula/evaluaciones/{ev_id}/intentar/",
            {"respuestas": {str(preg_id): 1}},
            format="json",
        )
        self.assertEqual(bien.status_code, 200)
        self.assertTrue(bien.data["intento"]["aprobado"])

        # Tercer intento rechazado por límite
        extra = alumno_cli.post(
            f"/api/cursos/aula/evaluaciones/{ev_id}/intentar/",
            {"respuestas": {str(preg_id): 1}},
            format="json",
        )
        self.assertEqual(extra.status_code, 400)

        # Envía proyecto (PDF + URL)
        proy = SimpleUploadedFile(
            "proyecto.pdf", PDF_VALIDO, content_type="application/pdf"
        )
        ent_res = alumno_cli.post(
            f"/api/cursos/aula/cursos/{curso_id}/entrega/",
            {
                "url_entrega": "https://github.com/ejemplo/python-jr",
                "nota": "Entrega lista.",
                "archivo": proy,
            },
            format="multipart",
        )
        self.assertEqual(ent_res.status_code, 200)

        # Staff aprueba proyecto -> cierra curso y emite Open Badge 3.0
        rev = staff.post(
            f"/api/cursos/inscripciones/{ins_id}/revisar-entrega/",
            {"estado": "aprobada", "retroalimentacion": "Excelente."},
            format="json",
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.data["estado"], "completada")
        self.assertTrue(rev.data["badge_codigo"])
        codigo = rev.data["codigo"]

        # Descarga constancia PDF desde alumno y desde staff
        pdf_al = alumno_cli.get(
            f"/api/cursos/aula/inscripciones/{ins_id}/constancia.pdf"
        )
        self.assertEqual(pdf_al.status_code, 200)
        self.assertTrue(pdf_al.content.startswith(b"%PDF-"))
        pdf_st = staff.get(f"/api/cursos/inscripciones/{ins_id}/constancia.pdf")
        self.assertEqual(pdf_st.status_code, 200)

        # Excel
        xls = staff.get("/api/cursos/inscripciones/excel/")
        self.assertEqual(xls.status_code, 200)
        self.assertIn("spreadsheetml", xls["Content-Type"])

        # Verificación pública sigue funcionando aunque se apague el módulo
        EstadoModulo.objects.update_or_create(
            clave="cursos", defaults={"activo": False}
        )
        ver = APIClient().get(f"/api/cursos/publico/verificar/{codigo}/")
        self.assertEqual(ver.status_code, 200)
        self.assertTrue(ver.data["valida"])
        self.assertEqual(ver.data["badge_codigo"], rev.data["badge_codigo"])

        # Reencender para comprobar portal, buscador, expediente y tablero
        _encender("cursos")
        portal = alumno_cli.get("/api/portal/")
        self.assertEqual(portal.status_code, 200)
        self.assertEqual(len(portal.data["cursos"]["inscripciones"]), 1)

        admin_cli = _jwt(self.admin)
        busc = admin_cli.get(f"/api/buscar/?q=CUR-{ins_id:04d}")
        self.assertEqual(busc.status_code, 200)
        self.assertTrue(any(r["grupo"] == "Cursos" for r in busc.data["resultados"]))

        exp = admin_cli.get(f"/api/expediente/{self.alumno.matricula}/")
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(len(exp.data["cursos"]), 1)

        tab = admin_cli.get("/api/tablero/resumen/")
        self.assertEqual(tab.status_code, 200)
        self.assertEqual(tab.data["secciones"]["cursos"]["completadas_periodo"], 1)

        from openpyxl import load_workbook

        from privacidad.expediente import en_excel

        arco = en_excel(self.alumno)
        self.assertEqual(arco.status_code, 200)
        libro = load_workbook(BytesIO(arco.content))
        self.assertIn("Cursos", libro.sheetnames)
        self.assertEqual(libro["Cursos"].max_row, 2)

    def test_flujo_externo_con_pago_aislamiento_portal_y_vaciar_documentos(self):
        _encender("cursos", "pagos", "solicitudes", "badges")
        _, _, lec_id, ev_id, preg_id = self._crear_curso_completo(
            con_costo=True, con_badge=True, cupo=1
        )
        ext_cli = APIClient()
        reg = ext_cli.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "Carlos Externo",
                "correo": "carlos@externo.mx",
                "telefono": "8440001122",
                "contrasena": "ClaveSegura2027",
            },
            format="json",
        )
        self.assertEqual(reg.status_code, 201)

        # Cuenta externa NO entra al portal de alumnos
        portal_ext = ext_cli.get("/api/portal/")
        self.assertEqual(portal_ext.status_code, 200)
        self.assertIsNone(portal_ext.data["alumno"])
        self.assertEqual(
            ext_cli.post("/api/portal/pedir/", {}, format="json").status_code, 401
        )

        # Se inscribe en curso de pago -> genera ficha en pagos y bloquea aula
        ins_res = ext_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "diplomado-py-pago"},
            format="json",
        )
        self.assertEqual(ins_res.status_code, 201)
        self.assertEqual(ins_res.data["estado"], "pendiente_pago")
        self.assertTrue(ins_res.data["ficha_referencia"])
        ficha = Ficha.objects.get(referencia=ins_res.data["ficha_referencia"])
        self.assertEqual(ficha.tercero.nombre, "Carlos Externo")

        bloqueado = ext_cli.get("/api/cursos/aula/cursos/diplomado-py-pago/")
        self.assertEqual(bloqueado.status_code, 200)
        self.assertFalse(bloqueado.data["inscripcion"]["pago_cubierto"])
        self.assertEqual(bloqueado.data["modulos"], [])
        self.assertEqual(
            ext_cli.post(
                f"/api/cursos/aula/lecciones/{lec_id}/completar/",
                {"completada": True},
                format="json",
            ).status_code,
            403,
        )

        # Cupo=1 impide otra inscripción
        ext2 = APIClient()
        ext2.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "María Segunda",
                "correo": "maria@externo.mx",
                "contrasena": "ClaveSegura2027",
            },
            format="json",
        )
        lleno = ext2.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "diplomado-py-pago"},
            format="json",
        )
        self.assertEqual(lleno.status_code, 400)

        # Caja valida pago -> se desbloquea automáticamente y puede completar
        Pago.objects.create(
            ficha=ficha,
            monto=ficha.monto,
            fecha="2026-12-28",
            confirmado_por=self.caja,
        )
        abierto = ext_cli.get("/api/cursos/aula/cursos/diplomado-py-pago/")
        self.assertEqual(abierto.status_code, 200)
        self.assertTrue(abierto.data["inscripcion"]["pago_cubierto"])
        self.assertEqual(len(abierto.data["modulos"]), 1)

        ext_cli.post(
            f"/api/cursos/aula/lecciones/{lec_id}/completar/",
            {"completada": True},
            format="json",
        )
        cierre = ext_cli.post(
            f"/api/cursos/aula/evaluaciones/{ev_id}/intentar/",
            {"respuestas": {str(preg_id): 1}},
            format="json",
        )
        self.assertEqual(cierre.status_code, 200)
        self.assertEqual(cierre.data["estado_inscripcion"], "completada")
        self.assertEqual(Credencial.objects.count(), 1)

        # vaciar_documentos limpia inscripciones/cuentas externas y conserva catálogo
        call_command("vaciar_documentos", "--confirmar")
        self.assertEqual(AvanceLeccion.objects.count(), 0)
        self.assertEqual(IntentoEvaluacion.objects.count(), 0)
        self.assertEqual(EntregaCurso.objects.count(), 0)
        self.assertEqual(InscripcionCurso.objects.count(), 0)
        self.assertEqual(CuentaExterna.objects.count(), 0)
        self.assertEqual(Tercero.objects.count(), 0)
        self.assertEqual(Curso.objects.count(), 1)

    @override_settings(
        DOMINIO_ALUMNOS="alumnos.fime.test",
        DIRECCION_ALUMNOS="https://alumnos.fime.test",
        ALLOWED_HOSTS=["testserver", "localhost", "127.0.0.1", "alumnos.fime.test"],
    )
    def test_dominio_alumnos_permite_aula_y_bloquea_gestion(self):
        _encender("cursos")
        cli = APIClient()
        pub = cli.get("/api/cursos/publico/catalogo/", HTTP_HOST="alumnos.fime.test")
        self.assertEqual(pub.status_code, 200)
        bloq = cli.get("/api/cursos/catalogo/", HTTP_HOST="alumnos.fime.test")
        self.assertEqual(bloq.status_code, 404)
