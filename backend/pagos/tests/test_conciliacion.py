from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO, StringIO

import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase
from django.utils import timezone

from acceso.models import Evento
from constancias.models import Alumno
from pagos import banco
from pagos.models import Deposito, Ficha, Pago

from .test_pagos import RUTA, BaseDePagos

CONCILIACION = "/api/pagos/conciliacion/"
HOY = timezone.localdate()


def csv(*renglones):
    """Un archivo inventado: (días atrás o fecha, descripción, depósito, retiro)."""
    texto = (
        "Movimientos de la cuenta 0000\n\nFecha,Descripción,Depósitos,Retiros,Saldo\n"
    )
    for dia, descripcion, abono, *cargo in renglones:
        fecha = dia if isinstance(dia, str) else f"{HOY - timedelta(dia):%d/%m/%Y}"
        texto += f'{fecha},"{descripcion}","{abono}",{(cargo or [""])[0]},999.99\n'
    return texto.encode()


class ArchivoDelBancoTest(SimpleTestCase):
    def leer(self, texto):
        contenido = texto if isinstance(texto, bytes) else texto.encode()
        return banco.leer(contenido)[0]

    def test_solo_toma_los_depositos_y_nada_de_retiros_ni_saldos(self):
        contenido = csv(
            ("22/12/2026", "SPEI MBAN01, ANA", "$1,080.50"),
            ("22/12/2026", "COMISION", "", "35.00"),
            ("23/12/2026", "NADA", "0.00", "10.00"),
        )
        self.assertEqual(
            self.leer(contenido),
            [banco.Abono(date(2026, 12, 22), Decimal("1080.50"), "SPEI MBAN01, ANA")],
        )

    def test_entiende_otros_separadores_fechas_y_letras(self):
        for texto in (
            "FECHA DE OPERACIÓN|FECHA|REFERENCIA|ABONO\n22-DIC-26|23/12/2026|A|80",
            "Fecha;Concepto;Abonos\n2026-12-22;A;80.00",
            "Fecha\tDescripcion\tDeposito\n22 dic 2026\tA\t$ 80.00 MXN",
            "Fecha,Descripción,Depósitos\n22/12/2026,A,80".encode("cp1252"),
        ):
            with self.subTest(texto):
                esperado = banco.Abono(date(2026, 12, 22), Decimal("80.00"), "A")
                self.assertEqual(self.leer(texto), [esperado])

    def test_tambien_un_excel(self):
        libro = openpyxl.Workbook()
        libro.active.append(["Fecha", "Descripción", "Depósitos"])
        libro.active.append([datetime(2026, 12, 22), "A", 80.1])
        salida = BytesIO()
        libro.save(salida)
        esperado = banco.Abono(date(2026, 12, 22), Decimal("80.10"), "A")
        self.assertEqual(self.leer(salida.getvalue()), [esperado])

    def test_dice_que_renglon_no_se_entendio(self):
        contenido = csv(("22/12/2026", "A", "80"), ("22/99/2026", "B", "80"))
        self.assertEqual(banco.leer(contenido)[1], [5])

    def test_si_no_sirve_dice_por_que(self):
        for contenido, dice in (
            (b"%PDF-1.7", "Es el PDF"),
            (b"PK\x03\x04roto", "No se pudo abrir"),
            (b"Dia,Importe\n22/12/2026,80", "Dia, Importe"),
            (b"", "No encontré las columnas"),
            (b"Fecha,Abono\n22/12/2026,NaN", "ningún depósito"),
            (b"Fecha,Abono\nayer,80", "«ayer»"),
        ):
            with (
                self.subTest(dice),
                self.assertRaisesRegex(banco.ArchivoInvalidoError, dice),
            ):
                banco.leer(contenido)


