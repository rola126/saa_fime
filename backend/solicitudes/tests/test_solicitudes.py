from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import Evento
from constancias.models import (
    Alumno,
    CampoTipo,
    CargaPadron,
    Carrera,
    Documento,
    Permisos,
    PlanEstudios,
    TipoDocumento,
)
from constancias.pdf import texto_de
from constancias.periodos import semestre_de
from constancias.tests.test_seguridad import HASH_RAPIDO
from pagos.models import Adeudo, Concepto, CuentaRevisada, Ficha
from solicitudes import acceso
from solicitudes.hojas import hojas_de_codigos
from solicitudes.models import CodigoDeEntrada, Cuenta, Solicitud

PORTAL = "/api/portal/"
RUTA = "/api/solicitudes/"
CLAVE = "circuito-azul-94"
T = CampoTipo.Tipo


class EnHilo:
    """El correo sale en el momento: así la prueba no espera a otro hilo."""

    def __init__(self, target, args):
        self.start = lambda: target(*args)


@override_settings(PASSWORD_HASHERS=HASH_RAPIDO)
class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec = User.objects.create_user("sec", password="x")
        cls.tipo = TipoDocumento.objects.create(
            nombre="Constancia de prueba", en_linea=True,
            cuerpo="<b>{nombre}</b>, {semestre}, {motivo}, {periodo}",
        )  # fmt: skip
        for orden, (clave, tipo, requerido) in enumerate(
            [
                ("semestre", T.SEMESTRE, True),
                ("motivo", T.TEXTO, True),
                ("periodo", T.PERIODO, True),
            ]
        ):
            CampoTipo.objects.create(
                tipo_documento=cls.tipo, clave=clave, etiqueta=clave.title(),
                tipo=tipo, requerido=requerido, orden=orden,
            )  # fmt: skip
        cls.permisos = Permisos.objects.create(
            usuario=cls.sec, usa_solicitudes=True, usa_tramites=True, usa_pagos=True
        )
        cls.permisos.documentos.add(cls.tipo)
        carrera = Carrera.objects.create(nombre="CARRERA INVENTADA")
        PlanEstudios.objects.create(carrera=carrera, clave="P1", duracion_semestres=9)
        cls.ana = Alumno.objects.create(
            matricula="25059812", nombre="ANA PEÑA RUIZ", carrera=carrera.nombre,
            plan="P1", semestre=3, estado="activo", correo="ana@uadec.edu.mx",
        )  # fmt: skip
        cls.luis = Alumno.objects.create(
            matricula="25059813", nombre="LUIS MORA", carrera=carrera.nombre,
            plan="P1", semestre=5, estado="activo",
        )  # fmt: skip

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.encender()

    def encender(self, clave="solicitudes", activo=True):
        ruta = f"/api/gestion/modulos/{clave}/"
        r = self.cliente(self.admin).patch(ruta, {"activo": activo}, format="json")
        self.assertEqual(r.status_code, 200)

    def cliente(self, usuario):
        """Con sesión de verdad: ``force_authenticate`` se salta el candado."""
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def navegador(self):
        """El de un alumno, que sí revisa CSRF, con su cookie ya puesta."""
        cliente = APIClient(enforce_csrf_checks=True)
        self.assertEqual(cliente.get(PORTAL).data["alumno"], None)
        cliente.credentials(HTTP_X_CSRFTOKEN=cliente.cookies["csrftoken"].value)
        return cliente

    def mandar(self, cliente, ruta, **datos):
        return cliente.post(f"{PORTAL}{ruta}/", datos, format="json")

    def dentro(self, alumno=None, contrasena=CLAVE):
        """Un alumno que ya creó su contraseña y entró."""
        alumno = alumno or self.ana
        cliente = self.navegador()
        r = self.mandar(
            cliente, "contrasena", matricula=alumno.matricula,
            codigo=acceso.nuevo_codigo(alumno), contrasena=contrasena,
        )  # fmt: skip
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["alumno"]["matricula"], alumno.matricula)
        return cliente

    def pedir(self, cliente, **campos):
        campos = campos or {"motivo": "Beca"}
        return self.mandar(cliente, "pedir", tipo=self.tipo.pk, campos=campos)


