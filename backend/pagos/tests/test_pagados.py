"""Anotar de una vez, en Excel, a los que pagaron por el camino de siempre."""

import io
from datetime import timedelta
from decimal import Decimal

import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from acceso.models import Evento
from constancias.models import Alumno
from constancias.periodos import semestre_de
from pagos import adeudos
from pagos.models import Adeudo, Concepto, Deposito, Ficha, Pago

from .test_pagos import BaseDePagos

RUTA = "/api/pagos/fichas/"
FECHA, FOLIO, DETALLE, MONTO = 6, 7, 4, 5  # en qué columna del machote va cada dato


class PagadosTest(BaseDePagos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Alumno.objects.update(estado=Alumno.Estado.ACTIVO)
        Alumno.objects.filter(pk=cls.otro.pk).update(matricula="05059813")
        cls.hoy = timezone.localdate()
        cls.ciclo = semestre_de(cls.hoy)
        cls.cuota = Concepto.objects.create(
            clave=1, nombre="Cuota interna", precio=Decimal(400),
            en_cuenta=True, cada_ciclo=True, dias_para_pagar=10,
        )  # fmt: skip
        cls.examen = Concepto.objects.create(
            clave=2, nombre="Examen especial", precio=Decimal(700),
            en_cuenta=True, en_parcialidades=True,
        )  # fmt: skip
        for alumno in (cls.alumno, cls.otro):
            cls.deber(alumno, cls.cuota)

    @classmethod
    def deber(cls, alumno, concepto, detalle=""):
        return Adeudo.objects.create(
            alumno=alumno, concepto=concepto, semestre=cls.ciclo, detalle=detalle,
            monto=concepto.precio, cargado_por=cls.admin,
        )  # fmt: skip

    def machote(self):
        """Como lo baja caja: un renglón por lo que se debe, y su hoja."""
        r = self.cliente(self.caja).get(f"{RUTA}machote/")
        self.assertEqual(r.status_code, 200)
        hoja = openpyxl.load_workbook(io.BytesIO(r.content)).active
        return [[c.value for c in fila] for fila in hoja.iter_rows()], hoja

    def subir(self, filas, usuario=None):
        libro = openpyxl.Workbook()
        for fila in filas:
            libro.active.append(fila)
        salida = io.BytesIO()
        libro.save(salida)
        archivo = SimpleUploadedFile("pagos.xlsx", salida.getvalue())
        cliente = self.cliente(usuario or self.caja)
        return cliente.post(f"{RUTA}importar/", {"archivo": archivo})

    def pagar(self, fila, folio, fecha=None, monto=None):
        """Lo que caja le pone a un renglón."""
        fila[FECHA], fila[FOLIO] = fecha or self.hoy, folio
        fila[MONTO] = monto or fila[MONTO]

    def debe(self, alumno):
        return adeudos.lo_que_debe(alumno)

    def test_a_quien_ya_pago_se_le_pone_su_fecha_y_su_folio(self):
        filas, hoja = self.machote()
        self.assertEqual(
            [f[:6] for f in filas[1:]],
            [
                ["25059812", "Ana Peña Ruiz", "Cuota interna", self.ciclo, None, 400],
                ["05059813", "Luis Mora", "Cuota interna", self.ciclo, None, 400],
            ],
        )
        self.assertEqual(hoja.column_dimensions["H"].number_format, "@")
        # el banco ya trae el depósito de Ana: queda conciliado solo
        ayer = self.hoy - timedelta(days=1)
        Deposito.objects.create(
            fecha=ayer, monto=400, descripcion="SPEI ABC123", orden=1,
            subido_por=self.conta,
        )  # fmt: skip
        self.pagar(filas[1], "abc 123", ayer)
        r = self.subir(filas)
        self.assertEqual((r.status_code, r.data), (200, {"nuevos": 1, "ya_estaban": 0}))
        pago = Pago.objects.get()
        self.assertEqual(
            (pago.clave, pago.fecha, pago.monto, pago.confirmado_por, pago.motivo),
            ("ABC123", ayer, 400, self.caja, ""),
        )
        self.assertTrue(pago.deposito.conciliado)
        self.assertEqual(self.debe(self.alumno), [])
        self.assertEqual(
            len(self.debe(self.otro)), 1
        )  # quien no pagó lo sigue debiendo
        evento = Evento.objects.first()
        self.assertEqual(
            (evento.accion, evento.objeto), ("Validó un pago", str(pago.ficha))
        )
        # el mismo archivo otra vez, ya con el pago de Luis
        self.pagar(filas[2], "T-9")
        r = self.subir(filas)
        self.assertEqual(r.data, {"nuevos": 1, "ya_estaban": 1})
        self.assertEqual(Pago.objects.count(), 2)
        self.assertEqual(len(self.machote()[0]), 1)  # ya nadie debe

    def test_un_deposito_puede_pagar_varias_cosas_y_una_en_partes(self):
        self.deber(self.alumno, self.examen, "Física")
        filas, _ = self.machote()
        cuota, examen = filas[1], filas[2]
        self.assertEqual(examen[DETALLE], "Física")
        self.pagar(cuota, "T1")
        self.pagar(examen, "T1", monto=300)
        self.assertEqual(self.subir(filas).data, {"nuevos": 1, "ya_estaban": 0})
        self.assertEqual(
            (Ficha.objects.get().monto, Pago.objects.get().monto), (700, 700)
        )
        _, renglon, *_ = self.machote()[0]
        self.assertEqual(renglon[MONTO], 400)  # lo que falta del examen
        # la cuota no se paga en partes
        filas, _ = self.machote()
        self.pagar(filas[2], "T2", monto=100)
        r = self.subir(filas)
        self.assertIn("se paga completo", str(r.data["archivo"]))

    def test_usa_la_ficha_que_ya_tenia_si_es_justo_por_eso(self):
        self.deber(self.otro, self.examen)
        suyos = list(self.otro.adeudos.values_list("pk", flat=True))
        papelito = adeudos.hacer_ficha(self.alumno, [self.alumno.adeudos.get().pk])
        juntas = adeudos.hacer_ficha(self.otro, suyos)
        filas, _ = self.machote()
        self.pagar(filas[1], "T1")
        self.assertEqual(self.subir(filas).status_code, 200)
        self.assertEqual(Pago.objects.get().ficha, papelito)
        self.pagar(filas[2], "T2")
        r = self.subir(filas)
        self.assertEqual(r.status_code, 400)
        self.assertIn(f"Fila 3: Ya tiene la ficha {juntas}", str(r.data["archivo"]))
        self.pagar(filas[3], "T2")
        self.assertEqual(self.subir(filas).data, {"nuevos": 1, "ya_estaban": 1})
        self.assertEqual(Ficha.objects.count(), 2)

    def test_si_ya_aviso_y_se_paso_del_plazo_se_valida_en_su_ficha(self):
        ficha = adeudos.hacer_ficha(self.alumno, [self.alumno.adeudos.get().pk])
        antes = timezone.now() - timedelta(days=2)
        Ficha.objects.update(vence=antes, avisada=antes)
        filas, _ = self.machote()
        self.pagar(filas[1], "T1")
        r = self.subir(filas)
        self.assertIn(f"Fila 2: Ya tiene la ficha {ficha} y no", str(r.data["archivo"]))
        self.assertFalse(Pago.objects.exists())

    def test_dos_depositos_de_lo_mismo_solo_en_parcialidades(self):
        self.deber(self.alumno, self.examen)
        titulos, cuota, examen, _ = self.machote()[0]
        for fila, monto in ((cuota, 400), (examen, 350)):
            otra = list(fila)
            self.pagar(fila, f"A{monto}", monto=monto)
            self.pagar(otra, f"B{monto}", monto=monto)
            r = self.subir([titulos, fila, otra])
            with self.subTest(monto):
                self.assertEqual(r.status_code, 200 if fila is examen else 400, r.data)
        self.assertEqual(Pago.objects.count(), 2)
        self.assertEqual(self.debe(self.alumno), [str(self.alumno.adeudos.first())])

    def test_si_un_renglon_esta_mal_no_se_guarda_ninguno(self):
        titulos, ana, luis = self.machote()[0]
        self.pagar(ana, "T1")
        maniana = self.hoy + timedelta(days=1)
        for cambios, dice in (
            ({FOLIO: None}, "Falta la fecha del depósito o su folio."),
            ({FECHA: None}, "Falta la fecha del depósito o su folio."),
            ({FECHA: "hoy"}, "Revisa la fecha del depósito."),
            ({FECHA: maniana}, "La fecha no puede ser futura."),
            ({FOLIO: "<b>"}, "Escribe solo letras, números y guiones."),
            ({FOLIO: 12345678901234567890}, "Excel le cambió números al folio"),
            ({FOLIO: "t1"}, "Ese depósito ya se usó"),  # el de Ana
            ({MONTO: "mucho"}, "Revisa el monto."),
            ({MONTO: 500}, "solo falta $400.00"),
            ({0: "99999999"}, "No hay ningún alumno con esa matrícula."),
            ({3: "2019-1"}, "No tiene cargado eso"),
        ):
            fila = list(luis)
            self.pagar(fila, "T2")
            for columna, valor in cambios.items():
                fila[columna] = valor
            with self.subTest(dice, cambios=cambios):
                r = self.subir([titulos, ana, fila])
                self.assertEqual(r.status_code, 400)
                [error] = r.data["archivo"]
                self.assertTrue(error.startswith("Fila 3: "), error)
                self.assertIn(dice, error)
                self.assertFalse(Ficha.objects.exists())
        r = self.subir([titulos, luis])
        self.assertIn("Ningún renglón trae la fecha", str(r.data["archivo"]))
        # pagado con otro folio: no se cobra dos veces
        self.assertEqual(self.subir([titulos, ana]).status_code, 200)
        self.pagar(ana, "T7")
        r = self.subir([titulos, ana])
        self.assertIn("Fila 2: Ya estaba pagado", str(r.data["archivo"]))

    def test_solo_quien_valida_pagos(self):
        filas, _ = self.machote()
        self.pagar(filas[1], "T1")
        for usuario in (self.sec, self.conta):
            self.assertEqual(self.subir(filas, usuario).status_code, 403)
            r = self.cliente(usuario).get(f"{RUTA}machote/")
            self.assertEqual(r.status_code, 403)
        self.assertFalse(Pago.objects.exists())
