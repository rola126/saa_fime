import tempfile
from datetime import timedelta
from pathlib import Path

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from constancias import firma
from constancias.models import (
    CampoTipo,
    Carrera,
    Documento,
    PlanEstudios,
    TipoDocumento,
)
from constancias.pdf import render_cuerpo

_KEYS = Path(tempfile.mkdtemp())
T = CampoTipo.Tipo

ALUMNO = {
    "matricula": "1234567",
    "nombre": "juan perez",
    "carrera": "IMTC",
    "plan": "A34",
}


@override_settings(KEYS_DIR=_KEYS)
class ApiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        firma.generar_llaves(forzar=True)
        imtc = Carrera.objects.create(nombre="IMTC", siglas="IMTC")
        PlanEstudios.objects.create(carrera=imtc, clave="A34", duracion_semestres=9)
        PlanEstudios.objects.create(carrera=imtc, clave="957", duracion_semestres=10)
        PlanEstudios.objects.create(
            carrera=imtc, clave="OLD", duracion_semestres=8, activo=False
        )
        vieja = Carrera.objects.create(nombre="VIEJA", activa=False)
        PlanEstudios.objects.create(carrera=vieja, clave="V1", duracion_semestres=8)
        otra = Carrera.objects.create(nombre="OTRA")
        PlanEstudios.objects.create(carrera=otra, clave="X1", duracion_semestres=6)
        cls.tipo = TipoDocumento.objects.create(
            nombre="Constancia",
            cuerpo=(
                "{nombre} es {situacion}, semestre {semestre} de {duracion}."
                "[si:vacaciones] Vacaciones: {vacaciones}.[/si] Egreso {egreso}."
            ),
            costo=30,
        )
        for orden, args in enumerate(
            [
                ("semestre", "Semestre", T.SEMESTRE, "", True),
                ("situacion", "Situación", T.ELECCION, "regular\nirregular", True),
                ("vacaciones", "Vacaciones", T.TEXTO, "", False),
                ("egreso", "Egreso", T.FECHA, "", False),
                ("generacion", "Generación", T.ANIO, "", False),
                ("promedio", "Promedio", T.NUMERO, "", False),
            ]
        ):
            clave, etiqueta, tipo, opciones, requerido = args
            CampoTipo.objects.create(
                tipo_documento=cls.tipo, clave=clave, etiqueta=etiqueta, tipo=tipo,
                opciones=opciones, requerido=requerido, orden=orden,
            )  # fmt: skip
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec1 = User.objects.create_user("sec1", password="x")
        cls.sec2 = User.objects.create_user("sec2", password="x")

    def cliente(self, usuario=None):
        client = APIClient()
        if usuario:
            client.force_authenticate(usuario)
        return client

    def emitir(self, usuario=None, campos=None, **extra):
        cuerpo = {
            "alumno": ALUMNO,
            "tipo": self.tipo.pk,
            "campos": {"semestre": "3", "situacion": "regular", **(campos or {})},
            "estado_pago": "pagado",
            "monto": "30",
            "recibo": "R-1",
            **extra,
        }
        return self.cliente(usuario or self.sec1).post(
            "/api/documentos/", cuerpo, format="json"
        )

    def errores_campos(self, respuesta):
        self.assertEqual(respuesta.status_code, 400, respuesta.data)
        return respuesta.data["campos"]

    # --- acceso -------------------------------------------------------
    def test_requiere_autenticacion(self):
        self.assertEqual(self.cliente().get("/api/documentos/").status_code, 401)

    def test_login_devuelve_tokens(self):
        r = self.cliente().post(
            "/api/auth/login/", {"username": "sec1", "password": "x"}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)

    # --- emisión ------------------------------------------------------
    def test_emitir_firma_y_pdf(self):
        r = self.emitir()
        self.assertEqual(r.status_code, 201, r.data)
        doc = Documento.objects.get()
        self.assertTrue(firma.verificar(doc))
        self.assertEqual(doc.datos["nombre"], "JUAN PEREZ")
        self.assertEqual(doc.datos["duracion"], "9")
        self.assertEqual(doc.datos["semestre"], "3")
        pdf = self.cliente(self.sec1).get(f"/api/documentos/{doc.folio}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_detalles_con_etiquetas(self):
        r = self.emitir()
        filas = {f["etiqueta"]: f["valor"] for f in r.data["detalles"]}
        self.assertEqual(filas["Semestre"], "3 de 9")
        self.assertEqual(filas["Situación"], "regular")
        self.assertEqual(filas["Carrera"], "IMTC")
        self.assertEqual(filas["Plan de estudios"], "A34")

    def test_semestre_fuera_de_rango(self):
        for valor in ("0", "10", "abc"):
            errores = self.errores_campos(self.emitir(campos={"semestre": valor}))
            self.assertIn("semestre", errores, valor)

    def test_eleccion_fuera_de_lista(self):
        errores = self.errores_campos(self.emitir(campos={"situacion": "otro"}))
        self.assertIn("situacion", errores)

    def test_campo_obligatorio_y_campo_desconocido(self):
        errores = self.errores_campos(
            self.emitir(campos={"semestre": "", "hackeo": "x"})
        )
        self.assertIn("semestre", errores)
        self.assertIn("hackeo", errores)

    def test_validacion_de_tipos(self):
        for clave, valor in [
            ("egreso", "31/12/2026"),
            ("generacion", "26"),
            ("generacion", "3000"),
            ("promedio", "NaN"),
            ("promedio", "abc"),
        ]:
            errores = self.errores_campos(self.emitir(campos={clave: valor}))
            self.assertIn(clave, errores, valor)

    def test_valores_validos_se_normalizan(self):
        self.emitir(
            campos={"egreso": "2026-06-30", "generacion": "2026", "promedio": "90.50"}
        )
        datos = Documento.objects.get().datos
        self.assertEqual(datos["egreso"], "2026-06-30")
        self.assertEqual(datos["promedio"], "90.50")

    def test_carrera_debe_estar_en_el_catalogo_y_activa(self):
        for carrera in ("NO EXISTE", "VIEJA"):
            r = self.emitir(alumno={**ALUMNO, "carrera": carrera})
            self.assertEqual(r.status_code, 400)
            self.assertIn("carrera", r.data["alumno"])

    def test_plan_debe_corresponder_a_la_carrera(self):
        r = self.emitir(alumno={**ALUMNO, "plan": "X1"})  # plan de otra carrera
        self.assertEqual(r.status_code, 400)
        self.assertIn("plan", r.data["alumno"])

    def test_plan_inactivo_no_se_puede_usar(self):
        r = self.emitir(alumno={**ALUMNO, "plan": "OLD"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("plan", r.data["alumno"])

    def test_plan_es_obligatorio(self):
        alumno = {k: v for k, v in ALUMNO.items() if k != "plan"}
        r = self.emitir(alumno=alumno)
        self.assertEqual(r.status_code, 400)
        self.assertIn("plan", r.data["alumno"])

    def test_la_duracion_depende_del_plan(self):
        # El plan 957 dura 10 semestres: el 10 es válido; en el A34 (9) no.
        self.assertEqual(
            self.emitir(
                alumno={**ALUMNO, "plan": "957"}, campos={"semestre": "10"}
            ).status_code,
            201,
        )
        doc = Documento.objects.get()
        self.assertEqual(doc.datos["duracion"], "10")
        self.assertEqual(doc.datos["plan"], "957")
        self.assertIn(
            "semestre", self.errores_campos(self.emitir(campos={"semestre": "10"}))
        )

    def test_catalogo_incluye_estado_de_carreras_y_planes(self):
        r = self.cliente(self.sec1).get("/api/carreras/")
        por_nombre = {c["nombre"]: c for c in r.data}
        self.assertEqual(set(por_nombre), {"IMTC", "OTRA", "VIEJA"})
        self.assertFalse(por_nombre["VIEJA"]["activa"])
        self.assertTrue(por_nombre["IMTC"]["activa"])
        planes = {p["clave"]: p for p in por_nombre["IMTC"]["planes"]}
        self.assertEqual(planes["A34"]["duracion_semestres"], 9)
        self.assertTrue(planes["A34"]["activo"])
        self.assertFalse(planes["OLD"]["activo"])

    def test_tipo_expone_si_acepta_planes_inactivos(self):
        r = self.cliente(self.sec1).get("/api/tipos/")
        self.assertFalse(r.data[0]["acepta_planes_inactivos"])

    def test_tipo_que_acepta_inactivos_permite_plan_y_carrera_inactivos(self):
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(
            acepta_planes_inactivos=True
        )
        # plan inactivo de una carrera activa
        r = self.emitir(alumno={**ALUMNO, "plan": "OLD"}, campos={"semestre": "8"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Documento.objects.get().datos["duracion"], "8")
        # carrera inactiva completa
        Documento.objects.all().delete()
        r = self.emitir(
            alumno={**ALUMNO, "carrera": "VIEJA", "plan": "V1"},
            campos={"semestre": "8"},
        )
        self.assertEqual(r.status_code, 201, r.data)

    def test_tipo_que_acepta_inactivos_sigue_validando_la_correspondencia(self):
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(
            acepta_planes_inactivos=True
        )
        r = self.emitir(alumno={**ALUMNO, "plan": "X1"})  # plan de otra carrera
        self.assertEqual(r.status_code, 400)
        self.assertIn("plan", r.data["alumno"])

    def test_desactivar_un_plan_no_toca_documentos_ya_emitidos(self):
        self.emitir()
        PlanEstudios.objects.filter(clave="A34").update(activo=False)
        doc = Documento.objects.get()
        self.assertTrue(firma.verificar(doc))
        self.assertEqual(
            self.cliente(self.sec1).get(f"/api/documentos/{doc.folio}/").status_code,
            200,
        )
        # y ya no se puede emitir con ese plan (este tipo no acepta inactivos)
        self.assertEqual(self.emitir().status_code, 400)

    def test_pagado_requiere_recibo(self):
        r = self.emitir(recibo="")
        self.assertEqual(r.status_code, 400)
        self.assertIn("recibo", r.data)

    def test_beca_fuerza_monto_cero(self):
        self.emitir(estado_pago="beca", recibo="")
        self.assertEqual(Documento.objects.get().monto, 0)

    # --- fecha de expedición -----------------------------------------
    def test_fecha_por_defecto_es_hoy(self):
        self.emitir()
        self.assertEqual(
            timezone.localdate(Documento.objects.get().fecha), timezone.localdate()
        )

    def test_secretaria_no_puede_cambiar_la_fecha(self):
        ayer = (timezone.localdate() - timedelta(days=1)).isoformat()
        r = self.emitir(self.sec1, fecha=ayer)
        self.assertEqual(r.status_code, 400)
        self.assertIn("fecha", r.data)

    def test_secretaria_puede_enviar_la_fecha_de_hoy(self):
        r = self.emitir(self.sec1, fecha=timezone.localdate().isoformat())
        self.assertEqual(r.status_code, 201, r.data)

    def test_admin_puede_cambiar_la_fecha(self):
        ayer = timezone.localdate() - timedelta(days=1)
        r = self.emitir(self.admin, fecha=ayer.isoformat())
        self.assertEqual(r.status_code, 201, r.data)
        doc = Documento.objects.get()
        self.assertEqual(timezone.localdate(doc.fecha), ayer)
        self.assertTrue(firma.verificar(doc))

    def test_fecha_futura_rechazada_incluso_para_admin(self):
        manana = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertEqual(self.emitir(self.admin, fecha=manana).status_code, 400)

    # --- plantilla ----------------------------------------------------
    def test_bloque_opcional_solo_sale_si_se_llena(self):
        self.emitir()
        sin = render_cuerpo(Documento.objects.get())
        self.assertNotIn("Vacaciones", sin)
        Documento.objects.all().delete()
        self.emitir(campos={"vacaciones": "Verano 2026"})
        con = render_cuerpo(Documento.objects.get())
        self.assertIn("Vacaciones: Verano 2026.", con)

    def test_fecha_del_campo_se_muestra_en_formato_largo(self):
        self.emitir(campos={"egreso": "2026-06-30"})
        self.assertIn("30 de junio de 2026", render_cuerpo(Documento.objects.get()))

    # --- integridad y permisos ---------------------------------------
    def test_alteracion_invalida_sello(self):
        self.emitir()
        doc = Documento.objects.get()
        doc.datos = {**doc.datos, "semestre": "9"}
        self.assertFalse(firma.verificar(doc))

    def test_secretaria_solo_ve_los_suyos(self):
        self.emitir(self.sec1)
        folio = Documento.objects.get().folio
        self.assertEqual(
            self.cliente(self.sec2).get(f"/api/documentos/{folio}/").status_code, 404
        )
        self.assertEqual(
            self.cliente(self.admin).get(f"/api/documentos/{folio}/").status_code, 200
        )
        self.assertEqual(
            self.cliente(self.sec2).get("/api/documentos/").data["count"], 0
        )

    def test_pago_editable_pero_no_los_datos(self):
        self.emitir()
        doc = Documento.objects.get()
        r = self.cliente(self.sec1).patch(
            f"/api/documentos/{doc.folio}/",
            {"estado_pago": "pendiente", "recibo": "", "datos": {"nombre": "X"}},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        doc.refresh_from_db()
        self.assertEqual(doc.estado_pago, "pendiente")
        self.assertEqual(doc.datos["nombre"], "JUAN PEREZ")
        self.assertTrue(firma.verificar(doc))

    def test_cancelar_solo_admin_y_verificacion_publica(self):
        self.emitir()
        folio = Documento.objects.get().folio
        publico = self.cliente().get(f"/api/verificar/{folio}/")
        self.assertTrue(publico.data["valido"])
        self.assertNotIn("1234567", str(publico.data))
        self.assertEqual(
            self.cliente(self.sec1)
            .post(f"/api/documentos/{folio}/cancelar/", {"motivo": "x"}, format="json")
            .status_code,
            403,
        )
        self.cliente(self.admin).post(
            f"/api/documentos/{folio}/cancelar/", {"motivo": "error"}, format="json"
        )
        self.assertFalse(self.cliente().get(f"/api/verificar/{folio}/").data["valido"])
        self.assertEqual(
            self.cliente(self.sec1).get(f"/api/documentos/{folio}/pdf/").status_code,
            409,
        )

    def test_verificar_folio_inexistente(self):
        r = self.cliente().get("/api/verificar/FIME-0000-000000/")
        self.assertFalse(r.data["encontrado"])

    def test_filtros_y_total(self):
        self.emitir()
        self.emitir(estado_pago="pendiente", recibo="")
        r = self.cliente(self.admin).get("/api/documentos/?estado_pago=pagado")
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(r.data["total_cobrado"], 30)