class EntradaTest(Base):
    def test_con_el_codigo_de_ventanilla_crea_su_contrasena_y_entra(self):
        r = self.cliente(self.sec).post(
            f"{RUTA}codigos/", {"matricula": "25059812"}, format="json"
        )
        codigo = r.data["clave"]
        self.assertEqual((r.status_code, len(codigo)), (200, 8))
        self.assertEqual(r.data["nombre"], "ANA PEÑA RUIZ")
        evento = Evento.objects.first()
        self.assertEqual(evento.accion, "Dio a un alumno su código para entrar")
        self.assertNotIn(codigo, evento.objeto + evento.detalle)
        self.assertNotIn(codigo, CodigoDeEntrada.objects.get().huella)

        nav = self.navegador()
        datos = {"matricula": "25059812", "codigo": codigo}
        for mala in ("corta", "1234567890"):
            r = self.mandar(nav, "contrasena", **datos, contrasena=mala)
            self.assertEqual((r.status_code, list(r.data)), (400, ["contrasena"]))
        r = self.mandar(nav, "contrasena", **datos, contrasena=CLAVE)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(nav.get(PORTAL).data["alumno"]["nombre"], "ANA PEÑA RUIZ")
        self.assertNotIn(CLAVE, Cuenta.objects.get().contrasena)
        # el código sirve una sola vez
        r = self.mandar(nav, "contrasena", **datos, contrasena=CLAVE)
        self.assertEqual((r.status_code, list(r.data)), (400, ["detail"]))
        # sale, y vuelve a entrar con su contraseña
        self.mandar(nav, "salir")
        self.assertIsNone(nav.get(PORTAL).data["alumno"])
        self.assertEqual(self.pedir(nav).status_code, 401)
        r = self.mandar(nav, "entrar", matricula="25059812", contrasena=CLAVE)
        self.assertEqual(r.data["alumno"]["matricula"], "25059812")
        self.assertEqual(
            list(Evento.objects.values_list("usuario", "accion")[:2]),
            [
                ("alumno 25059812", "Entró a su página"),
                ("alumno 25059812", "Creó la contraseña de su página"),
            ],
        )
        self.assertFalse(Evento.objects.filter(detalle__contains=CLAVE).exists())

    def test_quien_se_equivoca_no_sabe_si_la_matricula_existe(self):
        self.dentro()
        nav = self.navegador()
        respuestas = [
            self.mandar(nav, "entrar", matricula=m, contrasena="otra-cosa-9")
            for m in ("25059812", "25059813", "999")
        ]
        self.assertEqual({r.status_code for r in respuestas}, {400})
        self.assertEqual(len({str(r.data) for r in respuestas}), 1)

    def test_el_codigo_vence_y_tiene_cinco_intentos(self):
        nav = self.navegador()

        def probar(codigo):
            datos = {"matricula": "25059812", "codigo": codigo, "contrasena": CLAVE}
            return self.mandar(nav, "contrasena", **datos).status_code

        codigo = acceso.nuevo_codigo(self.ana)
        CodigoDeEntrada.objects.update(vence=timezone.now())
        self.assertEqual(probar(codigo), 400)
        codigo = acceso.nuevo_codigo(self.ana)
        for _ in range(acceso.INTENTOS):
            self.assertEqual(probar("0"), 400)
        self.assertEqual(probar(codigo), 400)  # el bueno, pero ya tarde
        # el de otro alumno no le sirve
        self.assertEqual(probar(acceso.nuevo_codigo(self.luis)), 400)
        viejo = acceso.nuevo_codigo(self.ana)
        nuevo = acceso.nuevo_codigo(self.ana)
        self.assertEqual(probar(viejo), 400)
        self.assertEqual(probar(nuevo), 200)

    @override_settings(CORREO_ACTIVO=True)
    @patch("solicitudes.acceso.Thread", EnHilo)
    def test_el_codigo_por_correo_solo_llega_al_del_padron(self):
        nav = self.navegador()
        for matricula in ("25059812", "25059813", "999"):  # Luis no tiene correo
            r = self.mandar(nav, "codigo", matricula=matricula)
            self.assertEqual((r.status_code, r.data), (200, {}))
        [correo] = mail.outbox
        self.assertEqual(correo.to, ["ana@uadec.edu.mx"])
        self.assertFalse(CodigoDeEntrada.objects.filter(alumno=self.luis).exists())
        [codigo] = [p for p in correo.body.split() if p.isdigit() and len(p) == 8]
        r = self.mandar(
            nav, "contrasena", matricula="25059812", codigo=codigo, contrasena=CLAVE
        )
        self.assertEqual(r.status_code, 200)

    @override_settings(CORREO_ACTIVO=False)
    def test_sin_correo_no_se_gasta_el_codigo_de_ventanilla(self):
        nav = self.navegador()
        self.assertFalse(nav.get(PORTAL).data["correo"])
        codigo = acceso.nuevo_codigo(self.ana)
        self.mandar(nav, "codigo", matricula="25059812")
        self.assertIsNotNone(acceso.usar_codigo("25059812", codigo))

    def test_las_hojas_de_una_carrera_dan_su_codigo_a_quien_no_ha_entrado(self):
        self.dentro()  # Ana ya creó su contraseña
        extra = {"carrera": self.ana.carrera, "semestre": 1}
        Alumno.objects.create(matricula="1", nombre="YA SE FUE", estado="baja", **extra)
        Alumno.objects.create(
            matricula="2", nombre="DE OTRA", carrera="OTRA", estado="activo"
        )
        sec, ruta = self.cliente(self.sec), f"{RUTA}codigos/hojas/"

        def cuentas():
            campos = ("alumnos", "faltan", "con_codigo")
            return [tuple(c[n] for n in campos) for c in sec.get(ruta).data]

        self.assertEqual(cuentas(), [(2, 1, 0), (1, 1, 0)])
        dados = []
        with patch(
            "solicitudes.views.hojas_de_codigos",
            side_effect=lambda *a: dados.append(a) or hojas_de_codigos(*a),
        ):
            r = sec.post(ruta, {"carrera": self.ana.carrera}, format="json")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(r["Cache-Control"], "private, no-store")
        self.assertEqual(cuentas(), [(2, 1, 1), (1, 1, 0)])
        [(_, [(alumno, codigo)], hasta, pagina)] = dados
        self.assertEqual((alumno, len(codigo)), (self.luis, 8))
        self.assertTrue(pagina.endswith("/alumnos"))
        evento = Evento.objects.first()
        self.assertEqual(evento.objeto, self.ana.carrera)
        self.assertEqual(evento.detalle, "alumnos: 1")
        self.assertEqual(Evento.objects.filter(accion=evento.accion).count(), 1)
        # sirve hasta el último día que dice el papel, y no al siguiente
        mediodia = timezone.make_aware(datetime.combine(hasta, time(12)))
        for dias, esperado in ((1, None), (0, self.luis)):
            ahora = mediodia + timedelta(days=dias)
            with patch("solicitudes.acceso.timezone.now", return_value=ahora):
                self.assertEqual(acceso.usar_codigo("25059813", codigo), esperado)

        acceso.guardar_contrasena(self.luis, CLAVE)
        r = sec.post(ruta, {"carrera": self.ana.carrera}, format="json")
        self.assertEqual((r.status_code, list(r.data)), (400, ["carrera"]))

    def test_las_hojas_no_se_sacan_sin_el_modulo(self):
        otro = User.objects.create_user("otro", password="x")
        Permisos.objects.create(usuario=otro, usa_tramites=True)
        r = self.cliente(otro).post(
            f"{RUTA}codigos/hojas/", {"carrera": self.ana.carrera}, format="json"
        )
        self.assertEqual(r.status_code, 403)
        self.assertFalse(CodigoDeEntrada.objects.exists())

    def test_las_hojas_van_por_semestre(self):
        dados = [
            (
                Alumno(matricula=f"{n}", nombre="NOMBRE & <LARGO> " * 4, semestre=s),
                "12345678",
            )
            for s in (1, 2, None)
            for n in range(13)
        ]
        hoja = hojas_de_codigos("CARRERA", dados, date(2027, 1, 11), "https://x.mx/a")
        # trece no caben en una hoja: dos por cada semestre
        self.assertEqual(hoja.count(b"/Type /Page\n"), 6)

    def test_cambiar_la_contrasena_cierra_las_otras_sesiones(self):
        antes = self.dentro()
        self.dentro(contrasena="otra-distinta-73")
        self.assertIsNone(antes.get(PORTAL).data["alumno"])

    def test_se_exige_csrf_tambien_para_entrar(self):
        self.dentro()
        nav = APIClient(enforce_csrf_checks=True)
        datos = {"matricula": "25059812", "contrasena": CLAVE}
        self.assertEqual(self.mandar(nav, "entrar", **datos).status_code, 403)

    def test_hay_limite_de_intentos_por_matricula(self):
        nav = self.navegador()

        def intentar(matricula):
            datos = {"matricula": matricula, "contrasena": "no-es-esta-1"}
            return self.mandar(nav, "entrar", **datos).status_code

        with patch(
            "solicitudes.views.PorMatriculaThrottle.rate", "2/hour", create=True
        ):
            estados = [intentar("25059812") for _ in range(3)]
            self.assertEqual(estados, [400, 400, 429])
            self.assertEqual(intentar("25059813"), 400)

    def test_ninguna_entrada_abre_la_otra(self):
        alumno = self.dentro()
        for ruta in (RUTA, "/api/documentos/", "/api/pagos/fichas/", "/api/auth/yo/"):
            self.assertEqual(alumno.get(ruta).status_code, 401, ruta)
        self.assertEqual(alumno.get("/admin/").status_code, 302)
        for usuario in (self.sec, self.admin):
            self.assertIsNone(self.cliente(usuario).get(PORTAL).data["alumno"])

    def test_apagado_el_modulo_se_cierra_la_pagina(self):
        alumno = self.dentro()
        self.encender(activo=False)
        self.assertEqual(alumno.get(PORTAL).status_code, 404)
        self.assertEqual(self.pedir(alumno).status_code, 404)
        self.assertEqual(self.cliente(self.sec).get(RUTA).status_code, 403)


