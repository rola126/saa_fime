from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo, Evento
from constancias.models import (
    Alumno,
    ArchivoPdf,
    Documento,
    Permisos,
    TipoDocumento,
    nuevo_codigo,
)
from constancias.tests.test_foto import data_url, imagen
from pagos.ficha import clabe_valida, generar_ficha
from pagos.models import (
    Concepto,
    Deposito,
    Ficha,
    FotoTicket,
    Pago,
    ReciboOficial,
    Tercero,
)
from pagos.referencia import generar
from pagos.services import vencimiento

RUTA = "/api/pagos/fichas/"
# Inventada, con su dígito de control correcto.
CUENTA = {
    "beneficiario": "FACULTAD FICTICIA",
    "numero": "0000000000",
    "clabe": "072000000000000009",
}

SEPARADOS = ("conciliado", "validado")
# como lo manda el alumno
SPEI = {"forma": "spei", "folio": "MBAN 01", "fecha": "2026-12-20"}


class ReferenciaTest(SimpleTestCase):
    def test_ejemplo_acordado(self):
        self.assertEqual(generar(2027, 5, "25059812", 1), "270525059812015")
        self.assertEqual(generar(2027, 5, "123456", 1)[4:12], "00123456")

    def test_rechaza_lo_que_no_cabe_sin_recortar(self):
        for datos in (
            (27, 5, "25059812", 1),
            (2027, 0, "25059812", 1),
            (2027, 100, "25059812", 1),
            (2027, 5, "250598123", 1),
            (2027, 5, "2505981A", 1),
            (2027, 5, "٢٥٠٥٩٨١٢", 1),
            (2027, 5, "25059812", 100),
        ):
            with self.subTest(datos), self.assertRaises(ValueError):
                generar(*datos)

    def test_la_clabe_se_revisa_con_su_digito_de_control(self):
        self.assertTrue(clabe_valida(CUENTA["clabe"]))
        self.assertFalse(clabe_valida("072000000000000008"))
        self.assertFalse(clabe_valida("07200000000000009"))

    def test_plazo_de_72_horas_o_5_dias_habiles(self):
        jueves = timezone.make_aware(datetime(2026, 12, 3, 10))
        self.assertEqual(vencimiento(jueves, False), jueves + timedelta(hours=72))
        limite = timezone.localtime(vencimiento(jueves, True))
        self.assertEqual((limite.date(), limite.hour), (date(2026, 12, 10), 23))


