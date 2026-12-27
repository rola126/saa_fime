"""Qué entró y qué salió de la cuenta, y qué no cuadra."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from compras.models import Egreso, Orden, Salida
from constancias.models import Permisos
from pagos.models import Deposito, Pago, Tercero

from .test_conciliacion import CONCILIACION, DEPOSITOS, csv
from .test_pagos import BaseDePagos

RUTA = "/api/pagos/entradas-y-salidas/"
HOY = timezone.localdate()


def hace(dias):
    return HOY - timedelta(dias)


class EntradasYSalidasTest(BaseDePagos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.secretario = User.objects.create_user("secretario", password="x")
        Permisos.objects.create(usuario=cls.secretario, usa_pagos=True, ve_cuentas=True)

    def ver(self, **periodo):
        r = self.cliente(self.secretario).get(RUTA, periodo)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def modulo_de_compras(self, activo=True):
        self.cliente(self.admin).patch(
            "/api/gestion/modulos/compras/", {"activo": activo}, format="json"
        )

    def banco(self, *renglones):
        r = self.cliente(self.conta).post(
            CONCILIACION, {"archivo": SimpleUploadedFile("d.csv", csv(*renglones))}
        )
        self.assertEqual(r.status_code, 200, r.data)

    def pagarle(self, nombre, monto, dias, salida=None, **extra):
        """Un pago a un proveedor, sin pasar por toda la compra."""
        proveedor, _ = Tercero.objects.get_or_create(nombre=nombre, es_proveedor=True)
        orden = Orden.objects.create(proveedor=proveedor, creada_por=self.admin)
        return Egreso.objects.create(
            orden=orden, fecha=hace(dias), monto=Decimal(monto), clave=f"C-{orden.pk}",
            medio="cheque", pagado_por=self.admin, archivo=b"%PDF-", salida=salida,
            **extra,
        )  # fmt: skip

    def suma_lo_mismo(self, lado):
        """Lo que ya se sabe y lo que falta es todo lo que dice el banco."""
        sabido = sum(Decimal(d["total"]) for d in lado["de_que"])
        falta = Decimal(lado["por_conciliar"]["total"])
        self.assertEqual(sabido + falta, Decimal(lado["total"]))

    def test_lo_que_entro_se_reparte_en_lo_que_se_sabe_y_lo_que_falta(self):
        ana, luis = self.ficha(), self.ficha(matricula="25059813")
        self.confirmar(ana, clave="TICKET-1", fecha=hace(3).isoformat())
        self.confirmar(luis, clave="TICKET-2", fecha=hace(3).isoformat())
        self.banco(
            (3, "SPEI TICKET-1", "80"), (3, "SPEI TICKET-2", "80"),
            (2, "APOYO DE RECTORIA", "500"), (1, "SPEI", "35.50"),
            (40, "DEL MES PASADO", "9"),
        )  # fmt: skip
        apoyo = Deposito.objects.get(monto=500)
        ruta = f"{DEPOSITOS}{apoyo.pk}/conciliar/"
        r = self.cliente(self.conta).post(ruta, {"concepto": "Apoyo"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

        datos = self.ver(desde=hace(5), hasta=HOY)
        entro = datos["entro"]
        self.assertEqual((entro["pagos"], entro["total"]), (4, "695.50"))
        self.assertEqual(entro["por_conciliar"], {"pagos": 1, "total": "35.50"})
        self.assertEqual(
            entro["de_que"],
            [
                {"nombre": "Otros ingresos, sin ficha", "total": "500.00"},
                {"nombre": "Constancia", "total": "160.00"},
            ],
        )
        self.suma_lo_mismo(entro)
        self.assertEqual(datos["ultimo"], hace(1))
        # Lo que no cuadra es de cualquier fecha, aunque no sea de ese periodo.
        self.assertEqual(
            datos["no_cuadra"]["depositos"],
            {"pagos": 2, "total": "44.50", "desde": hace(40)},
        )
        # Compras está apagado: ni lo que salió ni sus pendientes.
        self.assertIsNone(datos["salio"])
        self.assertEqual(
            list(datos["no_cuadra"]),
            ["depositos", "por_devolver", "validados", "sin_recibo"],
        )

    def test_a_quien_se_le_pago_y_lo_que_salio_sin_explicacion(self):
        self.modulo_de_compras()
        self.banco((3, "UNO", "", "700"), (3, "DOS", "", "50"), (2, "RARO", "", "12"))
        uno, dos = Salida.objects.filter(fecha=hace(3))
        ahora = timezone.now()
        Salida.objects.filter(pk__in=(uno.pk, dos.pk)).update(conciliado=ahora)
        # Una transferencia puede pagar dos facturas del mismo.
        self.pagarle("Aceros", 300, 3, uno)
        self.pagarle("Aceros", 400, 3, uno)
        self.pagarle("Papelera", 50, 3, dos)
        salio = self.ver()["salio"]
        self.assertEqual((salio["pagos"], salio["total"]), (3, "762.00"))
        self.assertEqual(
            salio["de_que"],
            [
                {"nombre": "Aceros", "total": "700.00"},
                {"nombre": "Papelera", "total": "50.00"},
            ],
        )
        self.suma_lo_mismo(salio)
        pendientes = self.ver()["no_cuadra"]
        self.assertEqual(
            pendientes["salidas"], {"pagos": 1, "total": "12.00", "desde": hace(2)}
        )
        # Las tres órdenes se pagaron y no tienen factura.
        self.assertEqual(pendientes["sin_factura"], {"pagos": 3})

    def test_lo_devuelto_sale_de_los_dos_lados_y_no_como_ingreso(self):
        self.modulo_de_compras()
        Permisos.objects.filter(usuario=self.conta).update(usa_compras=True)
        self.banco((3, "ANA", "80"), (3, "RARO", "50"), (1, "A ANA", "", "80"))
        ana, raro = Deposito.objects.order_by("-monto")
        conta = self.cliente(self.conta)

        def hacer(que, deposito, **datos):
            r = conta.post(f"{DEPOSITOS}{deposito.pk}/{que}/", datos, format="json")
            self.assertEqual(r.status_code, 200, r.data)

        hacer("apartar", raro, como="sin_identificar")
        hacer("apartar", ana, como="por_devolver", nota="A Ana, pagó dos veces")
        datos = self.ver()["no_cuadra"]
        self.assertEqual(
            datos["depositos"], {"pagos": 1, "total": "50.00", "desde": hace(3)}
        )
        self.assertEqual(
            datos["por_devolver"], {"pagos": 1, "total": "80.00", "desde": hace(3)}
        )
        ruta = "/api/compras/salidas/"
        (salida,) = conta.get(f"{ruta}estado/").data["por_conciliar"]
        self.assertTrue(salida["es_devolucion"])

        hacer("devolver", ana, salida=salida["id"])
        datos = self.ver()
        devuelto = {"nombre": "Depósitos que se devolvieron", "total": "80.00"}
        for lado in ("entro", "salio"):
            self.assertEqual(datos[lado]["de_que"], [devuelto])
            self.suma_lo_mismo(datos[lado])
        self.assertEqual(datos["no_cuadra"]["por_devolver"]["pagos"], 0)
        (hecha,) = conta.get(ruta).data["results"]
        self.assertEqual(
            (hecha["pago"], hecha["devuelve"]), (None, "A Ana, pagó dos veces")
        )
        # Se deshace desde cualquiera de los dos lados.
        self.assertEqual(conta.post(f"{ruta}{hecha['id']}/deshacer/").status_code, 200)
        self.assertEqual(self.ver()["no_cuadra"]["por_devolver"]["pagos"], 1)

    def test_solo_falta_en_el_banco_lo_de_dias_que_ya_se_subieron(self):
        self.modulo_de_compras()
        self.confirmar(self.ficha(), clave="A", fecha=hace(4).isoformat())
        self.confirmar(self.ficha(), clave="B", fecha=hace(2).isoformat())
        self.pagarle("Aceros", 10, 4)
        self.pagarle("Aceros", 20, 2)
        self.pagarle("Aceros", 30, 4, anulado=timezone.now(), anulado_por=self.admin)

        def faltan():
            datos = self.ver()["no_cuadra"]
            return datos["validados"]["pagos"], datos["pagados"]["pagos"]

        # Sin movimientos del banco no se sabe qué falta.
        self.assertIsNone(self.ver()["ultimo"])
        self.assertEqual(faltan(), (0, 0))
        self.banco((2, "OTRO", "1"))  # ese día puede venir a medias
        self.assertEqual(faltan(), (1, 1))
        self.banco((0, "OTRO", "", "1"))
        self.assertEqual(faltan(), (2, 2))
        self.assertEqual(self.ver()["no_cuadra"]["pagados"]["total"], "30.00")

    def test_a_cada_pago_le_falta_su_recibo_oficial(self):
        ficha = self.ficha()
        self.confirmar(ficha)
        sin_recibo = self.ver()["no_cuadra"]["sin_recibo"]
        self.assertEqual((sin_recibo["pagos"], sin_recibo["desde"]), (1, HOY))
        self.anular(ficha, Pago.objects.get().pk)
        self.assertEqual(self.ver()["no_cuadra"]["sin_recibo"]["pagos"], 0)

    def test_solo_lo_ve_quien_tiene_el_permiso_y_no_puede_conciliar(self):
        for usuario in (self.sec, self.caja, self.conta):
            self.assertEqual(self.cliente(usuario).get(RUTA).status_code, 403)
        self.assertEqual(self.cliente(self.admin).get(RUTA).status_code, 200)
        suyo = self.cliente(self.secretario)
        self.assertEqual(suyo.post(RUTA, {}, format="json").status_code, 405)
        self.assertEqual(suyo.get(CONCILIACION).status_code, 403)