class PedirTest(Base):
    def emitir(self, solicitud, usuario=None, **cambios):
        cliente = self.cliente(usuario or self.sec)
        captura = cliente.get(f"{RUTA}{solicitud.pk}/captura/")
        self.assertEqual(captura.status_code, 200)
        cuerpo = {**captura.data, **cambios}
        cuerpo.pop("foto")
        return cliente.post(f"{RUTA}{solicitud.pk}/emitir/", cuerpo, format="json")

    def test_pide_la_secretaria_la_hace_y_al_pagar_la_descarga(self):
        ana = self.dentro()
        [tipo] = ana.get(PORTAL).data["tipos"]
        # el semestre lo dice el padrón y el periodo lo pone el sistema
        self.assertEqual([c["clave"] for c in tipo["campos"]], ["motivo"])
        for campos in ({"motivo": ""}, {"motivo": "Beca", "semestre": "9"}):
            r = self.pedir(ana, **campos)
            self.assertEqual((r.status_code, list(r.data)), (400, ["campos"]))
        r = self.pedir(ana)
        self.assertEqual(r.data["solicitudes"][0]["situacion"], "pedida")
        r = self.pedir(ana)
        self.assertEqual((r.status_code, list(r.data)), (400, ["tipo"]))
        self.assertEqual(
            Evento.objects.filter(accion="Pidió un documento en línea").count(), 1
        )

        [suya] = self.cliente(self.sec).get(RUTA).data["results"]
        self.assertEqual(suya["alumno"]["nombre"], "ANA PEÑA RUIZ")
        self.assertEqual(suya["detalles"], [{"etiqueta": "Motivo", "valor": "Beca"}])
        solicitud = Solicitud.objects.get()
        r = self.emitir(solicitud)
        self.assertEqual(r.status_code, 201, r.data)
        documento = Documento.objects.get()
        self.assertEqual(documento.datos["motivo"], "Beca")
        self.assertEqual(self.cliente(self.sec).get(RUTA).data["results"], [])
        [hecha] = self.cliente(self.sec).get(f"{RUTA}?estado=atendidas").data["results"]
        self.assertEqual(hecha["atendida_por"], "sec")
        # ya hecha no se hace otra vez, y sin pagar no se descarga
        self.assertEqual(self.emitir(solicitud).status_code, 400)
        self.assertEqual(Documento.objects.count(), 1)
        [estado] = ana.get(PORTAL).data["solicitudes"]
        self.assertEqual(
            (estado["situacion"], estado["documento"]), ("por_pagar", None)
        )
        pdf = f"{PORTAL}documentos/{documento.codigo}/"
        self.assertEqual(ana.get(pdf).status_code, 409)
        Documento.objects.update(estado_pago="pagado")
        [estado] = ana.get(PORTAL).data["solicitudes"]
        self.assertEqual(estado["situacion"], "lista")
        self.assertEqual(estado["documento"], documento.codigo)
        r = ana.get(pdf)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertIn("no-store", r["Cache-Control"])
        # nadie más la baja
        self.assertEqual(self.dentro(self.luis).get(pdf).status_code, 404)
        self.assertEqual(self.navegador().get(pdf).status_code, 401)

    def test_ve_lo_que_debe_y_se_hace_su_ficha(self):
        self.encender("pagos")
        cuota = Concepto.objects.create(
            clave=1, nombre="Cuota interna", precio=400, en_cuenta=True
        )
        suyo, viejo, ajeno = (
            Adeudo.objects.create(
                alumno=alumno, concepto=cuota, semestre=semestre, monto=400,
                cargado_por=self.sec,
            )
            for alumno, semestre in (
                (self.ana, "2027-1"), (self.ana, "2026-2"), (self.luis, "2027-1"),
            )
        )  # fmt: skip
        ana = self.dentro()
        datos = ana.get(PORTAL).data
        self.assertEqual(
            [(d["id"], d["concepto"], d["monto"]) for d in datos["debe"]],
            [
                (viejo.pk, "Cuota interna, agosto – diciembre 2026", "400.00"),
                (suyo.pk, "Cuota interna, enero – junio 2027", "400.00"),
            ],
        )
        self.assertFalse(datos["al_corriente"])
        for mal in ([], [ajeno.pk], [suyo.pk, ajeno.pk]):
            r = self.mandar(ana, "ficha", adeudos=mal)
            self.assertEqual((r.status_code, list(r.data)), (400, ["adeudos"]))
        r = self.mandar(ana, "ficha", adeudos=[suyo.pk])
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([d["id"] for d in r.data["debe"]], [viejo.pk])
        ficha = Ficha.objects.get()
        (suya,) = r.data["fichas"]
        # la hizo él: no tiene que decir si está bien
        self.assertEqual(suya["codigo"], ficha.codigo)
        self.assertTrue(suya["revisada"])
        self.assertIsNone(ficha.creada_por)
        self.assertEqual(Evento.objects.first().accion, "Hizo su ficha de lo que debe")
        # quien atiende la ve como cualquier otra
        ruta = f"/api/pagos/fichas/{ficha.pk}/"
        self.assertIsNone(self.cliente(self.sec).get(ruta).data["creada_por"])
        # si se le vence, vuelve a deberlo y la vencida ya no estorba
        Ficha.objects.update(vence=timezone.now())
        datos = ana.get(PORTAL).data
        self.assertEqual((len(datos["debe"]), datos["fichas"]), (2, []))
        # sin Pagos encendido no hay qué pagar
        self.encender("pagos", False)
        datos = ana.get(PORTAL).data
        self.assertEqual((datos["debe"], datos["al_corriente"]), ([], False))
        r = self.mandar(ana, "ficha", adeudos=[suyo.pk])
        self.assertEqual(r.status_code, 404)

    def test_paga_en_parcialidades_y_ve_las_que_ya_pago(self):
        self.encender("pagos")
        ana = self.dentro()
        especial = Concepto.objects.create(
            clave=1, nombre="Examen especial", precio=700, en_cuenta=True,
            en_parcialidades=True,
        )  # fmt: skip
        suyo = Adeudo.objects.create(
            alumno=self.ana, concepto=especial, semestre="2027-1", monto=700
        )
        r = self.mandar(ana, "ficha", adeudos=[suyo.pk], montos={str(suyo.pk): "250"})
        self.assertEqual((r.status_code, r.data["debe"]), (200, []), r.data)
        ficha = Ficha.objects.get()
        # la pagó en la ventanilla, sin avisar, y el plazo de la ficha ya pasó
        ficha.pagos.create(
            fecha=timezone.localdate(), monto=250, clave="R-1", confirmado_por=self.sec
        )
        Ficha.objects.update(vence=timezone.now() - timedelta(hours=1))
        datos = ana.get(PORTAL).data
        debe = datos["debe"][0]
        self.assertEqual(
            (debe["monto"], debe["saldo"], debe["parcialidades"]),
            ("700.00", "450.00", True),
        )
        self.assertEqual([f["codigo"] for f in datos["fichas"]], [ficha.codigo])

    def test_mientras_deba_su_cuota_no_pide_ni_se_le_hace_nada(self):
        self.encender("pagos")
        ana = self.dentro()
        self.assertEqual(self.pedir(ana).status_code, 200)
        ciclo = semestre_de(timezone.localdate())
        cuota = Concepto.objects.create(
            clave=1, nombre="Cuota interna", precio=400, en_cuenta=True,
            cada_ciclo=True, dias_para_pagar=10,
        )  # fmt: skip
        adeudo = Adeudo.objects.create(
            alumno=self.ana, concepto=cuota, semestre=ciclo, monto=400
        )
        debe = [f"Cuota interna, {texto_de(ciclo).lower()}"]
        # mientras tenga días, sabe hasta cuándo y puede pedir
        datos = ana.get(PORTAL).data
        limite = timezone.localdate() + timedelta(days=10)
        self.assertEqual(
            (datos["cuotas"], datos["debe"][0]["limite"]), ([], limite.isoformat())
        )
        Adeudo.objects.update(cargado=timezone.now() - timedelta(days=11))
        self.assertEqual(ana.get(PORTAL).data["cuotas"], debe)
        r = self.pedir(ana)
        self.assertEqual((r.status_code, list(r.data)), (400, ["matricula"]))
        # lo que ya había pedido espera a que pague
        r = self.emitir(Solicitud.objects.get())
        self.assertEqual(r.status_code, 400)
        self.assertIn(debe[0], str(r.data["alumno"]["matricula"]))
        self.assertFalse(Documento.objects.exists())
        # condonada, ya no debe
        Adeudo.objects.filter(pk=adeudo.pk).update(
            cancelado=timezone.now(), condonado=True
        )
        self.assertEqual(ana.get(PORTAL).data["cuotas"], [])
        self.assertEqual(self.emitir(Solicitud.objects.get()).status_code, 201)

    def test_solo_se_le_dice_que_va_al_corriente_si_ya_se_reviso(self):
        self.encender("pagos")
        ana = self.dentro()
        self.assertFalse(ana.get(PORTAL).data["al_corriente"])
        CuentaRevisada.objects.create(alumno=self.ana, revisada_por=self.sec)
        self.assertTrue(ana.get(PORTAL).data["al_corriente"])

    def test_ve_su_ficha_y_lo_que_le_carga_otra_persona(self):
        self.encender("pagos")
        ana = self.dentro()
        self.pedir(ana)
        codigo = self.emitir(Solicitud.objects.get()).data["codigo"]
        documento = Documento.objects.get()
        self.assertEqual(codigo, documento.codigo)
        sec = self.cliente(self.sec)
        cuerpo = {
            "tipo": "alumno",
            "matricula": "25059812",
        }
        fichas = []
        for extra in ({"documento": documento.codigo}, {}):
            clave = 5 + len(fichas)
            concepto = Concepto.objects.create(
                clave=clave, nombre=f"C{clave}", precio=80
            )
            cuerpo["renglones"] = [{"concepto": concepto.pk}]
            r = sec.post("/api/pagos/fichas/", {**cuerpo, **extra}, format="json")
            self.assertEqual(r.status_code, 201, r.data)
            fichas.append(r.data["codigo"])
        datos = ana.get(PORTAL).data
        self.assertEqual(datos["solicitudes"][0]["ficha"]["codigo"], fichas[0])
        self.assertEqual([f["codigo"] for f in datos["fichas"]], [fichas[1]])
        # lo de ella no lo ve nadie más; con Pagos apagado, tampoco ella
        self.assertEqual(self.dentro(self.luis).get(PORTAL).data["fichas"], [])
        self.encender("pagos", False)
        datos = ana.get(PORTAL).data
        self.assertEqual(
            (datos["fichas"], datos["solicitudes"][0]["ficha"]), ([], None)
        )

    def test_se_rechaza_con_motivo_y_puede_pedirla_otra_vez(self):
        ana = self.dentro()
        self.pedir(ana)
        ruta = f"{RUTA}{Solicitud.objects.get().pk}/rechazar/"
        sec = self.cliente(self.sec)
        self.assertEqual(
            sec.post(ruta, {"motivo": " "}, format="json").status_code, 400
        )
        r = sec.post(ruta, {"motivo": "Falta tu credencial."}, format="json")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "rechazada"))
        self.assertEqual(
            sec.post(ruta, {"motivo": "Otra vez"}, format="json").status_code, 400
        )
        [suya] = ana.get(PORTAL).data["solicitudes"]
        self.assertEqual(suya["rechazo"], "Falta tu credencial.")
        self.assertEqual(self.pedir(ana).status_code, 200)

    def test_si_se_cancela_su_documento_vuelve_a_la_lista(self):
        ana = self.dentro()
        self.pedir(ana)
        solicitud = Solicitud.objects.get()
        self.emitir(solicitud)
        Documento.objects.update(cancelado=True)
        self.assertEqual(self.pedir(ana).status_code, 400)
        self.assertEqual(self.cliente(self.sec).get(RUTA).data["count"], 1)
        self.assertEqual(self.emitir(solicitud).status_code, 201)
        self.assertEqual(self.cliente(self.sec).get(RUTA).data["count"], 0)

    def test_si_ya_lo_pago_el_que_lo_reemplaza_no_se_le_cobra(self):
        self.encender("pagos")
        ana = self.dentro()
        self.pedir(ana)
        solicitud = Solicitud.objects.get()
        self.emitir(solicitud)
        sec = self.cliente(self.sec)
        concepto = Concepto.objects.create(
            clave=1, nombre=self.tipo.nombre, precio=80, se_entrega=True
        )
        viejo = Documento.objects.get()
        ficha = sec.post(
            "/api/pagos/fichas/",
            {
                "tipo": "alumno", "matricula": "25059812", "documento": viejo.codigo,
                "renglones": [{"concepto": concepto.pk}],
            },
            format="json",
        ).data  # fmt: skip
        ruta = f"/api/pagos/fichas/{ficha['id']}/"
        hoy = str(timezone.localdate())
        datos = {"clave": "R-1", "fecha": hoy, "monto": "80.00"}
        self.cliente(self.admin).post(f"{ruta}confirmar/", datos, format="json")

        def listo():
            """Lo pedido, y la lista de lo que falta entregar."""
            faltan = sec.get("/api/pagos/fichas/?estado=por_entregar").data["count"]
            return ana.get(PORTAL).data["solicitudes"][0]["situacion"], faltan

        self.assertEqual(listo(), ("lista", 0))
        Documento.objects.update(cancelado=True)
        self.assertEqual(listo(), ("pedida", 1))
        captura = sec.get(f"{RUTA}{solicitud.pk}/captura/").data
        self.assertEqual(captura["recibo"], ficha["referencia"])
        # desde Solicitudes, con lo que ya viene puesto
        pago = {k: captura[k] for k in ("estado_pago", "recibo")}
        self.assertEqual(self.emitir(solicitud, **pago).status_code, 201)
        self.assertEqual(listo(), ("lista", 0))
        # y desde Pagos: su solicitud tampoco se queda pendiente
        Documento.objects.update(cancelado=True)
        self.assertEqual(listo(), ("pedida", 1))
        captura = sec.get(f"{ruta}captura/").data
        campos = {"semestre": "3", "motivo": "Beca"}
        r = sec.post("/api/documentos/", {**captura, "campos": campos}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(listo(), ("lista", 0))

    def test_solo_se_ofrece_lo_que_esta_en_linea_y_le_corresponde(self):
        CargaPadron.objects.create(usuario=self.admin)
        egresados = TipoDocumento.objects.create(
            nombre="Para egresados", en_linea=True, acepta_planes_inactivos=True
        )
        TipoDocumento.objects.create(nombre="No en línea")
        TipoDocumento.objects.create(nombre="Apagado", en_linea=True, activo=False)
        TipoDocumento.objects.create(
            nombre="De empleados", en_linea=True, para_empleados=True
        )
        ana = self.dentro()

        def ofrecidos():
            return [t["id"] for t in ana.get(PORTAL).data["tipos"]]

        self.assertEqual(ofrecidos(), [self.tipo.pk])
        r = self.mandar(ana, "pedir", tipo=egresados.pk)
        self.assertEqual((r.status_code, list(r.data)), (400, ["tipo"]))
        Alumno.objects.filter(pk=self.ana.pk).update(estado="egresado")
        self.assertEqual(ofrecidos(), [egresados.pk])
        Alumno.objects.filter(pk=self.ana.pk).update(estado="baja")
        self.assertEqual(ofrecidos(), [])

    def test_la_de_no_adeudo_se_ofrece_a_egresados_y_la_parcial_a_bajas(self):
        CargaPadron.objects.create(usuario=self.admin)
        no_adeudo = TipoDocumento.objects.create(
            nombre="No adeudo", en_linea=True, sin_adeudos=True,
            acepta_planes_inactivos=True,
        )  # fmt: skip
        parcial = TipoDocumento.objects.create(
            nombre="Parcial", en_linea=True, para_bajas=True
        )
        for clave, tipo in (("semestre", T.SEMESTRE), ("ultima", T.CICLO)):
            CampoTipo.objects.create(
                tipo_documento=parcial, clave=clave, etiqueta=clave, tipo=tipo
            )
        ana = self.dentro()

        def ofrecidos(estado):
            Alumno.objects.filter(pk=self.ana.pk).update(estado=estado)
            return [t["id"] for t in ana.get(PORTAL).data["tipos"]]

        self.assertEqual(ofrecidos("activo"), [self.tipo.pk])
        self.assertEqual(ofrecidos("baja"), [parcial.pk])
        # el semestre lo sabe el padrón; solo dice cuándo se inscribió por última vez
        campos = {"ultima": "2026-1"}
        r = self.mandar(ana, "pedir", tipo=parcial.pk, campos=campos)
        self.assertEqual(r.status_code, 200, r.data)

        self.assertEqual(ofrecidos("egresado"), [no_adeudo.pk])
        quinta = Concepto.objects.create(clave=1, nombre="Quinta", precio=900)
        debe = Adeudo.objects.create(
            alumno=self.ana, concepto=quinta, semestre="2026-1", monto=900
        )
        r = self.mandar(ana, "pedir", tipo=no_adeudo.pk)
        self.assertEqual((r.status_code, list(r.data)), (400, ["tipo"]))
        self.assertIn("Debes Quinta, enero – junio 2026", str(r.data))
        debe.delete()
        r = self.mandar(ana, "pedir", tipo=no_adeudo.pk)
        self.assertEqual(r.status_code, 200, r.data)

    def test_descarga_su_estado_de_cuenta(self):
        ruta = f"{PORTAL}cuenta/"
        self.assertEqual(self.navegador().get(ruta).status_code, 401)
        ana = self.dentro()
        self.assertEqual(ana.get(ruta).status_code, 404)  # Pagos está apagado
        self.assertFalse(ana.get(PORTAL).data["estado_de_cuenta"])
        self.encender("pagos")
        self.assertTrue(ana.get(PORTAL).data["estado_de_cuenta"])
        r = ana.get(ruta)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertIn("25059812", r["Content-Disposition"])

    def test_cada_perfil_ve_solo_sus_servicios(self):
        for clave, (nombre, cambios) in enumerate(
            [
                ("De alumnos", {}),
                ("De fuera", {"para": ["exalumno", "externo"]}),
                ("De egresados", {"para": ["exalumno"]}),
                ("Sin anunciar", {"en_linea": False, "para": ["alumno", "externo"]}),
                ("Apagado", {"activo": False, "para": ["alumno", "externo"]}),
            ],
            start=1,
        ):
            datos = {"en_linea": True, **cambios}
            Concepto.objects.create(clave=clave, nombre=nombre, precio=80, **datos)
        ana, nadie = self.dentro(), APIClient()

        def suyos():
            return [s["nombre"] for s in ana.get(PORTAL).data["servicios"]]

        def publicos():
            datos = nadie.get(f"{PORTAL}servicios/").data["servicios"]
            return {p: [s["nombre"] for s in lista] for p, lista in datos.items()}

        self.assertEqual((suyos(), publicos()), ([], {"externo": [], "exalumno": []}))
        self.encender("pagos")
        self.assertEqual(suyos(), ["De alumnos"])
        self.assertEqual(
            publicos(),
            {"externo": ["De fuera"], "exalumno": ["De egresados", "De fuera"]},
        )
        # Al egresar o causar baja conserva su cuenta, pero ya no como alumno.
        for estado in ("egresado", "baja"):
            Alumno.objects.filter(pk=self.ana.pk).update(estado=estado)
            self.assertEqual(suyos(), ["De egresados", "De fuera"])
            self.assertEqual(ana.get(PORTAL).data["alumno"]["estado"], estado)
            datos = {"matricula": self.ana.matricula, "contrasena": CLAVE}
            r = self.mandar(self.navegador(), "entrar", **datos)
            self.assertEqual(r.status_code, 200, r.data)
        self.encender(activo=False)
        self.assertEqual(nadie.get(f"{PORTAL}servicios/").status_code, 404)

    def test_la_atiende_solo_quien_puede_hacer_ese_documento(self):
        self.pedir(self.dentro())
        solicitud = Solicitud.objects.get()
        otra = User.objects.create_user("otra", password="x")
        permisos = Permisos.objects.create(usuario=otra, usa_solicitudes=True)
        cliente = self.cliente(otra)
        self.assertEqual(cliente.get(RUTA).data["count"], 0)
        ruta = f"{RUTA}{solicitud.pk}/"
        self.assertEqual(cliente.get(f"{ruta}captura/").status_code, 404)
        # puede ese documento, pero no entra a Trámites
        permisos.documentos.add(self.tipo)
        self.assertEqual(self.emitir(solicitud, otra).status_code, 403)
        Permisos.objects.filter(pk=self.permisos.pk).update(usa_solicitudes=False)
        self.assertEqual(self.cliente(self.sec).get(RUTA).status_code, 403)

    def test_no_se_le_hace_a_otro_ni_otro_documento(self):
        self.pedir(self.dentro())
        solicitud = Solicitud.objects.get()
        otro = TipoDocumento.objects.create(nombre="Otro", cuerpo="{nombre}")
        self.permisos.documentos.add(otro)
        luis = {
            "matricula": "25059813",
            "nombre": "LUIS MORA",
            "carrera": "CARRERA INVENTADA",
            "plan": "P1",
        }
        for cambios in ({"alumno": luis}, {"tipo": otro.pk, "campos": {}}):
            r = self.emitir(solicitud, **cambios)
            self.assertEqual((r.status_code, list(r.data)), (400, ["general"]))
        self.assertEqual(Documento.objects.count(), 0)  # no queda ninguno a medias