@override_settings(CUENTA=CUENTA)
class BaseDePagos(TestCase):
    """Personas, alumnos y lo que se hace con una ficha."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec = User.objects.create_user("sec", password="x")
        cls.caja = User.objects.create_user("caja", password="x")
        Permisos.objects.create(usuario=cls.sec, usa_pagos=True)
        Permisos.objects.create(usuario=cls.caja, usa_pagos=True, confirma_pagos=True)
        cls.conta = User.objects.create_user("conta", password="x")
        Permisos.objects.create(usuario=cls.conta, usa_pagos=True, concilia_pagos=True)
        cls.alumno = Alumno.objects.create(matricula="25059812", nombre="Ana Peña Ruiz")
        cls.otro = Alumno.objects.create(matricula="25059813", nombre="Luis Mora")
        cls.concepto = Concepto.objects.create(
            clave=5, nombre="Constancia", precio=Decimal("80.00")
        )
        cls.curso = Concepto.objects.create(
            clave=8,
            nombre="Curso de soldadura",
            precio=Decimal("500.00"),
            para=["exalumno", "externo"],
        )

    def cliente(self, usuario):
        """Con sesión de verdad: ``force_authenticate`` se salta el candado."""
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def setUp(self):
        cache.clear()  # los límites de intentos se cuentan ahí
        self.encender()

    def encender(self, activo=True):
        r = self.cliente(self.admin).patch(
            "/api/gestion/modulos/pagos/", {"activo": activo}, format="json"
        )
        self.assertEqual(r.status_code, 200)

    def pedir(self, matricula="25059812", concepto=None, usuario=None, **extra):
        datos = {
            "tipo": "alumno",
            "matricula": matricula,
            "renglones": [{"concepto": (concepto or self.concepto).pk}],
            **extra,
        }
        return self.cliente(usuario or self.sec).post(RUTA, datos, format="json")

    def ficha(self, **extra):
        r = self.pedir(**extra)
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def confirmar(self, ficha, usuario=None, **extra):
        datos = {
            "clave": "R-1",
            "fecha": timezone.localdate().isoformat(),
            "monto": "80.00",
            **extra,
        }
        ruta = f"{RUTA}{ficha['id']}/confirmar/"
        return self.cliente(usuario or self.caja).post(ruta, datos, format="json")

    def anular(self, ficha, pago, usuario=None):
        return self.cliente(usuario or self.caja).post(
            f"{RUTA}{ficha['id']}/anular/",
            {"pago": pago, "motivo": "Era de otra persona"},
            format="json",
        )

    def buscar(self, **filtros):
        r = self.cliente(self.sec).get(RUTA, filtros)
        return [f["referencia"] for f in r.data["results"]]


class PagosTest(BaseDePagos):
    # --- quién puede --------------------------------------------------------
    def test_apagado_o_sin_permiso_no_se_entra(self):
        nadie = User.objects.create_user("nadie", password="x")
        self.assertEqual(APIClient().get(RUTA).status_code, 401)
        self.assertEqual(self.cliente(nadie).get(RUTA).status_code, 403)
        self.encender(False)
        self.assertEqual(self.cliente(self.admin).get(RUTA).status_code, 403)

    def test_quien_hace_fichas_no_confirma_ni_mueve_precios(self):
        ficha = self.ficha()
        self.assertEqual(self.confirmar(ficha, usuario=self.sec).status_code, 403)
        self.assertEqual(self.confirmar(ficha).status_code, 200)
        pago = Pago.objects.get().pk
        self.assertEqual(self.anular(ficha, pago, self.sec).status_code, 403)
        ruta = "/api/pagos/conceptos/"
        nuevo = {"clave": 6, "nombre": "Credencial", "precio": "50"}
        for usuario, codigo in ((self.sec, 403), (self.caja, 403), (self.admin, 201)):
            cliente = self.cliente(usuario)
            self.assertEqual(cliente.get(ruta).status_code, 200)
            r = cliente.post(ruta, nuevo, format="json")
            self.assertEqual(r.status_code, codigo)
            r = cliente.patch(
                f"{ruta}{self.concepto.pk}/", {"precio": "90"}, format="json"
            )
            self.assertEqual(r.status_code, 403 if codigo == 403 else 200)

    def test_el_secretario_administrativo_pone_los_precios_con_su_permiso(self):
        Permisos.objects.filter(usuario=self.sec).update(pone_precios=True)
        EstadoModulo.objects.update_or_create(
            clave="compras", defaults={"activo": True}
        )
        Permisos.objects.filter(usuario=self.sec).update(usa_compras=True)
        cliente, ruta = self.cliente(self.sec), "/api/pagos/conceptos/"
        nuevo = {"clave": 6, "nombre": "Baja", "precio": "50", "en_cuenta": True}
        self.assertEqual(cliente.post(ruta, nuevo, format="json").status_code, 201)
        suya = f"{ruta}{self.concepto.pk}/"
        r = cliente.patch(suya, {"precio": "90"}, format="json")
        self.assertEqual((r.status_code, r.data["precio"]), (200, "90.00"))
        evento = Evento.objects.first()
        self.assertEqual(
            (evento.usuario, evento.accion, evento.objeto, evento.detalle),
            ("sec", "Cambió un concepto de pago", "Constancia", "precio: 90"),
        )
        # pero no por eso valida pagos, ni toca lo que se compra
        ficha = self.ficha()
        self.assertEqual(self.confirmar(ficha, usuario=self.sec).status_code, 403)
        producto = f"/api/compras/productos/{self.concepto.pk}/"
        self.assertEqual(
            cliente.patch(producto, {"precio": "1"}, format="json").status_code, 403
        )

    def test_la_clave_de_un_concepto_es_unica_y_no_se_cambia(self):
        cliente, ruta = self.cliente(self.admin), "/api/pagos/conceptos/"
        for clave in (0, 5, 100):
            r = cliente.post(
                ruta, {"clave": clave, "nombre": "X", "precio": "1"}, format="json"
            )
            self.assertEqual(list(r.data), ["clave"], clave)
        r = cliente.patch(f"{ruta}{self.concepto.pk}/", {"clave": 7}, format="json")
        self.assertEqual(r.status_code, 400)

    # --- hacer la ficha -----------------------------------------------------
    def test_nace_por_pagar_con_su_referencia_y_el_precio_de_hoy(self):
        ficha = self.ficha()
        anio = timezone.localdate().year
        self.assertEqual(ficha["referencia"], generar(anio, 5, "25059812", 1))
        self.assertEqual(
            (ficha["situacion"], ficha["monto"], ficha["creada_por"], ficha["pagos"]),
            ("por_pagar", "80.00", "sec", []),
        )
        Concepto.objects.update(precio=Decimal("95"))
        self.assertEqual(Ficha.objects.get().monto, Decimal("80"))
        self.assertEqual(self.ficha()["monto"], "95.00")

    def test_maximo_dos_por_pagar_y_ninguna_referencia_se_repite(self):
        primera, segunda = self.ficha(), self.ficha()
        r = self.pedir()
        self.assertEqual(r.status_code, 400)
        self.assertIn("2 fichas de Constancia", str(r.data["renglones"]))
        self.ficha(matricula="25059813")  # el tope es de cada alumno
        self.confirmar(primera)  # la pagada ya no cuenta
        tercera = self.ficha()
        Ficha.objects.update(vence=timezone.now())  # ni las vencidas
        cuarta = self.ficha()
        consecutivos = [
            f["referencia"][12:14] for f in (primera, segunda, tercera, cuarta)
        ]
        self.assertEqual(consecutivos, ["01", "02", "03", "04"])

    def test_avisa_si_no_se_puede_hacer(self):
        Alumno.objects.create(matricula="250598123", nombre="Larga")
        for matricula, dice in (("999", "ningún alumno"), ("250598123", "8 números")):
            r = self.pedir(matricula=matricula)
            self.assertEqual(r.status_code, 400)
            self.assertIn(dice, str(r.data["matricula"]))
        Concepto.objects.update(activo=False)
        self.assertIn("ya no se cobra", str(self.pedir().data["renglones"]))

    def test_dice_de_quien_es_la_matricula(self):
        cliente = self.cliente(self.sec)
        r = cliente.get("/api/pagos/alumnos/25059812/")
        self.assertEqual(
            r.data,
            {"matricula": "25059812", "nombre": "Ana Peña Ruiz", "tipo": "alumno"},
        )
        self.assertEqual(cliente.get("/api/pagos/alumnos/1/").status_code, 404)

    # --- transferencias: el alumno solo avisa -------------------------------
    def avisar(self, ficha, avisada=True, usuario=None, **extra):
        ruta = f"{RUTA}{ficha['id']}/avisar/"
        datos = {"avisada": avisada, **extra}
        return self.cliente(usuario or self.sec).post(ruta, datos, format="json")

    def test_el_aviso_la_deja_por_rastrear_aunque_venza_y_no_la_paga(self):
        ficha, otra = self.ficha(), self.ficha(matricula="25059813")
        r = self.avisar(ficha)
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "por_rastrear"))
        self.assertEqual(Pago.objects.count(), 0)
        ruta = f"{RUTA}{ficha['id']}/pdf/"  # que no la pague otra vez
        self.assertEqual(self.cliente(self.sec).get(ruta).status_code, 409)
        self.assertEqual(self.buscar(estado="por_pagar"), [otra["referencia"]])
        Ficha.objects.update(vence=timezone.now())
        self.assertEqual(self.buscar(estado="por_rastrear"), [ficha["referencia"]])
        self.assertEqual(self.buscar(estado="vencida"), [otra["referencia"]])
        # sin ticket: basta la clave de rastreo
        r = self.confirmar(ficha, clave="MBAN01002612260001")
        self.assertEqual(r.data["situacion"], "pagada")
        self.assertEqual(self.buscar(estado="por_rastrear"), [])
        self.assertEqual(self.avisar(ficha, False).status_code, 400)

    def test_el_aviso_se_puede_quitar_y_queda_en_la_bitacora(self):
        ficha = self.ficha()
        # en ventanilla la clave es opcional: hay una persona que lo atiende
        self.assertEqual(self.avisar(ficha, folio="<b>").status_code, 400)
        r = self.avisar(ficha, folio="mban 02")
        self.assertEqual(r.data["folio_ticket"], "MBAN02")
        r = self.avisar(ficha, False)
        self.assertEqual(
            (r.data["situacion"], r.data["folio_ticket"]), ("por_pagar", "")
        )
        eventos = Evento.objects.filter(accion="Anotó el aviso de una transferencia")
        self.assertEqual(
            {(e.usuario, e.objeto) for e in eventos}, {("sec", ficha["referencia"])}
        )
        self.assertEqual(eventos.count(), 2)

    # --- la foto del ticket -------------------------------------------------
    def subir(self, ficha, contenido=None, usuario=None):
        datos = {"foto": data_url(contenido or imagen(tam=(900, 2400)))}
        ruta = f"{RUTA}{ficha['id']}/fotos/"
        return self.cliente(usuario or self.sec).post(ruta, datos, format="json")

    def test_la_foto_se_guarda_completa_y_queda_por_rastrear(self):
        ficha = self.ficha()
        r = self.subir(ficha)
        self.assertEqual((r.status_code, r.data["situacion"]), (201, "por_rastrear"))
        ruta = f"{RUTA}{ficha['id']}/fotos/{r.data['fotos'][0]}/"
        r = self.cliente(self.caja).get(ruta)
        self.assertEqual(r["Content-Type"], "image/jpeg")
        self.assertIn("no-store", r["Cache-Control"])
        # sin recortar: el folio puede estar en la orilla
        self.assertEqual(Image.open(BytesIO(r.content)).size, (600, 1600))
        self.assertEqual(APIClient().get(ruta).status_code, 401)
        ajena = f"{RUTA}{self.ficha(matricula='25059813')['id']}/fotos/"
        ajena += f"{FotoTicket.objects.get().pk}/"
        self.assertEqual(self.cliente(self.caja).get(ajena).status_code, 404)

    def test_solo_acepta_imagenes_y_hasta_cuatro(self):
        ficha = self.ficha()
        r = self.subir(ficha, b"%PDF-1.4 no es una foto")
        self.assertEqual((r.status_code, list(r.data)), (400, ["foto"]))
        for _ in range(4):
            self.assertEqual(self.subir(ficha).status_code, 201)
        self.assertIn("4 fotos", str(self.subir(ficha).data["foto"]))

    def test_la_foto_se_quita_solo_antes_de_confirmar_el_pago(self):
        ficha = self.ficha()
        for _ in range(2):
            fotos = self.subir(ficha).data["fotos"]
        rutas = [f"{RUTA}{ficha['id']}/fotos/{foto}/" for foto in fotos]
        cliente = self.cliente(self.sec)
        self.assertEqual(cliente.delete(rutas[0]).data["fotos"], fotos[1:])
        self.confirmar(ficha)
        self.assertEqual(cliente.delete(rutas[1]).status_code, 400)
        self.assertEqual(self.subir(ficha).data["situacion"], "pagada")

    def test_la_bitacora_dice_quien_la_subio_sin_guardar_la_imagen(self):
        ficha = self.ficha()
        self.subir(ficha)
        evento = Evento.objects.get(accion="Subió la foto de un ticket")
        self.assertEqual(
            (evento.usuario, evento.objeto, evento.detalle),
            ("sec", ficha["referencia"], "foto: (cambiada)"),
        )

    # --- el alumno avisa, sin cuenta ----------------------------------------
    def como_alumno(self, ficha, **datos):
        ruta = f"/api/pagos/avisos/{Ficha.objects.get(pk=ficha['id']).codigo}/"
        if not datos:
            return APIClient().get(ruta)
        return APIClient().post(ruta, datos, format="json")

    def test_el_alumno_avisa_que_fue_por_spei_y_ve_en_que_va(self):
        ficha = self.ficha()
        r = self.como_alumno(ficha)
        self.assertEqual(
            (r.data["concepto"], r.data["monto"], r.data["situacion"]),
            ("Constancia", "80.00", "por_pagar"),
        )
        self.assertNotIn("alumno", r.data)  # nada de su persona
        r = self.como_alumno(ficha, forma="spei")
        self.assertEqual((r.status_code, list(r.data)), (400, ["folio", "fecha"]))
        r = self.como_alumno(ficha, **{**SPEI, "fecha": "2999-01-01"})
        self.assertEqual((r.status_code, list(r.data)), (400, ["fecha"]))
        r = self.como_alumno(ficha, **SPEI)
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "por_rastrear"))
        self.assertEqual(self.buscar(q="mban01"), [ficha["referencia"]])
        self.assertEqual(Pago.objects.count(), 0)
        self.assertEqual(self.como_alumno(ficha, **SPEI).status_code, 400)
        evento = Evento.objects.get(accion="Avisó que ya pagó")
        self.assertEqual(
            (evento.usuario, evento.objeto, evento.detalle),
            ("alumno 25059812", ficha["referencia"], "por SPEI MBAN01"),
        )
        self.confirmar(ficha)
        self.assertEqual(self.como_alumno(ficha).data["situacion"], "pagada")
        self.assertEqual(self.como_alumno(ficha, **SPEI).status_code, 400)

    def test_el_alumno_sube_su_ticket_con_su_folio(self):
        ficha, cara = self.ficha(), data_url(imagen())
        dia = SPEI["fecha"]
        for datos, falta in (
            ({}, ["folio"]),
            ({"folio": "T 1"}, ["fotos"]),
            ({"fotos": [cara]}, ["folio"]),
            ({"folio": "<b>", "fotos": [cara]}, ["folio"]),
            ({"folio": "T 1", "fotos": [cara] * 3}, ["fotos"]),
            ({"folio": "T 1", "fotos": [data_url(b"no es foto")]}, ["fotos"]),
        ):
            r = self.como_alumno(ficha, forma="ticket", fecha=dia, **datos)
            self.assertEqual((r.status_code, sorted(r.data)), (400, falta), datos)
        self.assertEqual(FotoTicket.objects.count(), 0)
        ticket = {"forma": "ticket", "folio": "t 45", "fecha": dia}
        r = self.como_alumno(ficha, **ticket, fotos=[cara, cara])
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "por_rastrear"))
        ruta = f"{RUTA}{ficha['id']}/"
        r = self.cliente(self.caja).get(ruta)
        self.assertEqual((r.data["folio_ticket"], len(r.data["fotos"])), ("T45", 2))
        self.assertEqual(r.data["fecha_ticket"], dia)
        self.assertEqual(self.buscar(q="T45"), [ficha["referencia"]])
        self.avisar(ficha, False)  # si se equivocó, puede avisar de nuevo
        self.assertEqual(self.como_alumno(ficha, **SPEI).status_code, 200)

    def rechazar(self, ficha, motivo="La foto no se lee.", usuario=None):
        ruta = f"{RUTA}{ficha['id']}/rechazar/"
        datos = {"motivo": motivo}
        return self.cliente(usuario or self.caja).post(ruta, datos, format="json")

    def test_al_rechazar_el_alumno_lee_por_que_y_puede_avisar_otra_vez(self):
        ficha, cara = self.ficha(), data_url(imagen())
        self.assertEqual(self.rechazar(ficha).status_code, 400)  # no ha avisado
        ticket = {**SPEI, "forma": "ticket", "folio": "T1", "fotos": [cara, cara]}
        self.como_alumno(ficha, **ticket)
        self.assertEqual(self.rechazar(ficha, usuario=self.sec).status_code, 403)
        self.assertEqual(list(self.rechazar(ficha, motivo=" ").data), ["motivo"])
        r = self.rechazar(ficha)
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "por_pagar"))
        r = self.como_alumno(ficha)
        self.assertEqual(
            (r.data["rechazo"], r.data["avisada"]), ("La foto no se lee.", None)
        )
        evento = Evento.objects.get(accion="Rechazó el aviso de un pago")
        self.assertEqual(evento.detalle, "motivo: La foto no se lee.")
        for _ in range(3):  # las fotos nuevas reemplazan a las rechazadas
            r = self.como_alumno(ficha, **ticket)
            self.assertEqual((r.status_code, r.data["rechazo"]), (200, ""))
            self.assertEqual(FotoTicket.objects.count(), 2)
            self.rechazar(ficha)
        self.como_alumno(ficha, **SPEI)
        self.assertEqual(FotoTicket.objects.count(), 0)
        self.confirmar(ficha)
        self.assertEqual(self.rechazar(ficha).status_code, 400)

    def test_sin_el_codigo_o_con_el_modulo_apagado_no_hay_nada(self):
        ficha = self.ficha()
        for codigo in (ficha["referencia"], "ABCDEFGHJKMN"):
            r = APIClient().get(f"/api/pagos/avisos/{codigo}/")
            self.assertEqual(r.status_code, 404)
        self.encender(False)
        self.assertEqual(self.como_alumno(ficha).status_code, 404)
        self.assertEqual(self.como_alumno(ficha, **SPEI).status_code, 404)

    # --- el documento que se libera con el pago -----------------------------
    def documento(self, alumno=None, usuario=None, **extra):
        tipo, _ = TipoDocumento.objects.get_or_create(
            nombre="Constancia", defaults={"cuerpo": "{nombre}"}
        )
        hecho = Documento.objects.create(
            tipo=tipo,
            alumno=alumno or self.alumno,
            emitido_por=usuario or self.sec,
            codigo=nuevo_codigo(),
            **extra,
        )
        ArchivoPdf.objects.create(documento=hecho, contenido=b"%PDF-1.4 el emitido")
        return hecho

    def enlazar(self, ficha, documento, usuario=None):
        datos = {"documento": documento and documento.codigo}
        ruta = f"{RUTA}{ficha['id']}/documento/"
        return self.cliente(usuario or self.sec).post(ruta, datos, format="json")

    def descargar(self, ficha):
        codigo = Ficha.objects.get(pk=ficha["id"]).codigo
        return APIClient().get(f"/api/pagos/avisos/{codigo}/documento/")

    def test_al_confirmar_el_pago_se_libera_y_el_alumno_lo_descarga(self):
        ficha, hecho = self.ficha(), self.documento()
        self.assertIsNone(self.como_alumno(ficha).data["documento"])
        self.assertEqual(self.descargar(ficha).status_code, 409)
        r = self.enlazar(ficha, hecho)
        self.assertEqual(
            (r.status_code, r.data["documento"]["nombre"]), (200, "Constancia")
        )
        espera = {"nombre": "Constancia", "listo": False}
        self.assertEqual(self.como_alumno(ficha).data["documento"], espera)
        self.como_alumno(ficha, **SPEI)  # avisar no basta
        self.assertEqual(self.descargar(ficha).status_code, 409)

        pago = self.confirmar(ficha).data["pagos"][0]["id"]
        hecho.refresh_from_db()
        self.assertEqual(
            (hecho.estado_pago, hecho.recibo), ("pagado", ficha["referencia"])
        )
        self.assertTrue(self.como_alumno(ficha).data["documento"]["listo"])
        r = self.descargar(ficha)
        self.assertEqual((r.status_code, r.content), (200, b"%PDF-1.4 el emitido"))
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertIn("no-store", r["Cache-Control"])
        evento = Evento.objects.get(accion="Descargó su documento")
        self.assertEqual(evento.usuario, "alumno 25059812")
        self.assertEqual(self.enlazar(ficha, None).status_code, 400)

        self.anular(ficha, pago)
        hecho.refresh_from_db()
        self.assertEqual((hecho.estado_pago, hecho.recibo), ("pendiente", ""))
        self.assertEqual(self.descargar(ficha).status_code, 409)

    def test_solo_se_enlaza_uno_sin_pagar_de_ese_alumno_que_uno_puede_ver(self):
        ficha, bueno = self.ficha(), self.documento()
        for malo in (
            self.documento(alumno=self.otro),
            self.documento(usuario=self.caja),  # la secretaria solo ve los suyos
            self.documento(cancelado=True),
            self.documento(estado_pago="pagado", recibo="R-9"),
        ):
            self.assertEqual(self.enlazar(ficha, malo).status_code, 404)
        ruta = f"{RUTA}{ficha['id']}/documento/"
        r = self.cliente(self.sec).get(ruta)
        self.assertEqual([d["codigo"] for d in r.data], [bueno.codigo])
        self.enlazar(ficha, bueno)
        otra = self.ficha()  # ya lo cobra una ficha vigente
        self.assertEqual(self.enlazar(otra, bueno).status_code, 404)
        Ficha.objects.filter(pk=ficha["id"]).update(vence=timezone.now())
        self.assertEqual(self.enlazar(otra, bueno).status_code, 200)
        self.assertEqual(Ficha.objects.get(documento=bueno).pk, otra["id"])
        self.assertIsNone(self.enlazar(otra, None).data["documento"])

    def test_la_ficha_se_hace_desde_su_documento_y_ya_queda_enlazada(self):
        hecho = self.documento()
        ficha = self.ficha(documento=hecho.codigo)
        self.assertEqual(ficha["documento"]["codigo"], hecho.codigo)
        self.ficha(matricula="25059813")  # esa no sale al preguntar por el documento
        self.assertEqual(self.buscar(documento=hecho.codigo), [ficha["referencia"]])
        # ya la cobra una vigente, o es de otro alumno: no se hace ninguna ficha
        for malo in (hecho, self.documento(alumno=self.otro)):
            r = self.pedir(documento=malo.codigo)
            self.assertEqual((r.status_code, list(r.data)), (400, ["detail"]))
        self.assertEqual(Ficha.objects.count(), 2)

    def test_si_ya_estaba_pagada_se_libera_al_enlazarlo_y_uno_cancelado_se_cambia(self):
        ficha, malo, bueno = self.ficha(), self.documento(), self.documento()
        self.confirmar(ficha)
        self.enlazar(ficha, malo)
        self.assertEqual(self.descargar(ficha).status_code, 200)
        Documento.objects.filter(pk=malo.pk).update(cancelado=True)
        self.assertEqual(self.descargar(ficha).status_code, 409)
        self.assertIsNone(self.como_alumno(ficha).data["documento"])
        self.assertEqual(self.enlazar(ficha, bueno).status_code, 200)
        self.assertEqual(self.descargar(ficha).status_code, 200)

    # --- confirmar ----------------------------------------------------------
    def test_si_cuadra_queda_pagada_una_sola_vez_y_dice_quien(self):
        ficha = self.ficha()
        r = self.confirmar(ficha, motivo="sobra")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "pagada"))
        pago = r.data["pagos"][0]
        self.assertEqual(
            (pago["confirmado_por"], pago["clave"], pago["motivo"]), ("caja", "R-1", "")
        )
        r = self.confirmar(ficha, clave="R-2")
        self.assertIn("ya estaba pagada", str(r.data["detail"]))
        evento = Evento.objects.get(accion="Validó un pago")
        self.assertEqual((evento.usuario, evento.objeto), ("caja", ficha["referencia"]))

    def varios(self, *pagos, usuario=None):
        ruta, hoy = f"{RUTA}varios/", timezone.localdate().isoformat()
        pagos = [{"ficha": f["id"], "clave": c, "fecha": hoy} for f, c in pagos]
        cliente = self.cliente(usuario or self.caja)
        return cliente.post(ruta, {"pagos": pagos}, format="json")

    def test_varios_se_validan_juntos_y_el_que_no_cuadra_no_detiene_a_los_demas(self):
        una, otra = self.ficha(), self.ficha(matricula="25059813")
        tarde, rara = self.ficha(), self.ficha(matricula="25059813")
        Ficha.objects.filter(pk=tarde["id"]).update(
            vence=timezone.now() - timedelta(days=2)
        )
        lote = [(una, "T 1"), (otra, "t1"), (tarde, "T2"), (rara, "<b>")]
        self.assertEqual(self.varios(*lote, usuario=self.sec).status_code, 403)
        r = self.varios(*lote)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["validadas"], [una["id"]])
        campos = {ficha: list(error) for ficha, error in r.data["errores"].items()}
        self.assertEqual(
            campos,
            {
                str(otra["id"]): ["clave"],  # ese depósito ya se usó
                str(tarde["id"]): ["motivo"],
                str(rara["id"]): ["clave"],
            },
        )
        pago = Pago.objects.get()
        self.assertEqual(
            (pago.ficha_id, pago.clave, pago.monto, pago.confirmado_por),
            (una["id"], "T1", 80, self.caja),
        )
        evento = Evento.objects.get(accion="Validó un pago")
        self.assertEqual(evento.objeto, una["referencia"])
        self.assertIn("clave: T1", evento.detalle)
        self.assertEqual(self.varios().status_code, 400)
        r = self.varios((una, "T9"))
        self.assertIn("ya estaba pagada", str(r.data["errores"]))

    def test_por_validar_sale_primero_quien_aviso_primero(self):
        fichas = [self.ficha(), self.ficha(matricula="25059813")]
        for ficha in reversed(fichas):
            self.como_alumno(ficha, **SPEI)
        self.assertEqual(
            self.buscar(estado="por_rastrear"),
            [f["referencia"] for f in reversed(fichas)],
        )

    def test_un_deposito_no_paga_dos_fichas(self):
        self.confirmar(self.ficha(), clave="Rastreo 12")
        ficha = self.ficha(matricula="25059813")
        r = self.confirmar(ficha, clave=" rastreo12")  # escrito de otra forma
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya se usó", str(r.data["clave"]))
        self.assertEqual(Pago.objects.count(), 1)

    def test_la_base_tampoco_deja_pagar_dos_veces(self):
        self.confirmar(self.ficha())
        pago = Pago.objects.get()
        for cambio in ({"clave": "OTRA"}, {"ficha_id": self.ficha()["id"]}):
            pago.pk = None
            datos = {**pago.__dict__, **cambio}
            datos.pop("_state")
            with self.assertRaises(IntegrityError), transaction.atomic():
                Pago.objects.create(**datos)

    def test_si_no_cuadra_pide_por_que_se_acepta(self):
        ficha = self.ficha()
        Ficha.objects.update(vence=timezone.now() - timedelta(days=2))
        r = self.confirmar(ficha, monto="70")
        self.assertEqual(r.status_code, 400)
        for dice in ("después del vencimiento", "$80.00"):
            self.assertIn(dice, str(r.data["motivo"]))
        r = self.confirmar(ficha, monto="70", motivo="Lo autorizó la dirección")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["pagos"][0]["motivo"], "Lo autorizó la dirección")

    def test_no_acepta_datos_imposibles(self):
        ficha = self.ficha()
        manana = timezone.localdate() + timedelta(days=1)
        for campo, valor in (
            ("fecha", manana.isoformat()),
            ("monto", "0"),
            ("monto", "80.001"),
            ("clave", ""),
            ("clave", "<b>"),
        ):
            r = self.confirmar(ficha, **{campo: valor})
            self.assertEqual((r.status_code, list(r.data)), (400, [campo]), valor)

    def test_al_anular_el_deposito_queda_libre_y_el_registro_se_conserva(self):
        mala, buena = self.ficha(), self.ficha(matricula="25059813")
        self.confirmar(mala)
        pago = Pago.objects.get().pk
        r = self.anular(mala, pago)
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "por_pagar"))
        self.assertEqual(r.data["pagos"][0]["anulado_por"], "caja")
        self.assertEqual(r.data["pagos"][0]["motivo_anulacion"], "Era de otra persona")
        self.assertEqual(self.confirmar(buena).status_code, 200)
        # ni dos veces, ni la de otra ficha
        self.assertEqual(self.anular(mala, pago).status_code, 400)
        self.assertEqual(self.anular(buena, pago).status_code, 400)

    # --- buscar -------------------------------------------------------------
    def test_se_busca_por_referencia_matricula_nombre_o_deposito(self):
        ana, luis = self.ficha(), self.ficha(matricula="25059813")
        self.confirmar(luis, clave="ABC 123")
        r = ana["referencia"]
        for texto in (r, f"{r[:4]} {r[4:12]} {r[12:]}", "25059812", "pena ana"):
            self.assertEqual(self.buscar(q=texto), [r], texto)
        self.assertEqual(self.buscar(q="abc123"), [luis["referencia"]])
        self.assertEqual(self.buscar(estado="por_pagar"), [r])
        self.assertEqual(self.buscar(estado="validada"), [luis["referencia"]])
        Ficha.objects.update(vence=timezone.now())
        self.assertEqual(self.buscar(estado="vencida"), [r])
        self.assertEqual(len(self.buscar()), 2)

    # --- a quién se le cobra, y varias cosas en una ficha -------------------
    def de_fuera(self, cliente="Aceros del Norte", *renglones, **extra):
        renglones = renglones or [(self.curso, 1)]
        datos = {
            "tipo": "externo",
            "cliente": cliente,
            "renglones": [{"concepto": c.pk, "cantidad": n} for c, n in renglones],
            **extra,
        }
        return self.cliente(self.sec).post(RUTA, datos, format="json")

    def test_se_cobra_a_alguien_de_fuera_y_se_registra_una_sola_vez(self):
        r = self.de_fuera()
        self.assertEqual((r.status_code, r.data["situacion"]), (201, "por_pagar"))
        self.assertEqual(
            r.data["alumno"], {"matricula": "", "nombre": "Aceros del Norte"}
        )
        # Una empresa paga varios lugares del mismo curso, uno por uno.
        otras = [self.de_fuera("  ACEROS  del norte ").data for _ in range(2)]
        tercero = Tercero.objects.get()
        self.assertEqual({f["tercero"] for f in otras}, {tercero.pk})
        numeros = {r.data["referencia"], *(f["referencia"] for f in otras)}
        self.assertEqual(len(numeros), 3)
        self.assertEqual(r.data["referencia"][4:12], f"{tercero.pk:0>8}")
        self.assertEqual(len(self.buscar(q="aceros")), 3)

        sec = self.cliente(self.sec)
        self.assertEqual(
            sec.get("/api/pagos/terceros/", {"q": "norte"}).data,
            [{"id": tercero.pk, "nombre": "Aceros del Norte"}],
        )
        self.confirmar(r.data, monto="500")
        historial = sec.get(f"/api/pagos/terceros/{tercero.pk}/pagos/").data
        self.assertEqual((historial["total"], historial["a_mano"]), ("500.00", []))
        self.assertEqual(sec.get("/api/pagos/terceros/0/pagos/").status_code, 404)

        ficha = Ficha.objects.get(pk=otras[0]["id"])
        hoja = generar_ficha(ficha, "https://prueba.test/avisar")
        self.assertTrue(hoja.startswith(b"%PDF"))
        self.como_alumno(otras[0], **SPEI)
        evento = Evento.objects.get(accion="Avisó que ya pagó")
        self.assertEqual(evento.usuario, "externo")

    def test_quien_paga_valida_su_ficha_con_su_enlace_sin_cuenta(self):
        ficha = self.de_fuera().data
        ruta = f"/api/pagos/avisos/{ficha['codigo']}/"
        nadie = APIClient()

        def revisar(objecion):
            return nadie.post(f"{ruta}revision/", {"objecion": objecion}, format="json")

        self.assertIsNone(nadie.get(ruta).data["revisada"])
        self.assertEqual(self.buscar(estado="por_aclarar"), [])
        for mal in ({}, {"objecion": "x" * 301}):
            r = nadie.post(f"{ruta}revision/", mal, format="json")
            self.assertEqual((r.status_code, list(r.data)), (400, ["objecion"]))
        r = revisar("Son 2 lugares, no 1.")
        self.assertEqual(
            (r.status_code, r.data["objecion"]), (200, "Son 2 lugares, no 1.")
        )
        self.assertEqual(self.buscar(estado="por_aclarar"), [ficha["referencia"]])
        evento = Evento.objects.get(accion="Dijo que su ficha está mal")
        self.assertEqual(
            (evento.usuario, evento.objeto, evento.detalle),
            ("externo", ficha["referencia"], "Son 2 lugares, no 1."),
        )
        # ya aclarado, dice que está bien, baja su ficha y avisa que pagó
        self.assertEqual(revisar("").data["objecion"], "")
        self.assertEqual(self.buscar(estado="por_aclarar"), [])
        r = nadie.get(f"{ruta}ficha/")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertIn("no-store", r["Cache-Control"])
        self.como_alumno(ficha, **SPEI)
        self.assertEqual(revisar("Tarde").status_code, 400)
        self.assertEqual(nadie.get(f"{ruta}ficha/").status_code, 409)
        # el enlace no sirve de nada con el módulo apagado
        self.encender(False)
        self.assertEqual(revisar("").status_code, 404)
        self.assertEqual(nadie.get(f"{ruta}ficha/").status_code, 404)

    def test_se_distingue_a_alumnos_exalumnos_y_externos(self):
        Alumno.objects.filter(pk=self.otro.pk).update(estado="egresado")
        sec = self.cliente(self.sec)
        for matricula, tipo in (("25059812", "alumno"), ("25059813", "exalumno")):
            r = sec.get(f"/api/pagos/alumnos/{matricula}/")
            self.assertEqual(r.data["tipo"], tipo)
        alumno = self.ficha()
        curso = [{"concepto": self.curso.pk}]
        ex = self.ficha(matricula="25059813", tipo="exalumno", renglones=curso)
        # Un exalumno de hace años no está en el sistema: basta su nombre.
        viejo = self.de_fuera("Rosa Díaz", tipo="exalumno").data
        externo = self.de_fuera().data
        for tipo, fichas in (
            ("alumno", [alumno]),
            ("exalumno", [viejo, ex]),
            ("externo", [externo]),
        ):
            suyas = [f["referencia"] for f in fichas]
            self.assertEqual(self.buscar(tipo=tipo), suyas)

        for n, ficha in enumerate((alumno, ex, viejo, externo)):
            self.confirmar(ficha, clave=f"T-{n}", monto=ficha["monto"])
        corte = self.cliente(self.caja).get("/api/pagos/corte/").data
        self.assertEqual(
            [(t["nombre"], t["validado"]["total"]) for t in corte["por_tipo"]],
            [("Alumnos", "80.00"), ("Exalumnos", "1000.00"), ("Externos", "500.00")],
        )

    def test_una_constancia_no_se_le_cobra_a_quien_no_es_alumno(self):
        constancia = [(self.concepto, 1)]
        for tipo in ("exalumno", "externo"):
            r = self.de_fuera("Rosa Díaz", *constancia, tipo=tipo)
            self.assertIn(f"no se le cobra a un {tipo}", str(r.data["renglones"]))
        r = self.pedir(concepto=self.curso)
        self.assertIn("no se le cobra a un alumno", str(r.data["renglones"]))

        ruta = "/api/pagos/conceptos/"
        jefe = self.cliente(self.admin)
        nuevo = {"clave": 9, "nombre": "Renta de aula", "precio": "900"}
        r = jefe.post(ruta, nuevo, format="json")
        self.assertEqual(r.data["para"], ["alumno"])  # lo demás se marca
        renta = f"{ruta}{r.data['id']}/"
        for para, codigo in (([], 400), (["maestro"], 400), (["externo"], 200)):
            r = jefe.patch(renta, {"para": para}, format="json")
            self.assertEqual(r.status_code, codigo, para)

    def test_una_ficha_cobra_varias_cosas_con_su_cantidad(self):
        aula = Concepto.objects.create(
            clave=9, nombre="Renta de aula", precio="900.50", para=["externo"]
        )
        r = self.de_fuera("Aceros", (self.curso, 3), (aula, 1))
        self.assertEqual(
            (r.data["concepto"], r.data["monto"]),
            ("Curso de soldadura (3), Renta de aula", "2400.50"),
        )
        self.assertEqual(
            [(c["cantidad"], c["precio"], c["importe"]) for c in r.data["renglones"]],
            [(3, "500.00", "1500.00"), (1, "900.50", "900.50")],
        )
        self.assertEqual(r.data["referencia"][2:4], "08")  # la clave de lo primero
        Concepto.objects.update(precio=1)  # lo ya entregado no se mueve
        ficha = Ficha.objects.get(pk=r.data["id"])
        self.assertEqual(ficha.renglones.first().importe, 1500)
        self.assertTrue(generar_ficha(ficha, "https://p.test/avisar"))

        # Pagó 10 pesos de más: el corte por concepto suma lo que de verdad entró.
        self.confirmar(r.data, monto="2410.50", motivo="Redondeó")
        corte = self.cliente(self.caja).get("/api/pagos/corte/").data
        self.assertEqual(
            [(c["nombre"], c["validado"]["total"]) for c in corte["por_concepto"]],
            [("Curso de soldadura", "1510.00"), ("Renta de aula", "900.50")],
        )
        self.assertEqual(corte["validado"]["total"], "2410.50")

        Concepto.objects.update(precio="999999")
        for renglones, dice in (
            ([(self.curso, 1), (self.curso, 2)], "dos veces"),
            ([(self.curso, 2)], "El total pasa"),
        ):
            r = self.de_fuera("Aceros", *renglones)
            self.assertIn(dice, str(r.data["renglones"]))
        for cantidad in (0, 1000):
            r = self.de_fuera("Aceros", (self.curso, cantidad))
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.de_fuera(renglones=[]).status_code, 400)

    def test_un_alumno_va_con_matricula_y_un_externo_con_su_nombre(self):
        curso = [{"concepto": self.curso.pk}]
        for datos in (
            {"matricula": "25059812"},  # las dos
            {"cliente": "  "},
            {"cliente": "漢"},
            {"tipo": "alumno"},  # sin matrícula
            {"tipo": "maestro"},
        ):
            with self.subTest(datos):
                self.assertEqual(self.de_fuera(**datos).status_code, 400)
        r = self.pedir(tipo="externo", renglones=curso)
        self.assertEqual((r.status_code, list(r.data)), (400, ["matricula"]))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Ficha.objects.create(
                tipo="externo",
                referencia="1",
                monto=80,
                vence=timezone.now(),
                creada_por=self.sec,
            )
        # Las constancias del personal no son de un alumno: no se le entregan.
        laboral = self.documento()
        Documento.objects.filter(pk=laboral.pk).update(alumno=None)
        ficha = self.de_fuera().data
        ruta = f"{RUTA}{ficha['id']}/documento/"
        self.assertEqual(self.cliente(self.admin).get(ruta).data, [])

    # --- el recibo oficial, que se hace en el sistema de la Universidad -----
    def recibo(self, ficha, folio="UA-100", pdf=None, usuario=None):
        datos = {"folio": folio}
        if pdf:
            datos["pdf"] = SimpleUploadedFile("recibo.pdf", pdf)
        ruta = f"{RUTA}{ficha['id']}/recibo/"
        return self.cliente(usuario or self.caja).post(ruta, datos)

    def test_el_recibo_oficial_se_guarda_y_el_alumno_lo_descarga(self):
        ficha = self.ficha()
        codigo = Ficha.objects.get(pk=ficha["id"]).codigo
        publica = f"/api/pagos/avisos/{codigo}/recibo/"
        ver = f"{RUTA}{ficha['id']}/recibo/pdf/"
        sec = self.cliente(self.sec)
        self.assertEqual(self.recibo(ficha).status_code, 400)  # todavía no hay pago
        self.assertEqual(self.buscar(estado="sin_recibo"), [])
        self.confirmar(ficha)
        self.assertEqual(self.buscar(estado="sin_recibo"), [ficha["referencia"]])

        self.assertEqual(self.recibo(ficha, usuario=self.sec).status_code, 403)
        self.assertEqual(self.recibo(ficha, pdf=b"<html>").status_code, 400)
        r = self.recibo(ficha)  # el número basta; su PDF puede llegar después
        guardado = r.data["pagos"][0]["recibo"]
        self.assertEqual((guardado["folio"], guardado["con_pdf"]), ("UA-100", False))
        self.assertEqual(guardado["guardado_por"], "caja")
        self.assertEqual(self.buscar(estado="sin_recibo"), [])
        self.assertEqual(sec.get(ver).status_code, 404)
        self.assertFalse(self.como_alumno(ficha).data["recibo"])
        self.assertEqual(APIClient().get(publica).status_code, 404)

        self.recibo(ficha, pdf=b"%PDF-1.4 oficial")
        r = self.recibo(ficha, folio="UA-101")  # se corrige el número: queda su PDF
        self.assertTrue(r.data["pagos"][0]["recibo"]["con_pdf"])
        self.assertEqual(self.buscar(q="ua-101"), [ficha["referencia"]])
        self.assertEqual(sec.get(ver).content, b"%PDF-1.4 oficial")
        self.assertTrue(self.como_alumno(ficha).data["recibo"])
        r = APIClient().get(publica)
        self.assertEqual((r.status_code, r.content), (200, b"%PDF-1.4 oficial"))
        self.assertIn("no-store", r["Cache-Control"])
        evento = Evento.objects.get(accion="Descargó su recibo oficial")
        self.assertEqual(evento.objeto, ficha["referencia"])
        historial = sec.get("/api/pagos/alumnos/25059812/pagos/").data["pagos"]
        self.assertEqual(historial[0]["recibo"], "UA-101")

    def test_un_recibo_es_de_un_solo_pago_y_al_anular_ya_no_se_entrega(self):
        una, otra = self.ficha(), self.ficha(matricula="25059813")
        pago = self.confirmar(una).data["pagos"][0]["id"]
        self.confirmar(otra, clave="R-2")
        self.recibo(una, pdf=b"%PDF-1.4 oficial")
        r = self.recibo(otra, folio="ua-100")
        self.assertIn(una["referencia"], str(r.data["folio"]))

        self.anular(una, pago)
        self.assertFalse(self.como_alumno(una).data["recibo"])
        viejo = self.cliente(self.sec).get(f"{RUTA}{una['id']}/").data["pagos"][0]
        self.assertEqual(viejo["recibo"]["folio"], "UA-100")  # el registro queda
        self.assertEqual(self.recibo(otra).status_code, 200)

        r = self.cliente(self.caja).delete(f"{RUTA}{otra['id']}/recibo/")
        self.assertIsNone(r.data["pagos"][0]["recibo"])
        self.assertEqual(ReciboOficial.objects.count(), 1)

    def test_el_historial_del_alumno_trae_lo_que_pago_y_su_total(self):
        def historial(usuario=self.sec, matricula="25059812"):
            ruta = f"/api/pagos/alumnos/{matricula}/pagos/"
            return self.cliente(usuario).get(ruta)

        mios = Permisos.objects.filter(usuario=self.sec)
        mios.update(usa_tramites=True)
        r = historial()
        self.assertEqual((r.data["total"], r.data["pagos"]), ("0.00", []))
        primera, segunda = self.ficha(), self.ficha()
        entregado = self.documento()
        self.enlazar(primera, entregado)
        ayer = timezone.localdate() - timedelta(days=1)
        self.confirmar(segunda, clave="R-2")
        self.confirmar(primera, fecha=ayer.isoformat())
        ajena = self.ficha(matricula="25059813")
        self.confirmar(ajena, clave="R-3")
        a_mano = self.documento(estado_pago="pagado", recibo="CAJA-7")
        de_caja = self.documento(usuario=self.caja, estado_pago="pagado")
        self.documento(estado_pago="pagado", cancelado=True)
        self.documento()

        r = historial()
        self.assertEqual(r.data["total"], "160.00")
        self.assertEqual(
            [(p["ficha"], p["clave"]) for p in r.data["pagos"]],
            [(segunda["id"], "R-2"), (primera["id"], "R-1")],
        )
        # el que se liberó con su ficha ya está arriba: no sale dos veces
        codigos = [(d["codigo"], d["recibo"]) for d in r.data["a_mano"]]
        self.assertEqual(codigos, [(a_mano.codigo, "CAJA-7")])
        codigos = {d["codigo"] for d in historial(self.admin).data["a_mano"]}
        self.assertEqual(codigos, {a_mano.codigo, de_caja.codigo})

        self.anular(segunda, Ficha.objects.get(pk=segunda["id"]).pago.pk)
        self.assertEqual(historial().data["total"], "80.00")
        self.assertEqual(historial(matricula="1").status_code, 404)
        # sin Trámites no se ve nada de allá; sin sesión, nada
        mios.update(usa_tramites=False)
        self.assertEqual(historial().data["a_mano"], [])
        r = APIClient().get("/api/pagos/alumnos/25059812/pagos/")
        self.assertEqual(r.status_code, 401)

    def test_el_corte_suma_por_concepto_mes_y_dia_del_deposito(self):
        def corte(usuario=self.caja, **periodo):
            return self.cliente(usuario).get("/api/pagos/corte/", periodo)

        def lados(fila):
            return [(fila[x]["pagos"], fila[x]["total"]) for x in SEPARADOS]

        cero = {"pagos": 0, "total": "0.00"}
        listas = {"por_concepto": [], "por_tipo": [], "por_mes": []}
        nada = {"conciliado": cero, "validado": cero, **listas}
        self.assertEqual(corte().data, nada)
        otro = Concepto.objects.create(clave=1, nombre="Inscripción", precio="1200.50")
        for n, (concepto, monto, fecha, matricula) in enumerate(
            (
                (self.concepto, "80", "2026-10-31", "25059812"),
                (self.concepto, "80", "2026-11-01", "25059812"),
                (self.concepto, "80", "2026-11-30", "25059813"),
                (otro, "1200.50", "2026-11-30", "25059812"),
            )
        ):
            ficha = self.ficha(concepto=concepto, matricula=matricula)
            self.confirmar(ficha, clave=f"R-{n}", fecha=fecha, monto=monto)
        anulada = self.ficha(matricula="25059813")
        self.confirmar(anulada, clave="R-9", fecha="2026-11-30")
        self.anular(anulada, Pago.objects.get(clave="R-9").pk)
        # Lo del 31 de octubre salió en el banco el 1 de noviembre: ese es su día.
        Deposito.objects.create(
            pago=Pago.objects.get(clave="R-0"),
            fecha="2026-11-01",
            monto="80",
            orden=0,
            archivo="nov.csv",
            subido_por=self.caja,
        )

        r = corte().json()
        self.assertEqual(lados(r), [(1, "80.00"), (3, "1360.50")])
        self.assertEqual(
            [(c["nombre"], *lados(c)) for c in r["por_concepto"]],
            [
                ("Constancia", (1, "80.00"), (2, "160.00")),
                ("Inscripción", (0, "0.00"), (1, "1200.50")),
            ],
        )
        self.assertEqual([m["mes"] for m in r["por_mes"]], ["2026-11-01"])
        self.assertEqual(lados(r["por_mes"][0]), lados(r))
        self.assertEqual(
            [(d["fecha"], *lados(d)) for d in r["por_mes"][0]["dias"]],
            [
                ("2026-11-30", (0, "0.00"), (2, "1280.50")),
                ("2026-11-01", (1, "80.00"), (1, "80.00")),
            ],
        )
        # los dos días del periodo cuentan
        r = corte(desde="2026-10-31", hasta="2026-11-01")
        self.assertEqual(lados(r.data), [(1, "80.00"), (1, "80.00")])
        r = corte(desde="2026-11-02", hasta="2026-11-01")
        self.assertEqual((r.status_code, list(r.data)), (400, ["hasta"]))
        self.assertEqual(corte(self.sec).status_code, 403)
        self.assertEqual(corte(self.admin).status_code, 200)

    # --- la hoja ------------------------------------------------------------
    def test_la_hoja_sale_solo_si_se_puede_pagar(self):
        ficha = self.ficha()
        ruta, cliente = f"{RUTA}{ficha['id']}/pdf/", self.cliente(self.sec)
        r = cliente.get(ruta)
        self.assertEqual((r.status_code, r.content[:5]), (200, b"%PDF-"))
        for mala in ({**CUENTA, "numero": ""}, {**CUENTA, "clabe": "1" * 18}):
            with override_settings(CUENTA=mala):
                r = cliente.get(ruta)
                self.assertEqual(r.status_code, 409)
                self.assertIn("cuenta de banco", r.data["detail"])
        self.confirmar(ficha)
        self.assertEqual(cliente.get(ruta).status_code, 409)

    def test_la_hoja_cabe_en_una_pagina_con_datos_largos(self):
        Alumno.objects.update(nombre="MARÍA & <JOSÉ> " * 13)
        Concepto.objects.update(nombre="Inscripción " * 10)
        ficha = self.ficha()
        self.enlazar(ficha, self.documento())  # trae además lo de la beca
        hoja = generar_ficha(Ficha.objects.get(), "https://prueba.test/avisar")
        self.assertEqual(hoja.count(b"/Type /Page\n"), 1)

    def test_el_qr_y_los_enlaces_llevan_la_direccion_de_los_alumnos(self):
        ruta, caja = f"{RUTA}{self.ficha()['id']}/pdf/", self.cliente(self.caja)
        for direccion, pagina in (
            ("", "http://testserver/avisar"),
            ("https://alumnos.fime.test", "https://alumnos.fime.test/avisar"),
        ):
            with (
                override_settings(DIRECCION_ALUMNOS=direccion),
                patch("pagos.views.generar_ficha", return_value=b"%PDF") as hacer,
            ):
                self.assertEqual(caja.get(ruta).status_code, 200)
                self.assertEqual(hacer.call_args.args[1], pagina)
                perfil = caja.get("/api/auth/yo/").data
                self.assertEqual(perfil["direccion_alumnos"], direccion)

    def test_vaciar_las_pruebas_tambien_borra_las_fichas(self):
        ficha = self.ficha()
        self.subir(ficha)
        self.enlazar(ficha, self.documento())
        self.confirmar(ficha)
        self.recibo(ficha)
        self.de_fuera()
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertEqual((Ficha.objects.count(), Pago.objects.count()), (0, 0))
        self.assertEqual(Concepto.objects.count(), 2)
