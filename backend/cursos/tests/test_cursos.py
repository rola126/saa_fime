"""Pruebas integrales del módulo Cursos y diplomados (LMS ligero)."""

import zipfile
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from badges.models import Credencial, Insignia
from constancias.models import Alumno, Permisos
from cursos.models import (
    MAX_MATERIAL,
    MAX_MATERIALES_POR_LECCION,
    AsistenciaSesion,
    AvanceLeccion,
    AvisoCurso,
    CodigoRecuperacionCurso,
    CuentaExterna,
    Curso,
    EntregaCurso,
    Evaluacion,
    InscripcionCurso,
    IntentoEvaluacion,
    Leccion,
    MaterialLeccion,
    MensajeCurso,
    ModuloCurso,
    SesionCurso,
)
from pagos.models import Concepto, Ficha, Pago, Tercero
from solicitudes.acceso import guardar_contrasena

PDF_VALIDO = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _png_valido() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (2, 2), (29, 58, 95))
    img.save(buf, format="PNG")
    return buf.getvalue()


def _zip_con(archivos: dict[str, bytes]) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for nombre, contenido in archivos.items():
            zf.writestr(nombre, contenido)
    return buf.getvalue()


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

    def test_tarifa_diferenciada_alumno_y_externo(self):
        _encender("cursos", "pagos", "solicitudes")
        concepto_al = Concepto.objects.create(
            clave=78,
            nombre="Taller Python Alumno",
            precio=Decimal("500.00"),
            para=["alumno", "exalumno"],
            activo=True,
        )
        staff = _jwt(self.gestor)
        # Gratis para alumno, con costo para externo
        r1 = staff.post(
            "/api/cursos/catalogo/",
            {
                "clave": "py-gratis-al",
                "titulo": "Python Gratis Alumno",
                "tipo": "curso",
                "modalidad": "en_linea",
                "duracion_horas": 10,
                "concepto": None,
                "concepto_externo": self.concepto.id,
            },
            format="json",
        )
        self.assertEqual(r1.status_code, 201, r1.data)
        staff.post(
            f"/api/cursos/catalogo/{r1.data['id']}/publicar/",
            {"publicado": True},
            format="json",
        )
        # Dos precios distintos
        r2 = staff.post(
            "/api/cursos/catalogo/",
            {
                "clave": "py-dos-precios",
                "titulo": "Python Dos Tarifas",
                "tipo": "taller",
                "modalidad": "en_linea",
                "duracion_horas": 12,
                "concepto": concepto_al.id,
                "concepto_externo": self.concepto.id,
            },
            format="json",
        )
        self.assertEqual(r2.status_code, 201, r2.data)
        staff.post(
            f"/api/cursos/catalogo/{r2.data['id']}/publicar/",
            {"publicado": True},
            format="json",
        )

        pub = APIClient().get("/api/cursos/publico/catalogo/")
        por_clave = {c["clave"]: c for c in pub.data}
        self.assertFalse(por_clave["py-gratis-al"]["es_gratuito"])
        self.assertIsNone(por_clave["py-gratis-al"]["precio_alumno"])
        self.assertEqual(por_clave["py-gratis-al"]["precio_externo"], "1500.00")
        self.assertEqual(por_clave["py-dos-precios"]["precio_alumno"], "500.00")
        self.assertEqual(por_clave["py-dos-precios"]["precio_externo"], "1500.00")

        al_cli = APIClient()
        al_cli.post(
            "/api/portal/entrar/",
            {"matricula": "25001122", "contrasena": "ClaveAlumno123"},
            format="json",
        )
        ins_al1 = al_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "py-gratis-al"},
            format="json",
        )
        self.assertEqual(ins_al1.status_code, 201)
        self.assertEqual(ins_al1.data["estado"], "activa")
        self.assertIsNone(ins_al1.data["ficha_referencia"])

        ins_al2 = al_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "py-dos-precios"},
            format="json",
        )
        self.assertEqual(ins_al2.status_code, 201)
        ficha_al = Ficha.objects.get(referencia=ins_al2.data["ficha_referencia"])
        self.assertEqual(ficha_al.monto, Decimal("500.00"))

        ext_cli = APIClient()
        ext_cli.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "Laura Externa",
                "correo": "laura@externo.mx",
                "contrasena": "ClaveSegura2027",
            },
            format="json",
        )
        ins_ex1 = ext_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "py-gratis-al"},
            format="json",
        )
        self.assertEqual(ins_ex1.status_code, 201)
        self.assertEqual(ins_ex1.data["estado"], "pendiente_pago")
        ficha_ex1 = Ficha.objects.get(referencia=ins_ex1.data["ficha_referencia"])
        self.assertEqual(ficha_ex1.monto, Decimal("1500.00"))

        ins_ex2 = ext_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "py-dos-precios"},
            format="json",
        )
        self.assertEqual(ins_ex2.status_code, 201)
        ficha_ex2 = Ficha.objects.get(referencia=ins_ex2.data["ficha_referencia"])
        self.assertEqual(ficha_ex2.monto, Decimal("1500.00"))

    def test_ficha_vencida_regenerar_y_liberar_automatica_y_manual(self):
        _encender("cursos", "pagos")
        self._crear_curso_completo(con_costo=True, con_badge=False, cupo=1)
        staff = _jwt(self.gestor)

        ext1 = APIClient()
        ext1.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "Pedro Uno",
                "correo": "pedro@externo.mx",
                "contrasena": "ClaveSegura2027",
            },
            format="json",
        )
        ins1 = ext1.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "diplomado-py-pago"},
            format="json",
        )
        self.assertEqual(ins1.status_code, 201)
        ins1_id = ins1.data["id"]
        ref_vieja = ins1.data["ficha_referencia"]

        # Regenerar ficha vigente -> 400
        self.assertEqual(
            ext1.post(
                f"/api/cursos/aula/inscripciones/{ins1_id}/regenerar-ficha/",
                {},
                format="json",
            ).status_code,
            400,
        )

        # Vencer ficha sin aviso -> ficha_vencida=True y regenerar funciona
        ficha_vieja = Ficha.objects.get(referencia=ref_vieja)
        ficha_vieja.vence = timezone.now() - timedelta(hours=1)
        ficha_vieja.save(update_fields=["vence"])

        det = ext1.get("/api/cursos/aula/cursos/diplomado-py-pago/")
        self.assertTrue(det.data["inscripcion"]["ficha_vencida"])

        regen = ext1.post(
            f"/api/cursos/aula/inscripciones/{ins1_id}/regenerar-ficha/",
            {},
            format="json",
        )
        self.assertEqual(regen.status_code, 200, regen.data)
        self.assertNotEqual(regen.data["ficha_referencia"], ref_vieja)
        self.assertFalse(regen.data["ficha_vencida"])

        # Vencer nueva ficha pero con aviso -> NO se regenera ni se libera
        ficha_nueva = Ficha.objects.get(referencia=regen.data["ficha_referencia"])
        ficha_nueva.vence = timezone.now() - timedelta(hours=2)
        ficha_nueva.avisada = timezone.now()
        ficha_nueva.save(update_fields=["vence", "avisada"])
        self.assertEqual(
            ext1.post(
                f"/api/cursos/aula/inscripciones/{ins1_id}/regenerar-ficha/",
                {},
                format="json",
            ).status_code,
            400,
        )
        lib0 = staff.post(
            "/api/cursos/inscripciones/liberar-vencidas/", {}, format="json"
        )
        self.assertEqual(lib0.status_code, 200)
        self.assertEqual(lib0.data["liberadas"], 0)

        # Quitar aviso -> liberación manual sí cancela y libera cupo
        ficha_nueva.avisada = None
        ficha_nueva.save(update_fields=["avisada"])
        lib1 = staff.post(
            "/api/cursos/inscripciones/liberar-vencidas/", {}, format="json"
        )
        self.assertEqual(lib1.status_code, 200)
        self.assertEqual(lib1.data["liberadas"], 1)
        self.assertEqual(
            InscripcionCurso.objects.get(pk=ins1_id).estado,
            InscripcionCurso.EstadoInscripcion.CANCELADA,
        )

        # Liberación automática cuando otro participante intenta inscribirse
        re_ins1 = ext1.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "diplomado-py-pago"},
            format="json",
        )
        self.assertEqual(re_ins1.status_code, 201)
        ficha_exp = Ficha.objects.get(referencia=re_ins1.data["ficha_referencia"])
        ficha_exp.vence = timezone.now() - timedelta(minutes=10)
        ficha_exp.save(update_fields=["vence"])

        ext2 = APIClient()
        ext2.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "Sofía Dos",
                "correo": "sofia@externo.mx",
                "contrasena": "ClaveSegura2027",
            },
            format="json",
        )
        ins2 = ext2.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "diplomado-py-pago"},
            format="json",
        )
        self.assertEqual(ins2.status_code, 201)
        self.assertEqual(
            InscripcionCurso.objects.get(pk=re_ins1.data["id"]).estado,
            InscripcionCurso.EstadoInscripcion.CANCELADA,
        )

    def test_recuperacion_y_cambio_contrasena_externo(self):
        _encender("cursos", "solicitudes")
        self._crear_curso_completo(con_costo=False, con_badge=False)
        staff = _jwt(self.gestor)

        viejo = APIClient()
        reg = viejo.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "Jorge Externo",
                "correo": "jorge@externo.mx",
                "contrasena": "ClaveOriginal27",
            },
            format="json",
        )
        self.assertEqual(reg.status_code, 201)
        ins_ext = viejo.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "python-jr-2027"},
            format="json",
        )
        self.assertEqual(ins_ext.status_code, 201)

        # Solicitud de código por correo responde neutro para existentes y ausentes
        r_ok = APIClient().post(
            "/api/cursos/publico/recuperar-codigo/",
            {"correo": "jorge@externo.mx"},
            format="json",
        )
        r_no = APIClient().post(
            "/api/cursos/publico/recuperar-codigo/",
            {"correo": "nadie@externo.mx"},
            format="json",
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_no.status_code, 200)
        self.assertEqual(r_ok.data["mensaje"], r_no.data["mensaje"])

        # Código para inscripción de alumno se rechaza con 400
        al_cli = APIClient()
        al_cli.post(
            "/api/portal/entrar/",
            {"matricula": "25001122", "contrasena": "ClaveAlumno123"},
            format="json",
        )
        ins_al = al_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "python-jr-2027"},
            format="json",
        )
        self.assertEqual(
            staff.post(
                f"/api/cursos/inscripciones/{ins_al.data['id']}/codigo-externo/",
                {},
                format="json",
            ).status_code,
            400,
        )

        # Coordinación genera código 8 dígitos y se bloquea tras 5 intentos fallidos
        cod1 = staff.post(
            f"/api/cursos/inscripciones/{ins_ext.data['id']}/codigo-externo/",
            {},
            format="json",
        )
        self.assertEqual(cod1.status_code, 200)
        self.assertEqual(len(cod1.data["codigo"]), 8)
        for _ in range(5):
            fallo = APIClient().post(
                "/api/cursos/publico/restablecer/",
                {
                    "correo": "jorge@externo.mx",
                    "codigo": "00000000" if cod1.data["codigo"] != "00000000" else "99",
                    "contrasena": "NuevaPassword27",
                },
                format="json",
            )
            self.assertEqual(fallo.status_code, 400)
        bloqueado = APIClient().post(
            "/api/cursos/publico/restablecer/",
            {
                "correo": "jorge@externo.mx",
                "codigo": cod1.data["codigo"],
                "contrasena": "NuevaPassword27",
            },
            format="json",
        )
        self.assertEqual(bloqueado.status_code, 400)

        # Nuevo código sí restablece e invalida sesión previa (rota sello)
        cod2 = staff.post(
            f"/api/cursos/inscripciones/{ins_ext.data['id']}/codigo-externo/",
            {},
            format="json",
        )
        nuevo = APIClient()
        rest = nuevo.post(
            "/api/cursos/publico/restablecer/",
            {
                "correo": "jorge@externo.mx",
                "codigo": cod2.data["codigo"],
                "contrasena": "NuevaPassword27",
            },
            format="json",
        )
        self.assertEqual(rest.status_code, 200, rest.data)
        self.assertEqual(CodigoRecuperacionCurso.objects.count(), 0)
        self.assertEqual(viejo.get("/api/cursos/aula/yo/").status_code, 401)
        self.assertEqual(nuevo.get("/api/cursos/aula/yo/").status_code, 200)

        # Cambio de contraseña autenticado valida actual y mantiene sesión viva
        mal_cam = nuevo.post(
            "/api/cursos/aula/cambiar-contrasena/",
            {
                "contrasena_actual": "Incorrecta123",
                "contrasena_nueva": "FinalPassword28",
            },
            format="json",
        )
        self.assertEqual(mal_cam.status_code, 400)
        ok_cam = nuevo.post(
            "/api/cursos/aula/cambiar-contrasena/",
            {
                "contrasena_actual": "NuevaPassword27",
                "contrasena_nueva": "FinalPassword28",
            },
            format="json",
        )
        self.assertEqual(ok_cam.status_code, 200)
        self.assertEqual(nuevo.get("/api/cursos/aula/yo/").status_code, 200)
        self.assertEqual(
            APIClient()
            .post(
                "/api/cursos/publico/entrar/",
                {"correo": "jorge@externo.mx", "contrasena": "NuevaPassword27"},
                format="json",
            )
            .status_code,
            401,
        )
        self.assertEqual(
            APIClient()
            .post(
                "/api/cursos/publico/entrar/",
                {"correo": "jorge@externo.mx", "contrasena": "FinalPassword28"},
                format="json",
            )
            .status_code,
            200,
        )

    def test_permisos_instructor_asignado_por_curso(self):
        _encender("cursos", "solicitudes", "badges")
        inst1 = User.objects.create_user("inst1", password="x")
        Permisos.objects.create(usuario=inst1, usa_cursos=True)
        inst2 = User.objects.create_user("inst2", password="x")
        Permisos.objects.create(usuario=inst2, usa_cursos=True)

        staff = _jwt(self.gestor)
        ca = staff.post(
            "/api/cursos/catalogo/",
            {
                "clave": "curso-a",
                "titulo": "Curso A",
                "tipo": "curso",
                "modalidad": "presencial",
                "duracion_horas": 10,
                "instructor_usuario": inst1.id,
                "requiere_proyecto": True,
                "requiere_asistencia": True,
                "asistencia_minima_pct": 80,
                "insignia": self.insignia.id,
            },
            format="json",
        )
        cb = staff.post(
            "/api/cursos/catalogo/",
            {
                "clave": "curso-b",
                "titulo": "Curso B",
                "tipo": "curso",
                "modalidad": "en_linea",
                "duracion_horas": 10,
                "instructor_usuario": inst2.id,
                "requiere_proyecto": True,
            },
            format="json",
        )
        self.assertEqual(ca.status_code, 201)
        self.assertEqual(cb.status_code, 201)
        id_a, id_b = ca.data["id"], cb.data["id"]
        staff.post(
            f"/api/cursos/catalogo/{id_a}/publicar/", {"publicado": True}, format="json"
        )
        staff.post(
            f"/api/cursos/catalogo/{id_b}/publicar/", {"publicado": True}, format="json"
        )

        # inst1 puede editar estructura y PDF de su Curso A
        c1 = _jwt(inst1)
        mod_a = c1.post(
            f"/api/cursos/catalogo/{id_a}/modulos/",
            {"titulo": "Módulo A", "orden": 1},
            format="json",
        )
        self.assertEqual(mod_a.status_code, 201)
        lec_a = c1.post(
            f"/api/cursos/modulos/{mod_a.data['id']}/lecciones/",
            {"titulo": "Lección A", "contenido": "Hola", "orden": 1},
            format="json",
        )
        self.assertEqual(lec_a.status_code, 201)
        pdf_a = c1.post(
            f"/api/cursos/lecciones/{lec_a.data['id']}/pdf/",
            {
                "archivo": SimpleUploadedFile(
                    "a.pdf", PDF_VALIDO, content_type="application/pdf"
                )
            },
            format="multipart",
        )
        self.assertEqual(pdf_a.status_code, 200)
        ev_a = c1.post(
            f"/api/cursos/catalogo/{id_a}/evaluaciones/",
            {"titulo": "Eval A", "calificacion_minima": 70, "intentos_maximos": 2},
            format="json",
        )
        self.assertEqual(ev_a.status_code, 201)
        preg_a = c1.post(
            f"/api/cursos/evaluaciones/{ev_a.data['id']}/preguntas/",
            {"enunciado": "¿2+2?", "opciones": ["3", "4"], "correcta": 1},
            format="json",
        )
        self.assertEqual(preg_a.status_code, 201)

        # Staff prepara módulo/lección/eval en Curso B para validar bloqueo a inst1
        mod_b = staff.post(
            f"/api/cursos/catalogo/{id_b}/modulos/",
            {"titulo": "Módulo B", "orden": 1},
            format="json",
        )
        ev_b = staff.post(
            f"/api/cursos/catalogo/{id_b}/evaluaciones/",
            {"titulo": "Eval B"},
            format="json",
        )

        # Externo se inscribe en ambos cursos y envía entrega PDF
        ext = APIClient()
        ext.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "Alumno Ext",
                "correo": "ext@ejemplo.mx",
                "contrasena": "ClaveSegura2027",
            },
            format="json",
        )
        ins_a = ext.post(
            "/api/cursos/aula/inscribirse/", {"curso_clave": "curso-a"}, format="json"
        ).data["id"]
        ins_b = ext.post(
            "/api/cursos/aula/inscribirse/", {"curso_clave": "curso-b"}, format="json"
        ).data["id"]
        ext.post(
            f"/api/cursos/aula/cursos/{id_a}/entrega/",
            {
                "nota": "Entrega A",
                "archivo": SimpleUploadedFile(
                    "ent_a.pdf", PDF_VALIDO, content_type="application/pdf"
                ),
            },
            format="multipart",
        )
        ext.post(
            f"/api/cursos/aula/cursos/{id_b}/entrega/",
            {"url_entrega": "https://github.com/ejemplo/b", "nota": "Entrega B"},
            format="multipart",
        )

        # inst1 gestiona entrega, asistencia y cierre en SU curso A
        self.assertEqual(
            c1.get(f"/api/cursos/inscripciones/{ins_a}/entrega-pdf/").status_code, 200
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/inscripciones/{ins_a}/asistencia/",
                {"asistencia_pct": 90},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/inscripciones/{ins_a}/revisar-entrega/",
                {"estado": "aprobada", "retroalimentacion": "Bien"},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/inscripciones/{ins_a}/completar/", {}, format="json"
            ).status_code,
            200,
        )

        # inst1 recibe 403 en Curso B y en acciones globales
        self.assertEqual(
            c1.post(
                f"/api/cursos/catalogo/{id_b}/modulos/",
                {"titulo": "Intrusion"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/modulos/{mod_b.data['id']}/lecciones/",
                {"titulo": "Intrusion"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/evaluaciones/{ev_b.data['id']}/preguntas/",
                {"enunciado": "X", "opciones": ["a", "b"], "correcta": 0},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/inscripciones/{ins_b}/revisar-entrega/",
                {"estado": "aprobada"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/inscripciones/{ins_b}/asistencia/",
                {"asistencia_pct": 100},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            c1.post(
                f"/api/cursos/inscripciones/{ins_b}/completar/", {}, format="json"
            ).status_code,
            403,
        )
        for ruta, cuerpo in (
            ("/api/cursos/catalogo/", {"clave": "x", "titulo": "X"}),
            (f"/api/cursos/catalogo/{id_a}/publicar/", {"publicado": False}),
            (f"/api/cursos/catalogo/{id_a}/duplicar/", {}),
            ("/api/cursos/inscripciones/liberar-vencidas/", {}),
            (f"/api/cursos/inscripciones/{ins_a}/codigo-externo/", {}),
            (f"/api/cursos/inscripciones/{ins_a}/cancelar/", {}),
            (f"/api/cursos/inscripciones/{ins_a}/emitir-badge/", {}),
        ):
            self.assertEqual(
                c1.post(ruta, cuerpo, format="json").status_code, 403, ruta
            )

    def test_duplicar_curso_clona_contenido_y_pdfs_sin_inscripciones(self):
        _encender("cursos", "solicitudes")
        curso_id, mod_id, lec_id, _, _ = self._crear_curso_completo(
            con_costo=False, con_badge=False
        )
        staff = _jwt(self.gestor)
        # Adjuntar PDF a la lección y vincular la evaluación al módulo
        staff.post(
            f"/api/cursos/lecciones/{lec_id}/pdf/",
            {
                "archivo": SimpleUploadedFile(
                    "apunte.pdf", PDF_VALIDO, content_type="application/pdf"
                )
            },
            format="multipart",
        )
        ev_orig = Evaluacion.objects.get(curso_id=curso_id)
        ev_orig.modulo_id = mod_id
        ev_orig.save(update_fields=["modulo"])

        # Inscribir a un alumno en el curso original
        al_cli = APIClient()
        al_cli.post(
            "/api/portal/entrar/",
            {"matricula": "25001122", "contrasena": "ClaveAlumno123"},
            format="json",
        )
        al_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "python-jr-2027"},
            format="json",
        )
        self.assertEqual(InscripcionCurso.objects.filter(curso_id=curso_id).count(), 1)

        # Duplicar
        dup = staff.post(
            f"/api/cursos/catalogo/{curso_id}/duplicar/",
            {"clave": "python-jr-copia", "titulo": "Python Jr. Copia"},
            format="json",
        )
        self.assertEqual(dup.status_code, 201, dup.data)
        copia_id = dup.data["id"]
        self.assertFalse(dup.data["publicado"])
        self.assertEqual(dup.data["inscritos"], 0)
        self.assertEqual(InscripcionCurso.objects.filter(curso_id=copia_id).count(), 0)

        mod_copia = ModuloCurso.objects.get(curso_id=copia_id)
        self.assertNotEqual(mod_copia.id, mod_id)
        lec_copia = Leccion.objects.get(modulo=mod_copia)
        self.assertNotEqual(lec_copia.id, lec_id)
        self.assertTrue(lec_copia.con_pdf)
        pdf_copia = staff.get(f"/api/cursos/lecciones/{lec_copia.id}/pdf/")
        self.assertEqual(pdf_copia.status_code, 200)
        self.assertEqual(pdf_copia.content, PDF_VALIDO)

        ev_copia = Evaluacion.objects.get(curso_id=copia_id)
        self.assertEqual(ev_copia.modulo_id, mod_copia.id)
        self.assertEqual(ev_copia.preguntas.count(), 1)

        # Clave repetida rechazada con 400
        self.assertEqual(
            staff.post(
                f"/api/cursos/catalogo/{curso_id}/duplicar/",
                {"clave": "python-jr-copia"},
                format="json",
            ).status_code,
            400,
        )

    def test_edicion_contenido_inline_y_permiso_por_curso(self):
        _encender("cursos")
        inst1 = User.objects.create_user("inst_ed1", password="x")
        Permisos.objects.create(usuario=inst1, usa_cursos=True)
        ajeno = User.objects.create_user("ajeno_ed", password="x")
        Permisos.objects.create(usuario=ajeno, usa_cursos=True)

        curso_id, mod_id, lec_id, ev_id, preg_id = self._crear_curso_completo(
            con_costo=False, con_badge=False
        )
        staff = _jwt(self.gestor)
        staff.patch(
            f"/api/cursos/catalogo/{curso_id}/",
            {"instructor_usuario": inst1.id},
            format="json",
        )

        c_inst = _jwt(inst1)
        c_ajeno = _jwt(ajeno)

        # Instructor asignado sí puede editar módulo, lección, evaluación y pregunta
        self.assertEqual(
            c_inst.patch(
                f"/api/cursos/modulos/{mod_id}/",
                {"titulo": "Módulo Editado", "descripcion": "Actualizado"},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            c_inst.patch(
                f"/api/cursos/lecciones/{lec_id}/",
                {"titulo": "Lección Editada", "obligatoria": False},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            c_inst.patch(
                f"/api/cursos/evaluaciones/{ev_id}/",
                {"titulo": "Eval Editada", "modulo": mod_id},
                format="json",
            ).status_code,
            200,
        )
        r_preg = c_inst.patch(
            f"/api/cursos/preguntas/{preg_id}/",
            {"explicacion": "En Python se usa la palabra reservada def."},
            format="json",
        )
        self.assertEqual(r_preg.status_code, 200)
        self.assertIn("def", r_preg.data["explicacion"])

        # Usuario ajeno con solo usa_cursos recibe 403 en todos
        self.assertEqual(
            c_ajeno.patch(
                f"/api/cursos/modulos/{mod_id}/", {"titulo": "Mal"}, format="json"
            ).status_code,
            403,
        )
        self.assertEqual(
            c_ajeno.patch(
                f"/api/cursos/lecciones/{lec_id}/", {"titulo": "Mal"}, format="json"
            ).status_code,
            403,
        )
        self.assertEqual(
            c_ajeno.patch(
                f"/api/cursos/evaluaciones/{ev_id}/", {"titulo": "Mal"}, format="json"
            ).status_code,
            403,
        )
        self.assertEqual(
            c_ajeno.patch(
                f"/api/cursos/preguntas/{preg_id}/",
                {"explicacion": "Mal"},
                format="json",
            ).status_code,
            403,
        )

    def test_retroalimentacion_examen_historial_y_duplicado_explicacion(self):
        _encender("cursos", "solicitudes")
        curso_id, _, _, ev_id, preg_id = self._crear_curso_completo(
            con_costo=False, con_badge=False
        )
        staff = _jwt(self.gestor)
        staff.patch(
            f"/api/cursos/preguntas/{preg_id}/",
            {"explicacion": "La palabra clave correcta es def."},
            format="json",
        )

        # Duplicar curso copia también la explicación
        dup = staff.post(
            f"/api/cursos/catalogo/{curso_id}/duplicar/",
            {"clave": "python-exp-copia"},
            format="json",
        )
        self.assertEqual(dup.status_code, 201)
        ev_copia = Evaluacion.objects.get(curso_id=dup.data["id"])
        self.assertEqual(
            ev_copia.preguntas.first().explicacion,
            "La palabra clave correcta es def.",
        )

        al_cli = APIClient()
        al_cli.post(
            "/api/portal/entrar/",
            {"matricula": "25001122", "contrasena": "ClaveAlumno123"},
            format="json",
        )
        al_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "python-jr-2027"},
            format="json",
        )

        # Antes de intentar: ni correcta ni explicacion se filtran
        aula0 = al_cli.get("/api/cursos/aula/cursos/python-jr-2027/")
        preg0 = aula0.data["evaluaciones"][0]["preguntas"][0]
        self.assertNotIn("correcta", preg0)
        self.assertNotIn("explicacion", preg0)

        # Intento 1 reprobado con intentos restantes -> NO revela explicacion
        it1 = al_cli.post(
            f"/api/cursos/aula/evaluaciones/{ev_id}/intentar/",
            {"respuestas": {str(preg_id): 0}},
            format="json",
        )
        self.assertEqual(it1.status_code, 200)
        self.assertFalse(it1.data["intento"]["aprobado"])
        self.assertFalse(it1.data["intento"]["detalles"][0]["correcta"])
        self.assertEqual(it1.data["intento"]["detalles"][0]["explicacion"], "")

        aula1 = al_cli.get("/api/cursos/aula/cursos/python-jr-2027/")
        self.assertEqual(len(aula1.data["evaluaciones"][0]["intentos"]), 1)
        self.assertEqual(
            aula1.data["evaluaciones"][0]["ultimo_detalle"][0]["explicacion"], ""
        )

        # Intento 2 aprobado -> sí revela explicación y persiste en el aula
        it2 = al_cli.post(
            f"/api/cursos/aula/evaluaciones/{ev_id}/intentar/",
            {"respuestas": {str(preg_id): 1}},
            format="json",
        )
        self.assertEqual(it2.status_code, 200)
        self.assertTrue(it2.data["intento"]["aprobado"])
        self.assertEqual(
            it2.data["intento"]["detalles"][0]["explicacion"],
            "La palabra clave correcta es def.",
        )

        aula2 = al_cli.get("/api/cursos/aula/cursos/python-jr-2027/")
        self.assertEqual(len(aula2.data["evaluaciones"][0]["intentos"]), 2)
        self.assertEqual(
            aula2.data["evaluaciones"][0]["ultimo_detalle"][0]["explicacion"],
            "La palabra clave correcta es def.",
        )

    def test_avisos_foro_aislamiento_pago_y_vaciar_documentos(self):
        _encender("cursos", "pagos", "solicitudes")
        curso_id, _, lec_id, _, _ = self._crear_curso_completo(
            con_costo=True, con_badge=False
        )
        staff = _jwt(self.gestor)

        # Staff publica aviso y sesión
        av = staff.post(
            f"/api/cursos/catalogo/{curso_id}/avisos/",
            {"titulo": "Bienvenida", "mensaje": "Iniciamos el lunes.", "fijado": True},
            format="json",
        )
        self.assertEqual(av.status_code, 201)
        ses = staff.post(
            f"/api/cursos/catalogo/{curso_id}/sesiones/",
            {
                "titulo": "Sesión 1",
                "fecha": "2027-01-15",
                "lugar_o_enlace": "Lab 3",
            },
            format="json",
        )
        self.assertEqual(ses.status_code, 201)

        # Enlace inseguro javascript: se rechaza en sesiones
        self.assertEqual(
            staff.post(
                f"/api/cursos/catalogo/{curso_id}/sesiones/",
                {
                    "titulo": "Mala",
                    "fecha": "2027-01-16",
                    "lugar_o_enlace": "javascript:alert(1)",
                },
                format="json",
            ).status_code,
            400,
        )

        # Externo sin pago NO ve avisos/mensajes/sesiones ni publica dudas
        ext = APIClient()
        ext.post(
            "/api/cursos/publico/registro/",
            {
                "nombre": "Luis Foro",
                "correo": "luis@externo.mx",
                "contrasena": "ClaveSegura2027",
            },
            format="json",
        )
        ins_res = ext.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "diplomado-py-pago"},
            format="json",
        )
        bloq = ext.get("/api/cursos/aula/cursos/diplomado-py-pago/")
        self.assertEqual(bloq.data["avisos"], [])
        self.assertEqual(bloq.data["mensajes"], [])
        self.assertEqual(bloq.data["sesiones"], [])
        self.assertEqual(
            ext.post(
                "/api/cursos/aula/cursos/diplomado-py-pago/mensajes/",
                {"texto": "Duda bloqueada"},
                format="json",
            ).status_code,
            403,
        )

        # Validar pago -> desbloquea avisos/sesiones, duda y borrado propio
        ficha = Ficha.objects.get(referencia=ins_res.data["ficha_referencia"])
        Pago.objects.create(
            ficha=ficha,
            monto=ficha.monto,
            fecha="2026-12-28",
            confirmado_por=self.caja,
        )
        abierto = ext.get("/api/cursos/aula/cursos/diplomado-py-pago/")
        self.assertEqual(len(abierto.data["avisos"]), 1)
        self.assertEqual(len(abierto.data["sesiones"]), 1)

        m_ext = ext.post(
            "/api/cursos/aula/cursos/diplomado-py-pago/mensajes/",
            {"leccion": lec_id, "texto": "¿Cuándo se entrega?"},
            format="json",
        )
        self.assertEqual(m_ext.status_code, 201)
        m_staff = staff.post(
            f"/api/cursos/catalogo/{curso_id}/mensajes/",
            {"leccion": lec_id, "texto": "El próximo viernes."},
            format="json",
        )
        self.assertEqual(m_staff.status_code, 201)
        self.assertTrue(m_staff.data["es_instructor"])

        # Externo NO puede borrar respuesta del instructor, pero sí su propio mensaje
        self.assertEqual(
            ext.delete(f"/api/cursos/aula/mensajes/{m_staff.data['id']}/").status_code,
            404,
        )
        self.assertEqual(
            ext.delete(f"/api/cursos/aula/mensajes/{m_ext.data['id']}/").status_code,
            204,
        )

    def test_sesiones_pase_lista_recalcula_asistencia_y_cierra_curso(self):
        _encender("cursos", "solicitudes", "badges")
        staff = _jwt(self.gestor)
        r = staff.post(
            "/api/cursos/catalogo/",
            {
                "clave": "taller-asist",
                "titulo": "Taller Presencial",
                "tipo": "taller",
                "modalidad": "presencial",
                "duracion_horas": 8,
                "requiere_asistencia": True,
                "asistencia_minima_pct": 80,
                "insignia": self.insignia.id,
            },
            format="json",
        )
        curso_id = r.data["id"]
        staff.post(
            f"/api/cursos/catalogo/{curso_id}/publicar/",
            {"publicado": True},
            format="json",
        )
        s1 = staff.post(
            f"/api/cursos/catalogo/{curso_id}/sesiones/",
            {"titulo": "Día 1", "fecha": "2027-02-01", "orden": 1},
            format="json",
        ).data["id"]
        s2 = staff.post(
            f"/api/cursos/catalogo/{curso_id}/sesiones/",
            {"titulo": "Día 2", "fecha": "2027-02-02", "orden": 2},
            format="json",
        ).data["id"]

        ins = staff.post(
            "/api/cursos/inscripciones/",
            {"curso": curso_id, "matricula": "25001122"},
            format="json",
        ).data["id"]

        # GET lista antes de pasar asistencia -> presente=False
        get_antes = staff.get(f"/api/cursos/sesiones/{s1}/lista/")
        self.assertEqual(get_antes.status_code, 200)
        self.assertEqual(len(get_antes.data["participantes"]), 1)
        self.assertFalse(get_antes.data["participantes"][0]["presente"])

        # Sesión 1: asiste (50 %) — también manda ID falso 999999 que se ignora
        lista1 = staff.post(
            f"/api/cursos/sesiones/{s1}/lista/",
            {"presentes": [ins, 999999]},
            format="json",
        )
        self.assertEqual(lista1.status_code, 200)
        self.assertEqual(lista1.data["presentes"], 1)
        get_despues = staff.get(f"/api/cursos/sesiones/{s1}/lista/")
        self.assertEqual(get_despues.status_code, 200)
        self.assertTrue(get_despues.data["participantes"][0]["presente"])
        obj = InscripcionCurso.objects.get(pk=ins)
        self.assertEqual(obj.asistencia_pct, 50)
        self.assertEqual(obj.estado, InscripcionCurso.EstadoInscripcion.ACTIVA)

        # Sesión 2: asiste (100 %) -> cierra automáticamente y emite badge
        lista2 = staff.post(
            f"/api/cursos/sesiones/{s2}/lista/",
            {"presentes": [ins]},
            format="json",
        )
        self.assertEqual(lista2.status_code, 200)
        obj.refresh_from_db()
        self.assertEqual(obj.asistencia_pct, 100)
        self.assertEqual(obj.estado, InscripcionCurso.EstadoInscripcion.COMPLETADA)
        self.assertIsNotNone(obj.credencial_badge_id)

    def test_inscribir_masivo_estadisticas_y_excel_filtrado(self):
        _encender("cursos", "solicitudes")
        Alumno.objects.create(
            matricula="25009988",
            nombre="MARIO RUIZ",
            carrera="Ingeniería en Sistemas Computacionales",
        )
        curso_id, _, _, _, _ = self._crear_curso_completo(
            con_costo=False, con_badge=False, cupo=2
        )
        staff = _jwt(self.gestor)

        # Lote con 2 válidos, 1 repetido y 1 inexistente
        res = staff.post(
            "/api/cursos/inscripciones/inscribir-masivo/",
            {
                "curso": curso_id,
                "matriculas": "25001122\n25009988, 25001122; 99999999",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["inscritos"], 2)
        self.assertEqual(len(res.data["errores"]), 1)
        self.assertEqual(res.data["errores"][0]["matricula"], "99999999")

        # Segundo lote detecta ya_inscritos y respeta cupo=2
        Alumno.objects.create(
            matricula="25007766",
            nombre="ELENA GÓMEZ",
            carrera="Ingeniería Mecatrónica",
        )
        res2 = staff.post(
            "/api/cursos/inscripciones/inscribir-masivo/",
            {"curso": curso_id, "matriculas": "25001122 25007766"},
            format="json",
        )
        self.assertEqual(res2.data["ya_inscritos"], 1)
        self.assertEqual(res2.data["inscritos"], 0)
        self.assertEqual(len(res2.data["errores"]), 1)

        # Estadísticas del curso
        stats = staff.get(f"/api/cursos/catalogo/{curso_id}/estadisticas/")
        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.data["total_inscritos"], 2)
        self.assertEqual(stats.data["activas"], 2)
        self.assertEqual(stats.data["tasa_completado_pct"], 0)

        # Excel filtrado por q y con columnas Avance % y Proyecto
        from openpyxl import load_workbook

        xls = staff.get("/api/cursos/inscripciones/excel/?tipo=alumno&q=25009988")
        self.assertEqual(xls.status_code, 200)
        libro = load_workbook(BytesIO(xls.content))
        hoja = libro.active
        encabezados = [celda.value for celda in hoja[1]]
        self.assertIn("Avance %", encabezados)
        self.assertIn("Proyecto", encabezados)
        self.assertEqual(hoja.max_row, 2)

    def test_materiales_leccion_validaciones_permisos_aula_y_duplicado(self):
        _encender("cursos", "pagos", "solicitudes")
        instructor = User.objects.create_user("inst_mat", password="x")
        Permisos.objects.create(usuario=instructor, usa_cursos=True)
        otro_inst = User.objects.create_user("otro_inst_mat", password="x")
        Permisos.objects.create(usuario=otro_inst, usa_cursos=True)

        curso_id, _, lec_id, _, _ = self._crear_curso_completo(
            con_costo=False, con_badge=False
        )
        staff = _jwt(self.gestor)
        staff.patch(
            f"/api/cursos/catalogo/{curso_id}/",
            {"instructor_usuario": instructor.id},
            format="json",
        )
        inst_cli = _jwt(instructor)
        otro_cli = _jwt(otro_inst)

        # No asignado con solo usa_cursos -> 403 al subir
        r_deneg = otro_cli.post(
            f"/api/cursos/lecciones/{lec_id}/materiales/",
            {
                "archivo": SimpleUploadedFile(
                    "a.txt", b"hola", content_type="text/plain"
                )
            },
            format="multipart",
        )
        self.assertEqual(r_deneg.status_code, 403)

        # Subidas válidas por el instructor asignado
        pptx_bytes = _zip_con({"ppt/presentation.xml": b"<p:presentation/>"})
        docx_bytes = _zip_con({"word/document.xml": b"<w:document/>"})
        xlsx_bytes = _zip_con({"xl/workbook.xml": b"<workbook/>"})
        zip_bytes = _zip_con({"leeme.txt": b"archivo interno"})
        png_bytes = _png_valido()

        casos_ok = [
            ("guia.pdf", PDF_VALIDO, "pdf", "application/pdf"),
            ("diagrama.png", png_bytes, "imagen", "image/png"),
            (
                "clase.pptx",
                pptx_bytes,
                "presentacion",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ),
            (
                "tarea.docx",
                docx_bytes,
                "documento",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
            (
                "datos.xlsx",
                xlsx_bytes,
                "hoja",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            ("codigo.zip", zip_bytes, "archivo", "application/zip"),
            ("notas.txt", b"hola mundo", "archivo", "text/plain; charset=utf-8"),
        ]
        creados = {}
        for nombre, datos, tipo_esp, mime_esp in casos_ok:
            res = inst_cli.post(
                f"/api/cursos/lecciones/{lec_id}/materiales/",
                {"archivo": SimpleUploadedFile(nombre, datos)},
                format="multipart",
            )
            self.assertEqual(res.status_code, 201, f"{nombre}: {res.data}")
            self.assertEqual(res.data["tipo"], tipo_esp)
            self.assertEqual(res.data["mime"], mime_esp)
            self.assertGreater(res.data["tamano"], 0)
            creados[nombre] = res.data["id"]

        # Instructor no asignado tampoco puede renombrar ni borrar
        pdf_id = creados["guia.pdf"]
        img_id = creados["diagrama.png"]
        pptx_id = creados["clase.pptx"]
        self.assertEqual(
            otro_cli.patch(
                f"/api/cursos/materiales/{pdf_id}/",
                {"titulo": "Intruso"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            otro_cli.delete(f"/api/cursos/materiales/{pdf_id}/").status_code, 403
        )

        # Instructor asignado puede renombrar y reordenar
        patch_ok = inst_cli.patch(
            f"/api/cursos/materiales/{pdf_id}/",
            {"titulo": "Guía principal", "orden": 2},
            format="json",
        )
        self.assertEqual(patch_ok.status_code, 200)
        self.assertEqual(patch_ok.data["titulo"], "Guía principal")
        self.assertEqual(patch_ok.data["orden"], 2)

        # Rechazos por formato/firma/tamaño
        rechazos = [
            ("malo.html", b"<script>alert(1)</script>"),
            ("icono.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),
            ("falso.pptx", _zip_con({"otro.xml": b"<x/>"})),
            ("falso.pdf", b"no soy pdf"),
            ("grande.txt", b"a" * (MAX_MATERIAL + 1)),
        ]
        for nombre, datos in rechazos:
            bad = inst_cli.post(
                f"/api/cursos/lecciones/{lec_id}/materiales/",
                {"archivo": SimpleUploadedFile(nombre, datos)},
                format="multipart",
            )
            self.assertEqual(bad.status_code, 400, f"{nombre}: {bad.status_code}")

        # Alumno no inscrito -> 404 en aula/materiales
        alumno_cli = APIClient()
        self.assertEqual(
            alumno_cli.post(
                "/api/portal/entrar/",
                {"matricula": "25001122", "contrasena": "ClaveAlumno123"},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            alumno_cli.get(f"/api/cursos/aula/materiales/{pdf_id}/").status_code, 404
        )

        # Alumno inscrito (curso gratuito) -> ve materiales en detalle y descarga seguro
        ins_res = alumno_cli.post(
            "/api/cursos/aula/inscribirse/",
            {"curso_clave": "python-jr-2027"},
            format="json",
        )
        self.assertEqual(ins_res.status_code, 201)
        ins_id = ins_res.data["id"]

        aula = alumno_cli.get("/api/cursos/aula/cursos/python-jr-2027/")
        self.assertEqual(aula.status_code, 200)
        mats_aula = aula.data["modulos"][0]["lecciones"][0]["materiales"]
        self.assertEqual(len(mats_aula), len(casos_ok))

        # inline solo para PDF e imagen con ?ver=1; PPTX siempre attachment
        r_pdf = alumno_cli.get(f"/api/cursos/aula/materiales/{pdf_id}/?ver=1")
        self.assertEqual(r_pdf.status_code, 200)
        self.assertEqual(r_pdf["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r_pdf["Cache-Control"], "private, no-store")
        self.assertTrue(r_pdf["Content-Disposition"].startswith("inline;"))
        self.assertEqual(r_pdf.content, PDF_VALIDO)

        r_img = alumno_cli.get(f"/api/cursos/aula/materiales/{img_id}/?ver=1")
        self.assertEqual(r_img.status_code, 200)
        self.assertTrue(r_img["Content-Disposition"].startswith("inline;"))

        r_pptx = alumno_cli.get(f"/api/cursos/aula/materiales/{pptx_id}/?ver=1")
        self.assertEqual(r_pptx.status_code, 200)
        self.assertEqual(r_pptx["X-Content-Type-Options"], "nosniff")
        self.assertTrue(r_pptx["Content-Disposition"].startswith("attachment;"))

        # Inscripción pendiente de pago -> 403; cancelada -> 404
        ins_obj = InscripcionCurso.objects.get(pk=ins_id)
        ficha_tmp = Ficha.objects.create(
            alumno=self.alumno,
            tipo="alumno",
            referencia="CUR-PEND-MAT",
            monto=self.concepto.precio,
            vence=timezone.now() + timedelta(days=3),
        )
        ins_obj.estado = InscripcionCurso.EstadoInscripcion.PENDIENTE_PAGO
        ins_obj.ficha = ficha_tmp
        ins_obj.save(update_fields=["estado", "ficha"])
        self.assertEqual(
            alumno_cli.get(f"/api/cursos/aula/materiales/{pdf_id}/").status_code, 403
        )

        ins_obj.estado = InscripcionCurso.EstadoInscripcion.CANCELADA
        ins_obj.save(update_fields=["estado"])
        self.assertEqual(
            alumno_cli.get(f"/api/cursos/aula/materiales/{pdf_id}/").status_code, 404
        )
        self.assertEqual(
            alumno_cli.get(f"/api/cursos/aula/lecciones/{lec_id}/pdf/").status_code, 404
        )

        # Duplicar curso clona MaterialLeccion con bytes intactos
        dup = staff.post(
            f"/api/cursos/catalogo/{curso_id}/duplicar/",
            {"clave": "python-jr-copia-mat", "titulo": "Python Jr Copia"},
            format="json",
        )
        self.assertEqual(dup.status_code, 201, dup.data)
        mats_dup = dup.data["modulos"][0]["lecciones"][0]["materiales"]
        self.assertEqual(len(mats_dup), len(casos_ok))
        pdf_dup = next(m for m in mats_dup if m["nombre_archivo"] == "guia.pdf")
        desc_dup = staff.get(f"/api/cursos/materiales/{pdf_dup['id']}/")
        self.assertEqual(desc_dup.status_code, 200)
        self.assertEqual(desc_dup.content, PDF_VALIDO)

        # Límite máximo de archivos por lección (15)
        actuales = MaterialLeccion.objects.filter(leccion_id=lec_id).count()
        for i in range(actuales, MAX_MATERIALES_POR_LECCION):
            extra = inst_cli.post(
                f"/api/cursos/lecciones/{lec_id}/materiales/",
                {"archivo": SimpleUploadedFile(f"extra_{i}.txt", b"ok")},
                format="multipart",
            )
            self.assertEqual(extra.status_code, 201, extra.data)
        sobrante = inst_cli.post(
            f"/api/cursos/lecciones/{lec_id}/materiales/",
            {"archivo": SimpleUploadedFile("extra_16.txt", b"no")},
            format="multipart",
        )
        self.assertEqual(sobrante.status_code, 400)

        # Borrado por instructor asignado
        self.assertEqual(
            inst_cli.delete(
                f"/api/cursos/materiales/{creados['notas.txt']}/"
            ).status_code,
            204,
        )


class VaciarCursosTest(TestCase):
    """Verifica ``vaciar_documentos`` en un caso aislado del ``setUpTestData``."""

    def test_vaciar_documentos_limpia_operacion_y_conserva_catalogo(self):
        admin = User.objects.create_user("admin_vac", password="x", is_staff=True)
        tercero = Tercero.objects.create(nombre="Externo Vac", correo="v@ex.mx")
        cuenta = CuentaExterna.objects.create(
            tercero=tercero,
            correo="v@ex.mx",
            nombre="Externo Vac",
            contrasena="x",
        )
        curso = Curso.objects.create(
            clave="curso-vac",
            titulo="Curso Vac",
            creado_por=admin,
            publicado=True,
        )
        modulo = ModuloCurso.objects.create(curso=curso, titulo="M1", orden=1)
        leccion = Leccion.objects.create(modulo=modulo, titulo="L1", orden=1)
        MaterialLeccion.objects.create(
            leccion=leccion,
            titulo="Guía PDF",
            nombre_archivo="guia.pdf",
            tipo=MaterialLeccion.TipoMaterial.PDF,
            mime="application/pdf",
            tamano=len(PDF_VALIDO),
            contenido=PDF_VALIDO,
            orden=1,
        )
        ev = Evaluacion.objects.create(curso=curso, titulo="E1")
        ins = InscripcionCurso.objects.create(curso=curso, cuenta_externa=cuenta)
        AvanceLeccion.objects.create(inscripcion=ins, leccion=leccion)
        IntentoEvaluacion.objects.create(
            inscripcion=ins, evaluacion=ev, aciertos=1, total=1, aprobado=True
        )
        EntregaCurso.objects.create(inscripcion=ins, url_entrega="https://ejemplo.mx")
        AvisoCurso.objects.create(
            curso=curso, titulo="Aviso", mensaje="Hola", creado_por=admin
        )
        MensajeCurso.objects.create(curso=curso, autor_externo=cuenta, texto="Duda")
        sesion = SesionCurso.objects.create(
            curso=curso, titulo="S1", fecha="2027-01-10"
        )
        AsistenciaSesion.objects.create(sesion=sesion, inscripcion=ins, presente=True)

        call_command("vaciar_documentos", "--confirmar")

        self.assertEqual(AsistenciaSesion.objects.count(), 0)
        self.assertEqual(SesionCurso.objects.count(), 0)
        self.assertEqual(MensajeCurso.objects.count(), 0)
        self.assertEqual(AvisoCurso.objects.count(), 0)
        self.assertEqual(AvanceLeccion.objects.count(), 0)
        self.assertEqual(IntentoEvaluacion.objects.count(), 0)
        self.assertEqual(EntregaCurso.objects.count(), 0)
        self.assertEqual(InscripcionCurso.objects.count(), 0)
        self.assertEqual(CuentaExterna.objects.count(), 0)
        self.assertEqual(Tercero.objects.count(), 0)
        self.assertEqual(Curso.objects.count(), 1)
        self.assertEqual(ModuloCurso.objects.count(), 1)
        self.assertEqual(Leccion.objects.count(), 1)
        self.assertEqual(MaterialLeccion.objects.count(), 1)
