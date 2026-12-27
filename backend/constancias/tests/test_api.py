import smtplib
from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from acceso.models import Evento
from acceso.tests.base import codigo_de
from constancias import integridad, pdf, services
from constancias.admin import TipoAdmin
from constancias.models import (
    ALFABETO_CODIGO,
    Alumno,
    ArchivoPdf,
    CampoTipo,
    Carrera,
    Documento,
    PlanEstudios,
    TipoDocumento,
)
from constancias.pdf import render_cuerpo
from constancias.tests import personal

T = CampoTipo.Tipo

ALUMNO = {
    "matricula": "1234567",
    "nombre": "juan perez",
    "carrera": "IMTC",
    "plan": "A34",
}


class ApiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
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
            folio_prefijo="SACAD",
            nombre="Constancia",
            cuerpo=(
                "{nombre} es {situacion}, semestre {semestre} de {duracion}."
                "[si:vacaciones] Vacaciones: {vacaciones}.[/si] Egreso {egreso}."
            ),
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
        cls.sec1 = personal("sec1", password="x")
        cls.sec2 = personal("sec2", password="x")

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
            "/api/auth/login/",
            {"username": "sec1", "password": "x", "codigo": codigo_de(self.sec1)},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)

    # --- emisión ------------------------------------------------------
    def test_emitir_guarda_el_pdf_y_su_huella(self):
        r = self.emitir()
        self.assertEqual(r.status_code, 201, r.data)
        doc = Documento.objects.get()
        self.assertTrue(integridad.datos_integros(doc))
        self.assertEqual(doc.datos["nombre"], "JUAN PEREZ")
        self.assertEqual(doc.datos["duracion"], "9")
        self.assertEqual(doc.datos["semestre"], "3")
        pdf = self.cliente(self.sec1).get(f"/api/documentos/{doc.folio}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))

    def test_un_caracter_nulo_se_rechaza_en_cada_texto(self):
        """Postgres no guarda NUL en un texto: debe ser un 400, nunca un error 500."""
        nulo = "a\x00b"
        casos = [
            {"campos": {"vacaciones": nulo}},
            {"recibo": nulo},
            {"observaciones": nulo},
            {"alumno": {**ALUMNO, "nombre": nulo}},
            {"alumno": {**ALUMNO, "matricula": nulo}},
        ]
        for caso in casos:
            r = self.emitir(**caso)
            self.assertEqual(r.status_code, 400, (caso, r.data))
        self.assertEqual(Documento.objects.count(), 0)

        folio = self.emitir().data["folio"]
        admin = self.cliente(self.admin)
        for cambio in ({"observaciones": nulo}, {"recibo": nulo}):
            r = admin.patch(f"/api/documentos/{folio}/", cambio, format="json")
            self.assertEqual(r.status_code, 400, (cambio, r.data))
        r = admin.post(
            f"/api/documentos/{folio}/cancelar/", {"motivo": nulo}, format="json"
        )
        self.assertEqual(r.status_code, 400, r.data)

    def pdf(self, doc):
        return self.cliente(self.sec1).get(f"/api/documentos/{doc.folio}/pdf/")

    def test_la_vista_previa_no_guarda_nada_y_no_sirve_para_entregarse(self):
        cuerpo = {
            "alumno": ALUMNO,
            "tipo": self.tipo.pk,
            "campos": {"semestre": "3", "situacion": "regular"},
            "estado_pago": "pendiente",
        }
        ruta = "/api/documentos/vista-previa/"
        self.assertEqual(self.cliente().post(ruta, {}, format="json").status_code, 401)
        letrero = patch.object(
            pdf, "_marca_de_muestra", wraps=pdf._marca_de_muestra
        ).start()
        dibujar = patch.object(services, "generar_pdf", wraps=pdf.generar_pdf).start()
        self.addCleanup(patch.stopall)
        r = self.cliente(self.sec1).post(ruta, cuerpo, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))
        letrero.assert_called_once()
        hoja = dibujar.call_args.args[0]  # la última dibujada es la que se manda
        self.assertEqual((hoja.folio, hoja.codigo), ("VISTA-PREVIA", "VISTAPREVIAX"))
        self.assertFalse(Documento.objects.exists())
        self.assertFalse(Alumno.objects.filter(matricula=ALUMNO["matricula"]).exists())
        self.assertFalse(Evento.objects.exists())
        # los mismos avisos que al generar, y el folio sigue siendo el primero
        cuerpo["campos"] = {}
        mal = self.cliente(self.sec1).post(ruta, cuerpo, format="json")
        self.assertIn("semestre", self.errores_campos(mal))
        self.assertTrue(self.emitir().data["folio"].endswith("-00001"))
        letrero.assert_called_once()  # el documento de verdad sale sin letrero

    def test_la_matricula_dice_que_documentos_tiene_de_hace_poco(self):
        def recientes(usuario):
            ruta = f"/api/alumnos/{ALUMNO['matricula']}/"
            return self.cliente(usuario).get(ruta).data["recientes"]

        self.emitir()
        doc = Documento.objects.get()
        # sec2 solo ve lo que emite, pero sí se entera de que ya lo hizo sec1
        esperado = [{"tipo": self.tipo.pk, "fecha": doc.fecha, "emitido_por": "sec1"}]
        self.assertEqual(recientes(self.sec2), esperado)
        self.assertEqual(recientes(self.admin), esperado)
        # si no puede emitir ese documento, no se le dice
        self.sec2.permisos.documentos_quitados.add(self.tipo)
        self.assertEqual(recientes(self.sec2), [])
        # ni cuentan los de hace más de un mes, ni los cancelados
        hace = timezone.now() - timedelta(days=31)
        Documento.objects.update(fecha=hace)
        self.assertEqual(recientes(self.admin), [])
        Documento.objects.update(fecha=doc.fecha, cancelado=True)
        self.assertEqual(recientes(self.admin), [])

    def test_se_busca_como_la_gente_escribe(self):
        alumno = {**ALUMNO, "nombre": "NÚÑEZ GARZA ANA SOFÍA"}
        r = self.emitir(alumno=alumno, recibo="B-778")
        self.assertEqual(r.status_code, 201, r.data)
        otro = {**ALUMNO, "matricula": "7654321", "nombre": "SOFÍA NADA"}
        self.assertEqual(self.emitir(alumno=otro, recibo="R-2").status_code, 201)
        codigo = r.data["codigo"]
        con_guiones = f"{codigo[:4]}-{codigo[4:8]}-{codigo[8:]}".lower()
        for q in ("nunez", "Ana Núñez", "sofia garza", r.data["folio"], "b-778",
                  codigo, con_guiones, f"  {ALUMNO['matricula']} "):  # fmt: skip
            lista = self.cliente(self.sec1).get("/api/documentos/", {"q": q}).data
            self.assertEqual([d["codigo"] for d in lista["results"]], [codigo], q)

    def test_no_pagado_no_deja_descargar_el_pdf(self):
        r = self.emitir(estado_pago="pendiente", recibo="")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertFalse(r.data["pdf_disponible"])
        doc = Documento.objects.get()
        respuesta = self.pdf(doc)
        self.assertEqual(respuesta.status_code, 402)
        self.assertNotIn(b"%PDF", respuesta.content)
        self.assertIn("no está pagado", respuesta.data["detail"])

    def test_el_administrador_tampoco_descarga_un_no_pagado(self):
        self.emitir(estado_pago="pendiente", recibo="")
        folio = Documento.objects.get().folio
        r = self.cliente(self.admin).get(f"/api/documentos/{folio}/pdf/")
        self.assertEqual(r.status_code, 402)

    def test_pagado_beca_y_sin_costo_si_descargan(self):
        emitidos = [
            ("pagado", self.emitir()),
            ("beca", self.emitir(estado_pago="beca", recibo="")),
            ("gratis", self.emitir_sin_pago()),
        ]
        for estado, r in emitidos:
            self.assertEqual(r.status_code, 201, r.data)
            self.assertEqual(r.data["estado_pago"], estado)
            self.assertTrue(r.data["pdf_disponible"], estado)
            ruta = f"/api/documentos/{r.data['folio']}/pdf/"
            descarga = self.cliente(self.sec1).get(ruta)
            self.assertEqual(descarga.status_code, 200, estado)
            self.assertTrue(descarga.content.startswith(b"%PDF"), estado)

    def test_al_registrar_el_pago_ya_se_puede_descargar(self):
        self.emitir(estado_pago="pendiente", recibo="")
        doc = Documento.objects.get()
        self.assertEqual(self.pdf(doc).status_code, 402)
        r = self.cliente(self.sec1).patch(
            f"/api/documentos/{doc.folio}/",
            {"estado_pago": "pagado", "recibo": "R-7"},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["pdf_disponible"])
        respuesta = self.pdf(doc)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.content.startswith(b"%PDF"))

    def test_si_vuelve_a_no_pagado_se_cierra_otra_vez(self):
        self.emitir()
        doc = Documento.objects.get()
        self.assertEqual(self.pdf(doc).status_code, 200)
        self.cliente(self.sec1).patch(
            f"/api/documentos/{doc.folio}/", {"estado_pago": "pendiente"}, format="json"
        )
        self.assertEqual(self.pdf(doc).status_code, 402)

    def test_un_documento_cancelado_sigue_dando_409_aunque_no_este_pagado(self):
        self.emitir(estado_pago="pendiente", recibo="")
        doc = Documento.objects.get()
        self.cliente(self.admin).post(
            f"/api/documentos/{doc.folio}/cancelar/", {"motivo": "x"}, format="json"
        )
        self.assertEqual(self.pdf(doc).status_code, 409)

    # --- envío por correo ----------------------------------------------
    def correo(self, doc, usuario=None, **cuerpo):
        cuerpo = cuerpo or {"correo": "alumno@uadec.edu.mx"}
        return self.cliente(usuario or self.sec1).post(
            f"/api/documentos/{doc.folio}/correo/", cuerpo, format="json"
        )

    @override_settings(CORREO_ACTIVO=True, DEFAULT_FROM_EMAIL="constancias@fime.test")
    def test_correo_manda_el_pdf_adjunto(self):
        self.emitir()
        doc = Documento.objects.get()
        r = self.correo(doc)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIn("alumno@uadec.edu.mx", r.data["detail"])
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, ["alumno@uadec.edu.mx"])
        self.assertEqual(msg.from_email, "constancias@fime.test")
        self.assertIn(doc.folio, msg.subject)
        self.assertIn(doc.codigo, msg.body)  # enlace de verificación
        nombre, contenido, tipo = msg.attachments[0]
        self.assertEqual((nombre, tipo), (f"{doc.folio}.pdf", "application/pdf"))
        self.assertEqual(
            contenido, self.pdf(doc).content
        )  # el mismo PDF que se descarga

    @override_settings(CORREO_ACTIVO=True)
    def test_correo_no_sale_si_no_esta_pagado(self):
        self.emitir(estado_pago="pendiente", recibo="")
        r = self.correo(Documento.objects.get())
        self.assertEqual(r.status_code, 402)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(CORREO_ACTIVO=True)
    def test_correo_no_sale_si_esta_cancelado(self):
        self.emitir()
        doc = Documento.objects.get()
        self.cliente(self.admin).post(
            f"/api/documentos/{doc.folio}/cancelar/", {"motivo": "x"}, format="json"
        )
        self.assertEqual(self.correo(doc).status_code, 409)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(CORREO_ACTIVO=True)
    def test_correo_valida_la_direccion(self):
        self.emitir()
        doc = Documento.objects.get()
        for malo in ("", "sin-arroba", "a@b", "x@y.com\nBcc: otro@z.com"):
            r = self.correo(doc, correo=malo)
            self.assertEqual(r.status_code, 400, malo)
            self.assertIn("correo", r.data)
        self.assertEqual(self.correo(doc, correo=None).status_code, 400)
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(CORREO_ACTIVO=True)
    def test_correo_solo_a_direcciones_de_uadec_edu_mx(self):
        self.emitir()
        doc = Documento.objects.get()
        ajenos = (
            "alumno@gmail.com",
            "alumno@example.com",
            "alumno@uadec.edu.mx.evil.com",  # el dominio solo lo parece
            "alumno@mail.uadec.edu.mx",  # un subdominio no es el dominio
            "alumno@xuadec.edu.mx",
            "alumno@uadec.edu",
            "uadec.edu.mx@gmail.com",
            '"alumno@uadec.edu.mx"@evil.com',
        )
        for correo in ajenos:
            r = self.correo(doc, correo=correo)
            self.assertEqual(r.status_code, 400, correo)
            self.assertIn("correo", r.data, correo)
        self.assertEqual(len(mail.outbox), 0)
        r = self.correo(doc, correo="alumno@gmail.com")
        self.assertIn("@uadec.edu.mx", str(r.data["correo"]))

    @override_settings(CORREO_ACTIVO=True)
    def test_correo_de_uadec_acepta_mayusculas_y_espacios_y_lo_normaliza(self):
        self.emitir()
        doc = Documento.objects.get()
        r = self.correo(doc, correo="  Alumno.Perez@UADEC.EDU.MX ")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(mail.outbox[0].to, ["alumno.perez@uadec.edu.mx"])

    @override_settings(CORREO_ACTIVO=True, CORREO_DOMINIO="fime.test")
    def test_el_dominio_permitido_se_puede_cambiar_por_configuracion(self):
        self.emitir()
        doc = Documento.objects.get()
        self.assertEqual(self.correo(doc, correo="a@uadec.edu.mx").status_code, 400)
        self.assertEqual(self.correo(doc, correo="a@fime.test").status_code, 200)

    @override_settings(CORREO_ACTIVO=False)
    def test_correo_apagado_avisa_que_no_esta_configurado(self):
        self.emitir()
        r = self.correo(Documento.objects.get())
        self.assertEqual(r.status_code, 503)
        self.assertIn("no está configurado", r.data["detail"])
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(CORREO_ACTIVO=True)
    def test_correo_si_el_servidor_de_correo_falla_no_filtra_detalles(self):
        self.emitir()
        doc = Documento.objects.get()
        with (
            patch.object(
                EmailMessage,
                "send",
                side_effect=smtplib.SMTPException("clave mala 123"),
            ),
            self.assertLogs("constancias.views", level="ERROR"),
        ):
            r = self.correo(doc)
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("clave mala", str(r.data))

    @override_settings(CORREO_ACTIVO=True)
    def test_correo_requiere_sesion_y_respeta_a_cada_secretaria(self):
        self.emitir()
        doc = Documento.objects.get()
        sin_sesion = self.cliente().post(
            f"/api/documentos/{doc.folio}/correo/",
            {"correo": "a@uadec.edu.mx"},
            format="json",
        )
        self.assertEqual(sin_sesion.status_code, 401)
        ajena = self.correo(doc, usuario=self.sec2)  # el documento es de sec1
        self.assertEqual(ajena.status_code, 404)
        self.assertEqual(len(mail.outbox), 0)

    def test_el_perfil_dice_si_el_correo_esta_configurado(self):
        for activo in (True, False):
            with override_settings(CORREO_ACTIVO=activo):
                r = self.cliente(self.sec1).get("/api/auth/yo/")
                self.assertEqual(r.data["correo_configurado"], activo)
        self.assertEqual(r.data["correo_dominio"], "uadec.edu.mx")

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
        otro = {**ALUMNO, "matricula": "7654321"}  # el primero ya quedó en el 957
        r = self.emitir(alumno=otro, campos={"semestre": "10"})
        self.assertIn("semestre", self.errores_campos(r))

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

    def test_el_tipo_dice_para_quien_es(self):
        r = self.cliente(self.sec1).get("/api/tipos/")
        self.assertEqual(r.data[0]["para"], "activo")

    def test_tipo_que_acepta_inactivos_permite_plan_y_carrera_inactivos(self):
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(
            acepta_planes_inactivos=True
        )
        # plan inactivo de una carrera activa
        r = self.emitir(alumno={**ALUMNO, "plan": "OLD"}, campos={"semestre": "8"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Documento.objects.get().datos["duracion"], "8")
        # carrera inactiva completa
        r = self.emitir(
            alumno={
                **ALUMNO,
                "matricula": "2200002",
                "carrera": "VIEJA",
                "plan": "V1",
            },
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
        self.assertTrue(integridad.datos_integros(doc))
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

    def test_beca_se_emite_sin_recibo(self):
        r = self.emitir(estado_pago="beca", recibo="")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Documento.objects.get().estado_pago, "beca")

    def emitir_sin_pago(self, **extra):
        # Se crea aquí (y no para todas las pruebas) para no quitarle el número 02
        # al «otro» tipo que algunas pruebas dan de alta.
        libre, _ = TipoDocumento.objects.get_or_create(
            nombre="Justificante",
            defaults={
                "cuerpo": "{nombre}.",
                "lleva_pago": False,
                "folio_prefijo": "CE",
            },
        )
        cuerpo = {"alumno": ALUMNO, "tipo": libre.pk, **extra}
        return self.cliente(self.sec1).post("/api/documentos/", cuerpo, format="json")

    def test_tipo_sin_pago_se_emite_sin_pedir_pago(self):
        r = self.emitir_sin_pago()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["estado_pago"], "gratis")
        self.assertFalse(r.data["lleva_pago"])
        self.assertEqual(Documento.objects.get().recibo, "")

    def test_tipo_sin_pago_ignora_el_pago_que_se_envie(self):
        r = self.emitir_sin_pago(estado_pago="pagado", recibo="R-9")
        self.assertEqual(r.status_code, 201, r.data)
        doc = Documento.objects.get()
        self.assertEqual((doc.estado_pago, doc.recibo), ("gratis", ""))

    def test_tipo_con_pago_exige_el_estado_de_pago(self):
        r = self.emitir(estado_pago="")
        self.assertEqual(r.status_code, 400)
        self.assertIn("estado_pago", r.data)
        cuerpo = {"alumno": ALUMNO, "tipo": self.tipo.pk, "campos": {"semestre": "3"}}
        r = self.cliente(self.sec1).post("/api/documentos/", cuerpo, format="json")
        self.assertIn("estado_pago", r.data)

    def test_tipo_con_pago_no_acepta_sin_costo(self):
        r = self.emitir(estado_pago="gratis", recibo="")
        self.assertEqual(r.status_code, 400)
        self.assertIn("estado_pago", r.data)

    def test_no_se_edita_el_pago_de_un_documento_sin_pago(self):
        self.emitir_sin_pago()
        folio = Documento.objects.get().folio
        r = self.cliente(self.sec1).patch(
            f"/api/documentos/{folio}/",
            {"estado_pago": "pagado", "recibo": "R-1"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Documento.objects.get().estado_pago, "gratis")

    def test_sin_costo_no_se_elige_al_editar_un_documento_con_pago(self):
        self.emitir()
        folio = Documento.objects.get().folio
        r = self.cliente(self.sec1).patch(
            f"/api/documentos/{folio}/", {"estado_pago": "gratis"}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_los_tipos_dicen_si_llevan_pago(self):
        TipoDocumento.objects.create(
            folio_prefijo="SACAD",
            nombre="Justificante",
            cuerpo="{nombre}.",
            lleva_pago=False,
        )
        r = self.cliente(self.sec1).get("/api/tipos/")
        lleva = {t["nombre"]: t["lleva_pago"] for t in r.data}
        self.assertEqual(lleva, {"Constancia": True, "Justificante": False})

    def test_la_api_no_maneja_costos_ni_montos(self):
        r = self.emitir()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertNotIn("monto", r.data)
        tipos = self.cliente(self.sec1).get("/api/tipos/")
        self.assertNotIn("costo", tipos.data[0])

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
        self.assertTrue(integridad.datos_integros(doc))

    def test_fecha_futura_rechazada_incluso_para_admin(self):
        manana = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertEqual(self.emitir(self.admin, fecha=manana).status_code, 400)

    # --- plantilla ----------------------------------------------------
    def test_bloque_opcional_solo_sale_si_se_llena(self):
        self.emitir()
        sin = render_cuerpo(Documento.objects.get())
        self.assertNotIn("Vacaciones", sin)
        ArchivoPdf.objects.all().delete()
        Documento.objects.all().delete()  # solo en pruebas: en la app nunca se borran
        self.emitir(campos={"vacaciones": "Verano 2026"})
        con = render_cuerpo(Documento.objects.get())
        self.assertIn("Vacaciones: Verano 2026.", con)

    def test_fecha_del_campo_se_muestra_en_formato_largo(self):
        self.emitir(campos={"egreso": "2026-06-30"})
        self.assertIn("30 de junio de 2026", render_cuerpo(Documento.objects.get()))

    def test_nombre_con_caracteres_que_el_pdf_no_dibuja(self):
        r = self.emitir(alumno={**ALUMNO, "nombre": "Łukasz Pérez"})
        self.assertEqual(r.status_code, 400, r.data)
        self.assertIn("Ł", r.data["alumno"]["nombre"][0])
        self.assertEqual(Documento.objects.count(), 0)

    def test_campo_con_caracteres_que_el_pdf_no_dibuja(self):
        errores = self.errores_campos(self.emitir(campos={"vacaciones": "Verano Ő"}))
        self.assertIn("Ő", errores["vacaciones"])

    def test_acentos_y_enes_si_se_aceptan(self):
        r = self.emitir(alumno={**ALUMNO, "nombre": "Muñoz Güemes Núñez"})
        self.assertEqual(r.status_code, 201, r.data)

    # --- número de tipo -----------------------------------------------
    def test_cada_tipo_lleva_su_numero_de_dos_digitos(self):
        otro = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Otro", cuerpo="x"
        )
        self.assertEqual((self.tipo.clave, otro.clave), ("01", "02"))
        tipos = self.cliente(self.sec1).get("/api/tipos/").data
        self.assertEqual([t["clave"] for t in tipos], ["01", "02"])

    def test_el_documento_y_la_lista_muestran_la_clave_del_tipo(self):
        r = self.emitir()
        self.assertEqual(r.data["tipo_clave"], "01")
        lista = self.cliente(self.sec1).get("/api/documentos/").data["results"]
        self.assertEqual(lista[0]["tipo_clave"], "01")

    def test_filtrar_la_lista_por_tipo(self):
        otro = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Otro", cuerpo="Hola {nombre}."
        )
        self.emitir()
        self.emitir_tipo(otro, {})
        api = self.cliente(self.admin)
        self.assertEqual(api.get("/api/documentos/").data["count"], 2)
        solo = api.get(f"/api/documentos/?tipo={otro.pk}").data
        self.assertEqual(solo["count"], 1)
        self.assertEqual(solo["results"][0]["tipo_clave"], "02")
        self.assertEqual(api.get("/api/documentos/?tipo=abc").data["count"], 2)

    def test_el_numero_de_un_tipo_con_documentos_no_se_puede_cambiar(self):
        self.emitir()
        self.tipo.numero = 7
        with self.assertRaises(ValidationError):
            self.tipo.save()
        self.tipo.refresh_from_db()
        self.assertEqual(self.tipo.numero, 1)

    def test_el_numero_de_un_tipo_sin_documentos_si_se_puede_cambiar(self):
        otro = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Otro", cuerpo="x"
        )
        otro.numero = 7
        otro.save()
        self.assertEqual(TipoDocumento.objects.get(pk=otro.pk).clave, "07")
        siguiente = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Siguiente", cuerpo="x"
        )
        self.assertEqual(siguiente.clave, "08")

    def test_el_panel_bloquea_el_numero_si_hay_documentos(self):
        admin_tipo = TipoAdmin(TipoDocumento, AdminSite())
        otro = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Otro", cuerpo="x"
        )
        self.emitir()
        self.assertEqual(admin_tipo.get_readonly_fields(None, self.tipo), ("numero",))
        self.assertEqual(admin_tipo.get_readonly_fields(None, otro), ())
        self.assertEqual(admin_tipo.get_readonly_fields(None, None), ())

    # --- formato del folio --------------------------------------------
    def test_folio_con_prefijo_de_secretaria_academica_y_consecutivo(self):
        anio = timezone.localdate().year
        self.emitir()
        self.emitir()
        folios = list(Documento.objects.order_by("id").values_list("folio", flat=True))
        self.assertEqual(folios, [f"SACAD-{anio}-00001", f"SACAD-{anio}-00002"])

    def test_el_consecutivo_reinicia_cada_anio(self):
        self.emitir()
        del_proximo = date(timezone.localdate().year + 1, 1, 15)
        anio = del_proximo.year
        with patch("constancias.models.timezone.localdate", return_value=del_proximo):
            self.assertEqual(
                Documento.siguiente_folio(self.tipo), f"SACAD-{anio}-00001"
            )

    def test_los_folios_con_el_formato_anterior_no_cuentan(self):
        self.emitir()
        Documento.objects.update(folio="FIME-2026-000001")  # emitido antes del cambio
        self.assertTrue(Documento.siguiente_folio(self.tipo).endswith("-00001"))

    def test_el_prefijo_se_configura(self):
        self.tipo.folio_prefijo = "FIME-SACAD"
        self.assertTrue(Documento.siguiente_folio(self.tipo).startswith("FIME-SACAD-"))

    def test_texto_que_no_cabe_en_la_hoja_no_emite_ni_gasta_folio(self):
        self.tipo.cuerpo = "{vacaciones}\n\n" * 4
        self.tipo.save()
        r = self.emitir(campos={"vacaciones": "palabra " * 240})
        self.assertEqual(r.status_code, 400, r.data)
        self.assertIn("no cabe", r.data["general"])
        self.assertEqual(Documento.objects.count(), 0)
        self.assertEqual(ArchivoPdf.objects.count(), 0)
        self.assertEqual(
            Documento.siguiente_folio(self.tipo),
            f"SACAD-{timezone.localdate().year}-00001",
        )

    # --- campo con valor inicial («A quien corresponda») -------------
    def tipo_con_destinatario(self, con_campo=True):
        tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD",
            nombre="Con destinatario",
            cuerpo="[si:dirigida_a]{dirigida_a}:\n\n[/si]Hola {nombre}.",
        )
        if con_campo:
            self.agregar_campo_destinatario(tipo)
        return tipo

    def agregar_campo_destinatario(self, tipo):
        CampoTipo.objects.create(
            tipo_documento=tipo, clave="dirigida_a", etiqueta="Dirigida a",
            tipo=T.TEXTO, requerido=False, valor_inicial="A quien corresponda",
        )  # fmt: skip

    def emitir_tipo(self, tipo, campos):
        cuerpo = {
            "alumno": ALUMNO, "tipo": tipo.pk, "campos": campos, "estado_pago": "beca"
        }  # fmt: skip
        return self.cliente(self.sec1).post("/api/documentos/", cuerpo, format="json")

    # --- campo «mes y año» ---------------------------------------------
    def tipo_con_mes(self):
        tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD",
            nombre="Con mes",
            cuerpo="{nombre} egresó en {egreso}.",
        )
        CampoTipo.objects.create(
            tipo_documento=tipo, clave="egreso", etiqueta="Mes y año de egreso",
            tipo=T.MES_ANIO, requerido=True,
        )  # fmt: skip
        return tipo

    def test_mes_y_anio_se_imprime_con_letra(self):
        tipo = self.tipo_con_mes()
        r = self.emitir_tipo(tipo, {"egreso": "2026-06"})
        self.assertEqual(r.status_code, 201, r.data)
        doc = Documento.objects.get()
        self.assertEqual(doc.datos["egreso"], "2026-06")
        self.assertEqual(render_cuerpo(doc), "JUAN PEREZ egresó en junio de 2026.")
        filas = {f["etiqueta"]: f["valor"] for f in r.data["detalles"]}
        self.assertEqual(filas["Mes y año de egreso"], "junio de 2026")

    def test_mes_y_anio_invalidos_se_rechazan(self):
        tipo = self.tipo_con_mes()
        for malo in (
            "2026-13",
            "2026-00",
            "2026-6",
            "2026-06-30",
            "1900-01",
            "2099-01",
            "junio",
            "-06",
            "2026-",
        ):
            r = self.emitir_tipo(tipo, {"egreso": malo})
            self.assertEqual(r.status_code, 400, malo)
            self.assertIn("egreso", r.data["campos"], malo)
        self.assertEqual(Documento.objects.count(), 0)

    def test_mes_y_anio_es_obligatorio_si_el_campo_lo_es(self):
        tipo = self.tipo_con_mes()
        self.assertEqual(self.emitir_tipo(tipo, {}).status_code, 400)

    def test_documento_con_fecha_completa_en_un_campo_mes_y_anio_se_lee_bien(self):
        # Documentos emitidos cuando el campo era una fecha completa.
        tipo = self.tipo_con_mes()
        self.emitir_tipo(tipo, {"egreso": "2026-06"})
        Documento.objects.update(
            datos={**Documento.objects.get().datos, "egreso": "2026-06-30"}
        )
        self.assertEqual(
            render_cuerpo(Documento.objects.get()),
            "JUAN PEREZ egresó en junio de 2026.",
        )

    # --- periodo de fechas (justificante de faltas) -----------------------
    def tipo_con_periodo(self):
        tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD",
            nombre="Con periodo",
            cuerpo="{nombre}: {rango_fechas}.",
        )
        for orden, (clave, requerido) in enumerate(
            [("fecha_inicio", True), ("fecha_fin", False)]
        ):
            CampoTipo.objects.create(
                tipo_documento=tipo, clave=clave, etiqueta=clave, tipo=T.FECHA,
                requerido=requerido, orden=orden,
            )  # fmt: skip
        return tipo

    def test_el_periodo_se_escribe_con_rango(self):
        tipo = self.tipo_con_periodo()
        r = self.emitir_tipo(
            tipo, {"fecha_inicio": "2026-12-07", "fecha_fin": "2026-12-11"}
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(
            render_cuerpo(Documento.objects.get()),
            "JUAN PEREZ: del 7 al 11 de diciembre de 2026.",
        )

    def test_sin_ultimo_dia_o_con_el_mismo_dia_es_un_solo_dia(self):
        tipo = self.tipo_con_periodo()
        for campos in (
            {"fecha_inicio": "2026-12-10"},
            {"fecha_inicio": "2026-12-10", "fecha_fin": ""},
            {"fecha_inicio": "2026-12-10", "fecha_fin": "2026-12-10"},
        ):
            ArchivoPdf.objects.all().delete()
            Documento.objects.all().delete()
            self.assertEqual(self.emitir_tipo(tipo, campos).status_code, 201, campos)
            self.assertEqual(
                render_cuerpo(Documento.objects.get()),
                "JUAN PEREZ: 10 de diciembre de 2026.",
            )

    def test_el_ultimo_dia_no_puede_ser_anterior_al_primero(self):
        tipo = self.tipo_con_periodo()
        r = self.emitir_tipo(
            tipo, {"fecha_inicio": "2026-12-11", "fecha_fin": "2026-12-07"}
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("fecha_fin", r.data["campos"])
        self.assertEqual(Documento.objects.count(), 0)

    # --- campo «promedio» -----------------------------------------------
    def tipo_con_promedio(self):
        tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD",
            nombre="Con promedio",
            cuerpo="{nombre} tiene {promedio}.",
        )
        CampoTipo.objects.create(
            tipo_documento=tipo, clave="promedio", etiqueta="Promedio general",
            tipo=T.PROMEDIO, requerido=True,
        )  # fmt: skip
        return tipo

    def test_promedio_se_guarda_con_dos_decimales(self):
        tipo = self.tipo_con_promedio()
        for escrito, guardado in (
            ("88.14", "88.14"),
            ("88.1", "88.10"),
            ("88", "88.00"),
            ("88.140", "88.14"),
            ("0", "0.00"),
            ("100", "100.00"),
            ("100.00", "100.00"),
        ):
            ArchivoPdf.objects.all().delete()  # el PDF emitido protege al documento
            Documento.objects.all().delete()
            r = self.emitir_tipo(tipo, {"promedio": escrito})
            self.assertEqual(r.status_code, 201, (escrito, r.data))
            self.assertEqual(Documento.objects.get().datos["promedio"], guardado)

    def test_promedio_fuera_de_rango_o_mal_escrito_se_rechaza(self):
        tipo = self.tipo_con_promedio()
        for malo in (
            "881.4",
            "100.01",
            "101",
            "-1",
            "-0.5",
            "88.145",
            "88.999",
            "abc",
            "NaN",
            "Infinity",
            "8,8",
            "",
        ):
            r = self.emitir_tipo(tipo, {"promedio": malo})
            self.assertEqual(r.status_code, 400, malo)
            self.assertIn("promedio", r.data["campos"], malo)
        self.assertEqual(Documento.objects.count(), 0)

    def test_el_catalogo_expone_el_valor_inicial(self):
        self.tipo_con_destinatario()
        tipos = self.cliente(self.sec1).get("/api/tipos/").data
        campos = next(t for t in tipos if t["nombre"] == "Con destinatario")["campos"]
        self.assertEqual(campos[0]["valor_inicial"], "A quien corresponda")

    def test_destinatario_por_defecto_se_imprime(self):
        tipo = self.tipo_con_destinatario()
        self.assertEqual(
            self.emitir_tipo(tipo, {"dirigida_a": "A quien corresponda"}).status_code,
            201,
        )
        self.assertTrue(
            render_cuerpo(Documento.objects.get()).startswith("A quien corresponda:")
        )

    def test_destinatario_vacio_se_omite(self):
        tipo = self.tipo_con_destinatario()
        self.assertEqual(self.emitir_tipo(tipo, {"dirigida_a": ""}).status_code, 201)
        doc = Documento.objects.get()
        self.assertEqual(doc.datos["dirigida_a"], "")
        self.assertEqual(render_cuerpo(doc), "Hola JUAN PEREZ.")

    def test_destinatario_personalizado(self):
        tipo = self.tipo_con_destinatario()
        self.emitir_tipo(tipo, {"dirigida_a": "Lic. Ana Pérez"})
        self.assertTrue(
            render_cuerpo(Documento.objects.get()).startswith("Lic. Ana Pérez:")
        )

    def test_documento_anterior_al_campo_conserva_el_valor_inicial(self):
        tipo = self.tipo_con_destinatario(con_campo=False)
        self.emitir_tipo(tipo, {})
        self.agregar_campo_destinatario(tipo)  # el campo se crea después
        doc = Documento.objects.get()
        self.assertNotIn("dirigida_a", doc.datos)
        self.assertTrue(integridad.datos_integros(doc))  # sus datos no cambiaron
        self.assertTrue(render_cuerpo(doc).startswith("A quien corresponda:"))

    # --- integridad y permisos ---------------------------------------
    def test_alterar_los_datos_se_detecta(self):
        self.emitir()
        doc = Documento.objects.get()
        doc.datos = {**doc.datos, "semestre": "9"}
        self.assertFalse(integridad.datos_integros(doc))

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
        self.assertTrue(integridad.datos_integros(doc))

    def test_cancelar_es_solo_del_administrador(self):
        self.emitir()
        folio = Documento.objects.get().folio
        url = f"/api/documentos/{folio}/cancelar/"
        self.assertEqual(
            self.cliente(self.sec1)
            .post(url, {"motivo": "x"}, format="json")
            .status_code,
            403,
        )
        self.cliente(self.admin).post(url, {"motivo": "error"}, format="json")
        self.assertEqual(
            self.cliente(self.sec1).get(f"/api/documentos/{folio}/pdf/").status_code,
            409,
        )

    # --- validación digital -------------------------------------------
    def emitido(self, **kwargs):
        """Emite un documento y devuelve (documento, bytes del PDF entregado)."""
        self.assertEqual(self.emitir(**kwargs).status_code, 201)
        doc = Documento.objects.get()
        pdf = self.cliente(self.sec1).get(f"/api/documentos/{doc.folio}/pdf/").content
        return doc, pdf

    def test_se_guarda_el_pdf_exacto_y_su_huella(self):
        doc, pdf = self.emitido()
        guardado = ArchivoPdf.objects.get(documento=doc)
        self.assertEqual(bytes(guardado.contenido), pdf)
        self.assertEqual(doc.huella_pdf, integridad.sha256(pdf))
        self.assertEqual(len(doc.huella_pdf), 64)

    def test_el_pdf_no_cambia_si_se_edita_la_plantilla(self):
        doc, antes = self.emitido()
        TipoDocumento.objects.update(cuerpo="Otro texto completamente distinto.")
        despues = self.cliente(self.sec1).get(f"/api/documentos/{doc.folio}/pdf/")
        self.assertEqual(despues.content, antes)

    def test_el_codigo_es_largo_no_adivinable_y_va_en_el_pdf(self):
        doc, pdf = self.emitido()
        self.assertEqual(len(doc.codigo), 12)
        self.assertTrue(set(doc.codigo) <= set(ALFABETO_CODIGO))
        self.assertNotIn(doc.codigo, doc.folio)
        self.assertRegex(doc.codigo_visible, r"^\w{4}-\w{4}-\w{4}$")
        self.assertIn(f"/{doc.codigo}".encode(), pdf)  # el QR enlaza con el código

    def test_los_codigos_no_se_repiten(self):
        self.emitir()
        self.emitir()
        codigos = set(Documento.objects.values_list("codigo", flat=True))
        self.assertEqual(len(codigos), 2)

    def test_verificar_por_codigo_muestra_lo_que_dice_la_hoja(self):
        doc, _ = self.emitido()
        r = self.cliente().get(f"/api/verificar/{doc.codigo}/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["valido"])
        self.assertEqual(r.data["estado"], "vigente")
        d = r.data["documento"]
        self.assertEqual(d["nombre"], "JUAN PEREZ")
        self.assertEqual(d["folio"], doc.folio)
        self.assertEqual(d["codigo"], doc.codigo_visible)
        filas = {f["etiqueta"]: f["valor"] for f in d["detalles"]}
        self.assertEqual(filas["Matrícula"], "1234567")
        self.assertEqual(filas["Semestre"], "3 de 9")
        self.assertNotIn("Plan de estudios", filas)
        # Nada de cobro ni de quién la emitió.
        for ajeno in ("monto", "recibo", "estado_pago", "emitido_por", "sec1"):
            self.assertNotIn(ajeno, str(r.data))

    def test_el_codigo_se_acepta_con_guiones_y_minusculas(self):
        doc, _ = self.emitido()
        for escrito in (
            doc.codigo_visible,
            doc.codigo.lower(),
            f" {doc.codigo_visible.lower()} ",
        ):
            r = self.cliente().get(f"/api/verificar/{escrito}/")
            self.assertTrue(r.data["valido"], escrito)

    def test_el_portal_no_permite_bajar_el_pdf(self):
        doc, _ = self.emitido()
        for ruta in (doc.codigo, doc.codigo_visible):
            self.assertEqual(
                self.cliente().get(f"/api/verificar/{ruta}/pdf/").status_code, 404
            )
        datos = self.cliente().get(f"/api/verificar/{doc.codigo}/").data["documento"]
        self.assertIn("Unidad Norte", datos["emisor"])
        self.assertNotIn("pdf", str(datos).lower())

    def test_el_folio_ya_no_sirve_para_verificar(self):
        doc, _ = self.emitido()
        r = self.cliente().get(f"/api/verificar/{doc.folio}/")
        self.assertFalse(r.data["encontrado"])
        self.assertEqual(r.data["estado"], "no_encontrado")
        self.assertIsNone(r.data["documento"])

    def test_codigo_inexistente(self):
        r = self.cliente().get("/api/verificar/AAAA-BBBB-CCCC/")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["encontrado"])
        self.assertFalse(r.data["valido"])

    def test_no_se_verifica_subiendo_archivos(self):
        r = self.cliente().post("/api/verificar-archivo/", {}, format="multipart")
        self.assertEqual(r.status_code, 404)

    def test_documento_cancelado_se_reconoce_pero_no_es_valido(self):
        doc, _ = self.emitido()
        self.cliente(self.admin).post(
            f"/api/documentos/{doc.folio}/cancelar/", {"motivo": "error"}, format="json"
        )
        r = self.cliente().get(f"/api/verificar/{doc.codigo}/")
        self.assertTrue(r.data["encontrado"])
        self.assertFalse(r.data["valido"])
        self.assertEqual(r.data["estado"], "cancelado")

    def test_datos_alterados_en_la_base_se_detectan(self):
        doc, _ = self.emitido()
        Documento.objects.filter(pk=doc.pk).update(datos={**doc.datos, "semestre": "9"})
        r = self.cliente().get(f"/api/verificar/{doc.codigo}/")
        self.assertEqual(r.data["estado"], "alterado")
        self.assertFalse(r.data["valido"])

    def test_pdf_guardado_alterado_en_la_base_se_detecta(self):
        doc, pdf = self.emitido()
        ArchivoPdf.objects.filter(documento=doc).update(contenido=pdf + b"x")
        r = self.cliente().get(f"/api/verificar/{doc.codigo}/")
        self.assertEqual(r.data["estado"], "alterado")
        self.assertFalse(r.data["valido"])

    def test_documento_anterior_se_congela_al_pedir_su_pdf(self):
        doc, _ = self.emitido()
        ArchivoPdf.objects.all().delete()
        Documento.objects.filter(pk=doc.pk).update(huella_pdf="")
        doc.refresh_from_db()
        primero = services.pdf_de(doc)
        doc.refresh_from_db()
        self.assertEqual(doc.huella_pdf, integridad.sha256(primero))
        TipoDocumento.objects.update(cuerpo="Texto nuevo.")
        self.assertEqual(services.pdf_de(doc), primero)  # ya no cambia

    def test_filtros_de_la_lista(self):
        self.emitir()
        self.emitir(estado_pago="pendiente", recibo="")
        r = self.cliente(self.admin).get("/api/documentos/?estado_pago=pagado")
        self.assertEqual(r.data["count"], 1)
        self.assertNotIn("total_cobrado", r.data)
