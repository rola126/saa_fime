"""Pruebas integrales del módulo Cursos y diplomados (LMS ligero)."""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from badges.models import Credencial, Insignia
from constancias.models import Alumno, Permisos
from cursos.models import (
    AvanceLeccion,
    CodigoRecuperacionCurso,
    CuentaExterna,
    Curso,
    EntregaCurso,
    Evaluacion,
    InscripcionCurso,
    IntentoEvaluacion,
    Leccion,
    ModuloCurso,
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
