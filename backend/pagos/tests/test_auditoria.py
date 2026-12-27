"""Pruebas de carpeta de auditoría ZIP y datos de transferencia SPEI."""

import io
import zipfile
from datetime import date
from decimal import Decimal

import openpyxl
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from compras.models import Complemento, Egreso, Factura, Orden, Renglon, Salida
from constancias.models import Alumno, Permisos
from pagos.auditoria import _nombre_seguro
from pagos.models import (
    Concepto,
    Deposito,
    Ficha,
    FotoTicket,
    Pago,
    ReciboOficial,
    Tercero,
)
from pagos.models import Renglon as RenglonFicha
from pagos.services import fin_de

CUENTA = {
    "beneficiario": "FACULTAD DE PRUEBA",
    "numero": "0123456789",
    "clabe": "072000000000000009",
}

HOJAS = ["Resumen", "Ingresos", "Depósitos sin ficha", "Lo que no cuadra"]


@override_settings(CUENTA=CUENTA)
class AuditoriaYSpeiTest(TestCase):
    """ZIP de auditoría e información SPEI en /api/pagos/avisos/."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.caja = User.objects.create_user("caja", password="x")
        Permisos.objects.create(usuario=cls.caja, usa_pagos=True, confirma_pagos=True)
        cls.conta = User.objects.create_user("conta", password="x")
        Permisos.objects.create(usuario=cls.conta, usa_pagos=True, concilia_pagos=True)
        cls.sec = User.objects.create_user("sec", password="x")
        Permisos.objects.create(usuario=cls.sec, usa_pagos=True)
        cls.alumno = Alumno.objects.create(matricula="25059812", nombre="ANA PEÑA")
        cls.concepto = Concepto.objects.create(
            clave=1, nombre="Constancia", precio=Decimal("80.00"), activo=True
        )
        cls.ficha_pagada = Ficha.objects.create(
            referencia="270125059812015",
            codigo="PAGADA123456",
            alumno=cls.alumno,
            monto=Decimal("80.00"),
            creada_por=cls.sec,
            vence=fin_de(date(2027, 1, 31)),
        )
        RenglonFicha.objects.create(
            ficha=cls.ficha_pagada,
            concepto=cls.concepto,
            cantidad=1,
            precio=Decimal("80.00"),
        )
        cls.pago = Pago.objects.create(
            ficha=cls.ficha_pagada,
            fecha=date(2027, 1, 10),
            monto=Decimal("80.00"),
            clave="SPEI01",
            confirmado_por=cls.caja,
        )
        ReciboOficial.objects.create(
            pago=cls.pago,
            folio="UADEC-77",
            pdf=b"%PDF-1.4 recibo",
            guardado_por=cls.caja,
        )
        FotoTicket.objects.create(ficha=cls.ficha_pagada, imagen=b"\xff\xd8\xffticket")

        cls.ficha_pendiente = Ficha.objects.create(
            referencia="270125059812023",
            codigo="PENDIENTE123",
            alumno=cls.alumno,
            monto=Decimal("80.00"),
            creada_por=cls.sec,
            vence=fin_de(date(2027, 1, 31)),
        )
        RenglonFicha.objects.create(
            ficha=cls.ficha_pendiente,
            concepto=cls.concepto,
            cantidad=1,
            precio=Decimal("80.00"),
        )

        cls.proveedor = Tercero.objects.create(
            nombre="Proveedor Test", rfc="PTR010101AAA", es_proveedor=True
        )
        cls.orden = Orden.objects.create(
            proveedor=cls.proveedor,
            creada_por=cls.conta,
            autorizada=timezone.now(),
            autorizada_por=cls.admin,
        )
        cls.producto = Concepto.objects.create(
            nombre="Tóner",
            unidad="pza",
            activo=False,
            se_compra=True,
        )
        Renglon.objects.create(
            orden=cls.orden,
            producto=cls.producto,
            nombre="Tóner",
            cantidad=1,
            unidad="pza",
            costo=Decimal("100.00"),
        )
        cls.factura = Factura.objects.create(
            orden=cls.orden,
            folio="F-1",
            folio_fiscal="UUID-FACT-1",
            metodo="PPD",
            fecha=date(2027, 1, 10),
            total=Decimal("116.00"),
            archivo=b"%PDF-1.4 factura",
            xml=b"<cfdi:Comprobante/>",
            vigencia=b"%PDF-1.4 sat",
            guardada_por=cls.conta,
            verificada=timezone.now(),
            verificada_por=cls.conta,
        )
        cls.complemento = Complemento.objects.create(
            folio_fiscal="UUID-COMP-1",
            xml=b"<pago20:Pagos/>",
            archivo=b"%PDF-1.4 comp",
            guardado_por=cls.conta,
        )
        Egreso.objects.create(
            orden=cls.orden,
            factura=cls.factura,
            complemento=cls.complemento,
            fecha=date(2027, 1, 10),
            monto=Decimal("116.00"),
            medio=Egreso.Medio.TRANSFERENCIA,
            clave="EGR01",
            archivo=b"%PDF-1.4 pago",
            pagado_por=cls.conta,
        )

    def setUp(self):
        EstadoModulo.objects.update_or_create(clave="pagos", defaults={"activo": True})

    def cliente(self, usuario):
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def test_nombre_seguro_evita_rutas(self):
        self.assertEqual(_nombre_seguro("../../etc/passwd"), "etc_passwd")
        self.assertEqual(_nombre_seguro(".."), "archivo")
        self.assertEqual(_nombre_seguro("OC-0001"), "OC-0001")

    def test_zip_auditoria_con_y_sin_compras_y_permisos(self):
        url = "/api/pagos/auditoria.zip?desde=2027-01-01&hasta=2027-01-31"
        self.assertEqual(self.cliente(self.sec).get(url).status_code, 403)

        dia = {"fecha": date(2027, 1, 12), "orden": 0, "subido_por": self.conta}
        Deposito.objects.create(monto=30, **dia)
        Deposito.objects.create(monto=20, concepto="Apoyo", **dia)
        devuelto = Deposito.objects.create(
            monto=10, apartado="por_devolver", nota="A Ana", **dia
        )
        Salida.objects.create(
            monto=10, devuelve=devuelto, **{**dia, "fecha": date(2027, 1, 15)}
        )

        EstadoModulo.objects.update_or_create(
            clave="compras", defaults={"activo": False}
        )
        r_caja = self.cliente(self.caja).get(url)
        self.assertEqual(r_caja.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(r_caja.content)) as zf:
            nombres = set(zf.namelist())
            wb = openpyxl.load_workbook(io.BytesIO(zf.read("indice.xlsx")))
            self.assertEqual(wb.sheetnames, HOJAS)
            filas = list(wb["Depósitos sin ficha"].values)[1:]
            self.assertEqual(
                [(f[1], f[3], f[4]) for f in filas],
                [
                    ("30.00", "Por conciliar", None),
                    ("20.00", "Apoyo", None),
                    ("10.00", "Por devolver: A Ana", "2027-01-15"),
                ],
            )
            carpeta = "ingresos/2027-01-10_270125059812015"
            self.assertIn(f"{carpeta}/ficha-270125059812015.pdf", nombres)
            self.assertIn(f"{carpeta}/recibo-UADEC-77.pdf", nombres)
            self.assertIn(f"{carpeta}/ticket-1.jpg", nombres)
            self.assertFalse(any(n.startswith("egresos/") for n in nombres))

        EstadoModulo.objects.update_or_create(
            clave="compras", defaults={"activo": True}
        )
        r_conta = self.cliente(self.conta).get(url)
        self.assertEqual(r_conta.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(r_conta.content)) as zf:
            nombres = set(zf.namelist())
            wb = openpyxl.load_workbook(io.BytesIO(zf.read("indice.xlsx")))
            self.assertEqual(wb.sheetnames, [*HOJAS[:2], "Egresos", *HOJAS[2:]])
            oc = self.orden.folio
            for sufijo in (
                f"orden-{oc}.pdf",
                f"factura-{self.factura.pk}.pdf",
                f"factura-{self.factura.pk}.xml",
                f"vigencia-{self.factura.pk}.pdf",
                f"complemento-{self.complemento.pk}.pdf",
                f"complemento-{self.complemento.pk}.xml",
            ):
                self.assertIn(f"egresos/{oc}/{sufijo}", nombres)

    def test_aviso_publico_muestra_cuenta_solo_si_esta_por_pagar(self):
        publico = APIClient()
        pend = publico.get(f"/api/pagos/avisos/{self.ficha_pendiente.codigo}/").data
        self.assertEqual(pend["cuenta"], CUENTA)
        pag = publico.get(f"/api/pagos/avisos/{self.ficha_pagada.codigo}/").data
        self.assertIsNone(pag["cuenta"])

        with override_settings(CUENTA={"beneficiario": "", "numero": "", "clabe": ""}):
            sin_cfg = publico.get(
                f"/api/pagos/avisos/{self.ficha_pendiente.codigo}/"
            ).data
            self.assertIsNone(sin_cfg["cuenta"])