class ConciliacionTest(BaseDePagos):
    def subir_banco(self, *renglones, usuario=None, contenido=None):
        archivo = SimpleUploadedFile("dic.csv", contenido or csv(*renglones))
        return self.cliente(usuario or self.caja).post(
            CONCILIACION, {"archivo": archivo}
        )

    def estado(self, **periodo):
        r = self.cliente(self.caja).get(CONCILIACION, periodo)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def conciliar(self, deposito, ficha, usuario=None, **extra):
        return self.cliente(usuario or self.caja).post(
            f"/api/pagos/depositos/{deposito.pk}/",
            {"ficha": ficha["id"], **extra},
            format="json",
        )

    def avisar(self, ficha, folio=""):
        r = self.cliente(self.sec).post(
            f"{RUTA}{ficha['id']}/avisar/", {"avisada": True, "folio": folio}
        )
        self.assertEqual(r.status_code, 200, r.data)

    def propuestas(self):
        return [(d["propuesta"], d["porque"]) for d in self.estado()["libres"]]

    def test_solo_es_de_quien_confirma_pagos(self):
        ficha = self.ficha()
        self.assertEqual(self.subir_banco((0, "A", "80")).status_code, 200)
        deposito = Deposito.objects.get()
        sec = self.cliente(self.sec)
        self.assertEqual(sec.get(CONCILIACION).status_code, 403)
        r = self.subir_banco((0, "B", "90"), usuario=self.sec)
        self.assertEqual(r.status_code, 403)
        r = self.conciliar(deposito, ficha, self.sec)
        self.assertEqual(r.status_code, 403)
        self.assertEqual((Deposito.objects.count(), Pago.objects.count()), (1, 0))

    def test_subir_otra_vez_el_mismo_periodo_no_repite_depositos(self):
        r = self.subir_banco((1, "A", "80"), (1, "A", "80"))
        self.assertEqual((r.data["nuevos"], r.data["repetidos"]), (2, 0))
        # El mismo día ya completo, y A escrito distinto: el otro formato del banco.
        r = self.subir_banco((1, "A", "80"), (1, "A.", "80"), (1, "B", "80"))
        self.assertEqual((r.data["nuevos"], r.data["repetidos"]), (1, 2))
        self.assertEqual(Deposito.objects.count(), 3)

    def test_propone_por_folio_y_al_confirmar_libera_y_guarda_la_evidencia(self):
        suya, otra = self.ficha(), self.ficha(matricula="25059813")
        self.avisar(suya, "MBAN-0123")
        self.avisar(otra)
        self.subir_banco((0, "SPEI RASTREO MBAN0123", "80"))
        self.assertEqual(self.propuestas(), [(suya["id"], "folio")])
        self.assertFalse(Pago.objects.exists())  # proponer no confirma nada

        deposito = Deposito.objects.get()
        self.assertEqual(self.conciliar(deposito, suya).status_code, 200)
        r = self.cliente(self.sec).get(f"{RUTA}{suya['id']}/")
        self.assertEqual(r.data["situacion"], "pagada")
        pago = r.data["pagos"][0]
        self.assertEqual(pago["clave"], "MBAN-0123")
        self.assertEqual(pago["deposito"]["descripcion"], "SPEI RASTREO MBAN0123")
        self.assertEqual(pago["deposito"]["archivo"], "dic.csv")
        self.assertEqual(pago["deposito"]["subido_por"], "caja")
        estado = self.estado()
        self.assertEqual(estado["conciliado"], {"pagos": 1, "total": "80.00"})
        self.assertEqual(estado["sin_dueno"], {"pagos": 0, "total": "0.00"})
        self.assertTrue(Evento.objects.filter(accion="Concilió un depósito").exists())
        # Ese depósito ya no paga otra ficha.
        self.assertEqual(self.conciliar(deposito, otra).status_code, 400)

    def test_propone_por_matricula_o_nombre_y_si_hay_varios_no_escoge(self):
        ana, luis = self.ficha(), self.ficha(matricula="25059813")
        for descripcion, propuesta in (
            ("DEPOSITO 25059812", (ana["id"], "matricula")),
            ("SPEI DE MORA LUIS", (luis["id"], "nombre")),
            ("DEPOSITO 25059812 LUIS MORA 25059813", (None, "varias")),
            ("DEPOSITO EN EFECTIVO", (None, "")),
        ):
            with self.subTest(descripcion):
                Deposito.objects.all().delete()
                self.subir_banco((0, descripcion, "80"))
                self.assertEqual(self.propuestas(), [propuesta])

    def test_el_folio_cuenta_solo_si_viene_entero(self):
        ficha = self.ficha()
        self.avisar(ficha, "10045")
        for descripcion, porque in (
            ("REF 0010045", "folio"),
            ("REF:100-45 CAJA", "folio"),
            ("REF 100451", "monto"),
            ("REF 210045", "monto"),
        ):
            with self.subTest(descripcion):
                Deposito.objects.all().delete()
                self.subir_banco((0, descripcion, "80"))
                self.assertEqual(self.propuestas(), [(ficha["id"], porque)])

    def test_por_el_puro_monto_solo_si_no_hay_otro_igual(self):
        ana = self.ficha()
        self.avisar(ana)
        self.subir_banco((0, "EFECTIVO", "80"), (0, "EFECTIVO", "90"))
        self.assertEqual(self.propuestas(), [(None, ""), (ana["id"], "monto")])
        self.subir_banco((0, "EFECTIVO", "80"), (0, "EFECTIVO", "80"))
        self.assertEqual(self.propuestas()[1:], [(None, "varias")] * 2)

    def test_un_alumno_de_nombre_muy_corto_no_se_lleva_los_ajenos(self):
        Alumno.objects.create(matricula="25059814", nombre="Li Wu")
        self.ficha(matricula="25059814")
        self.subir_banco((0, "EFECTIVO", "80"))
        self.assertEqual(self.propuestas(), [(None, "")])

    def test_si_no_cuadra_pide_por_que_se_acepta(self):
        ficha = self.ficha()
        self.subir_banco((0, "EFECTIVO", "75"))
        deposito = Deposito.objects.get()
        r = self.conciliar(deposito, ficha)
        self.assertEqual((r.status_code, list(r.data)), (400, ["motivo"]))
        r = self.conciliar(deposito, ficha, motivo="Trae los 5 en la mano")
        self.assertEqual(r.status_code, 200)
        pago = Pago.objects.get()
        self.assertEqual((pago.monto, pago.deposito), (Decimal("75.00"), deposito))

    def test_lo_confirmado_a_mano_se_liga_solo_por_su_folio(self):
        ficha = self.ficha()
        self.confirmar(ficha, clave="MBAN-0123")
        # Mientras no se suba ese día no se puede decir que falte.
        self.assertEqual(self.estado()["sin_deposito"], [])
        self.subir_banco((0, "SPEI MBAN 0123", "80"))
        self.assertEqual(Deposito.objects.get().pago.ficha_id, ficha["id"])
        # Y al revés: primero el estado de cuenta y luego la confirmación a mano.
        otra = self.ficha(matricula="25059813")
        self.subir_banco((0, "SPEI MBAN 0123", "80"), (0, "SPEI BNET 777", "80"))
        self.confirmar(otra, clave="BNET777")
        self.assertEqual(self.estado()["conciliado"]["pagos"], 2)

    def test_lo_confirmado_sin_el_folio_del_banco_se_propone_y_se_liga(self):
        ficha = self.ficha()
        self.confirmar(ficha, clave="TICKET-1")
        self.subir_banco((0, "EFECTIVO", "80"), (0, "EFECTIVO", "95"))
        estado = self.estado()
        self.assertEqual([p["id"] for p in estado["sin_deposito"]], [ficha["id"]])
        self.assertEqual(self.propuestas()[1], (ficha["id"], "a_mano"))
        de_80, de_95 = Deposito.objects.order_by("monto")
        self.assertEqual(self.conciliar(de_95, ficha).status_code, 400)
        self.assertEqual(self.conciliar(de_80, ficha).status_code, 200)
        self.assertEqual(Pago.objects.count(), 1)
        self.assertEqual(self.estado()["sin_deposito"], [])

    def test_al_anular_el_deposito_vuelve_a_quedar_sin_dueno(self):
        ficha = self.ficha()
        self.subir_banco((0, "EFECTIVO", "80"))
        self.conciliar(Deposito.objects.get(), ficha)
        r = self.anular(ficha, Pago.objects.get().pk)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.estado()["sin_dueno"]["pagos"], 1)
        r = self.conciliar(Deposito.objects.get(), ficha)
        self.assertEqual(r.status_code, 200)

    def test_vaciar_las_pruebas_tambien_borra_los_depositos(self):
        self.subir_banco((0, "EFECTIVO", "80"))
        self.conciliar(Deposito.objects.get(), self.ficha())
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertEqual((Deposito.objects.count(), Pago.objects.count()), (0, 0))

    def test_quien_pago_tarde_sin_avisar_se_encuentra(self):
        ficha = self.ficha()
        vencio = timezone.now() - timedelta(days=5)
        Ficha.objects.update(vence=vencio, creada=vencio - timedelta(days=3))
        self.subir_banco((0, "EFECTIVO", "80"))
        self.assertEqual([f["id"] for f in self.estado()["por_pagar"]], [ficha["id"]])

    def test_va_por_periodo_y_el_archivo_malo_no_guarda_nada(self):
        self.subir_banco((40, "A", "80"), (0, "B", "90"))
        dia = (HOY - timedelta(40)).isoformat()
        datos = self.estado(desde=dia, hasta=dia)
        self.assertEqual(datos["banco"], {"pagos": 1, "total": "80.00"})
        self.assertEqual(datos["ultimo"], HOY)
        for contenido in (b"%PDF-1.7", b"nada"):
            r = self.subir_banco(contenido=contenido)
            self.assertEqual((r.status_code, list(r.data)), (400, ["archivo"]))
        r = self.cliente(self.caja).post(CONCILIACION, {})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Deposito.objects.count(), 2)
