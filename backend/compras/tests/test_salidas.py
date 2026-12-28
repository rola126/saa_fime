from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone

from compras.models import Egreso, Orden, Salida
from constancias.models import Permisos
from pagos.models import Deposito
from pagos.tests.test_conciliacion import csv

from .test_compras import BaseDeCompras

SALIDAS = "/api/compras/salidas/"
HOY = timezone.localdate()


class SalidasTest(BaseDeCompras):
    """Todo lo que sale de la cuenta es un pago, y todo pago lleva su factura."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.conta = User.objects.create_user("conta", password="x")
        Permisos.objects.create(
            usuario=cls.conta,
            usa_compras=True,
            maneja_compras=True,
            usa_pagos=True,
            concilia_pagos=True,
        )

    def setUp(self):
        super().setUp()
        self.cliente(self.admin).patch(
            "/api/gestion/modulos/pagos/", {"activo": True}, format="json"
        )

    def banco(self, *renglones):
        """Sube lo que salió: (días atrás, descripción, monto)."""
        texto = csv(*((dia, que, "", monto) for dia, que, monto in renglones))
        r = self.cliente(self.conta).post(
            "/api/pagos/conciliacion/", {"archivo": SimpleUploadedFile("d.csv", texto)}
        )
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def pagada(self, proveedor="Aceros del Norte", dias=0, **pago):
        """Una orden de $730.80 con su factura y su pago."""
        orden = self.autorizada(proveedor=proveedor)
        hace_dias = timezone.now() - timedelta(days=60)
        Orden.objects.filter(pk=orden["id"]).update(autorizada=hace_dias)
        dia = (HOY - timedelta(dias)).isoformat()
        r = self.facturar(orden, folio=f"A-{orden['id']}")
        self.assertEqual(r.status_code, 200, r.data)
        datos = {"motivo": "Anticipo", "fecha": dia, **pago}
        r = self.pagar(orden, r.data["facturas"][0], **datos)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def estado(self, **periodo):
        r = self.cliente(self.conta).get(f"{SALIDAS}estado/", periodo)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def propuestas(self):
        return [(s["propuesta"], s["porque"]) for s in self.estado()["por_conciliar"]]

    def conciliar(self, pago, salida=None, usuario=None):
        salida = salida or Salida.objects.get()
        ruta = f"{SALIDAS}{salida.pk}/conciliar/"
        return self.mandar(ruta, {"pago": pago}, usuario or self.conta)

    def test_lo_que_sale_sin_pago_registrado_queda_por_conciliar(self):
        r = self.banco((0, "SPEI A FERRETERA RASTREO-9", "500"), (0, "OTRO", "80"))
        self.assertEqual((r["nuevos"], r["salidas"], r["repetidos"]), (0, 2, 0))
        r = self.banco((0, "SPEI A FERRETERA RASTREO-9", "500"))
        self.assertEqual((r["salidas"], r["repetidos"]), (0, 1))
        self.assertFalse(Deposito.objects.exists())  # nunca cuenta como ingreso
        estado = self.estado()
        self.assertEqual(estado["falta"], {"pagos": 2, "total": "580.00"})
        self.assertEqual(self.propuestas(), [(None, ""), (None, "")])
        self.assertEqual(self.estado(hasta="2020-01-01")["banco"]["pagos"], 0)
        # Sin su pago, que lleva su factura, no hay manera de conciliarla.
        ruta = f"{SALIDAS}{Salida.objects.first().pk}/conciliar/"
        for datos in ({}, {"concepto": "Varios"}, {"pago": 0}):
            r = self.mandar(ruta, datos, self.conta)
            self.assertEqual((r.status_code, list(r.data)), (400, ["pago"]))

    def test_con_el_mismo_dia_monto_y_clave_se_concilia_solo(self):
        antes = self.pagada(clave="MBAN-0123")
        self.banco((0, "SPEI MBAN0123", "730.80"), (0, "SPEI BNET 777", "730.80"))
        despues = self.pagada(proveedor="Otro", clave="BNET777")
        estado = self.estado()
        self.assertEqual(estado["conciliado"], {"pagos": 2, "total": "1461.60"})
        self.assertEqual((estado["por_conciliar"], estado["sin_banco"]), ([], []))
        filas = self.cliente(self.conta).get(SALIDAS).data["results"]
        self.assertEqual(
            {(f["pago"]["orden"], f["conciliado_por"]) for f in filas},
            {(antes["id"], None), (despues["id"], None)},
        )
        orden = self.cliente(self.conta).get(f"/api/compras/ordenes/{antes['id']}/")
        self.assertEqual(orden.data["facturas"][0]["pagos"][0]["en_banco"], str(HOY))

    def test_propone_por_clave_proveedor_o_monto_y_una_persona_confirma(self):
        cheque = self.pagada(medio="cheque", clave="101", dias=5)
        pago = cheque["facturas"][0]["pagos"][0]["id"]
        for descripcion, porque in (
            ("CHEQUE PAGADO 101", "monto"),
            ("CHEQUE DE ACEROS DEL NORTE SA", "proveedor"),
        ):
            with self.subTest(descripcion):
                Salida.objects.all().delete()
                self.banco((0, descripcion, "730.80"))
                self.assertEqual(self.propuestas(), [(pago, porque)])
        self.assertIsNone(Egreso.objects.get().salida)  # proponer no concilia
        self.assertEqual(len(self.estado()["sin_banco"]), 1)
        # Si a dos salidas les queda el mismo, no se escoge.
        self.banco((0, "UNO", "730.80"), (0, "DOS", "730.80"))
        self.assertEqual(self.propuestas(), [(None, "varias")] * 2)
        r = self.conciliar(pago, Salida.objects.first())
        self.assertEqual((r.status_code, r.data["conciliado_por"]), (200, "conta"))
        self.assertEqual(r.data["pago"]["proveedor"], "Aceros del Norte")
        self.assertEqual(self.conciliar(pago, Salida.objects.last()).status_code, 400)

    def test_dos_pagos_iguales_se_distinguen_por_su_dia(self):
        hoy = self.pagada(clave="A-1")
        ayer = self.pagada(clave="A-2", dias=1)
        self.banco((0, "ACEROS DEL NORTE", "730.80"), (1, "TRANSFERENCIA", "730.80"))
        suyos = [o["facturas"][0]["pagos"][0]["id"] for o in (hoy, ayer)]
        self.assertEqual(
            self.propuestas(), [(suyos[0], "proveedor"), (suyos[1], "monto")]
        )

    def test_se_concilia_aunque_su_factura_llegue_despues(self):
        orden = self.autorizada()
        self.banco((0, "SPEI RASTREO-1 ACEROS", "730.80"))
        self.assertEqual(self.pagar(orden, None).status_code, 200)

        def conciliada():
            """Qué dice el banco que se pagó."""
            pago = self.cliente(self.conta).get(SALIDAS).data["results"][0]["pago"]
            return pago["facturas"], pago["monto"]

        self.assertEqual(conciliada(), ("por llegar", "730.80"))
        self.facturar(orden, folio="F-1", total="500")
        self.assertEqual(conciliada(), ("F-1, por llegar", "730.80"))
        self.facturar(orden, folio="F-2", total="230.80")
        self.assertEqual(conciliada(), ("F-1, F-2", "730.80"))

    def test_una_transferencia_que_paga_varias_facturas(self):
        una, otra = (self.pagada(clave="RASTREO-55") for _ in range(2))
        self.banco((0, "SPEI", "1461.60"))
        pago = una["facturas"][0]["pagos"][0]["id"]
        self.assertEqual(self.propuestas(), [(pago, "monto")])
        facturas = f"A-{una['id']}, A-{otra['id']}"
        self.assertEqual(self.estado()["pagos"][0]["facturas"], facturas)
        self.assertEqual(self.conciliar(pago).status_code, 200)
        self.assertEqual(Egreso.objects.filter(salida=None).count(), 0)
        self.assertEqual(self.estado()["conciliado"]["pagos"], 1)

    def test_tiene_que_ser_del_mismo_monto(self):
        pago = self.pagada()["facturas"][0]["pagos"][0]["id"]
        self.banco((0, "RASTREO-1", "730.00"))
        self.assertEqual(self.propuestas(), [(None, "")])
        r = self.conciliar(pago)
        self.assertEqual((r.status_code, list(r.data)), (400, ["detail"]))

    def test_ya_conciliado_no_se_anula_hasta_deshacerlo(self):
        orden = self.pagada()
        self.banco((0, "SPEI RASTREO-1", "730.80"))
        pago = orden["facturas"][0]["pagos"][0]["id"]
        datos = {"id": pago, "motivo": "Se anotó mal"}
        self.assertEqual(self.mover(orden, "anular_pago", **datos).status_code, 400)
        ruta = f"{SALIDAS}{Salida.objects.get().pk}/deshacer/"
        self.assertEqual(self.mandar(ruta, {}).status_code, 403)
        r = self.mandar(ruta, {}, self.conta)
        self.assertEqual((r.status_code, r.data["pago"]), (200, None))
        self.assertEqual(self.estado()["falta"]["pagos"], 1)
        self.assertEqual(self.mover(orden, "anular_pago", **datos).status_code, 200)
        # Anulado ya no se ofrece.
        self.assertEqual(self.estado()["pagos"], [])
        self.assertEqual(self.conciliar(pago).status_code, 400)

    def test_solo_es_de_quien_concilia(self):
        self.banco((0, "SPEI", "10"))
        for usuario in (self.pide, self.jefa, self.area):
            cliente = self.cliente(usuario)
            for ruta in (SALIDAS, f"{SALIDAS}estado/"):
                self.assertEqual(cliente.get(ruta).status_code, 403)
            self.assertEqual(self.conciliar(1, usuario=usuario).status_code, 403)

    def test_vaciar_las_pruebas_tambien_borra_lo_que_salio(self):
        self.pagada()
        self.banco((0, "SPEI RASTREO-1", "730.80"))
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertFalse(Salida.objects.exists() or Egreso.objects.exists())

    def test_salidas_manuales_y_conciliacion_directa(self):
        # Permisos: sin concilia_pagos -> 403
        self.assertEqual(
            self.mandar(
                SALIDAS,
                {"fecha": str(HOY), "monto": "100.00", "descripcion": "No"},
                self.jefa,
            ).status_code,
            403,
        )

        # Registrar salida manual, ver manual=True, eliminar si no conciliada
        r = self.mandar(
            SALIDAS,
            {"fecha": str(HOY), "monto": "120.00", "descripcion": "Cheque 101"},
            self.conta,
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data["manual"])
        sid = r.data["id"]
        self.assertTrue(self.estado()["por_conciliar"][0]["manual"])
        self.assertEqual(
            self.cliente(self.conta).delete(f"{SALIDAS}{sid}/").status_code, 204
        )
        self.assertFalse(Salida.objects.filter(pk=sid).exists())

        # No permite borrar salida proveniente de archivo del banco
        self.banco((0, "BANCO", "50.00"))
        real = Salida.objects.get()
        self.assertEqual(
            self.cliente(self.conta).delete(f"{SALIDAS}{real.pk}/").status_code, 400
        )

        # Conciliación manual directa de pago a proveedor
        orden = self.pagada(clave="MAN-77", dias=2)
        pago = orden["facturas"][0]["pagos"][0]["id"]
        # Rechaza fecha anterior al pago
        ayer_antes = (HOY - timedelta(3)).isoformat()
        bad = self.mandar(
            f"{SALIDAS}conciliar-manual/",
            {"pago": pago, "fecha": ayer_antes},
            self.conta,
        )
        self.assertEqual(bad.status_code, 400)

        ok = self.mandar(
            f"{SALIDAS}conciliar-manual/",
            {"pago": pago, "fecha": str(HOY), "descripcion": "Visto en banco"},
            self.conta,
        )
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertTrue(ok.data["manual"])
        msid = ok.data["id"]
        self.assertEqual(
            self.cliente(self.conta).delete(f"{SALIDAS}{msid}/").status_code, 400
        )
        self.assertEqual(self.estado()["sin_banco"], [])

        # Deshacer borra la salida manual-directo y regresa el pago a sin_banco
        des = self.mandar(f"{SALIDAS}{msid}/deshacer/", {}, self.conta)
        self.assertEqual(des.status_code, 200)
        self.assertTrue(des.data.get("eliminado"))
        self.assertFalse(Salida.objects.filter(pk=msid).exists())
        self.assertEqual(len(self.estado()["sin_banco"]), 1)
