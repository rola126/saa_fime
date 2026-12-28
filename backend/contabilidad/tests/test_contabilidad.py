"""Pruebas del módulo de Contabilidad de la FIME."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from compras import conciliacion as compras_conc
from compras.models import Egreso, Orden, Salida
from constancias.models import Permisos
from contabilidad.models import (
    CentroCosto,
    CierreMensual,
    ClasificacionOrden,
    GastoDirecto,
    Rubro,
)
from pagos.models import Concepto, Ficha, Pago, Renglon, Tercero, TipoPersona

User = get_user_model()


class ContabilidadAPITest(TestCase):
    """Reglas, separación de funciones, conciliación, PDF, Excel y cierres."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="admin_ct", password="x", is_staff=True
        )
        cls.conta = User.objects.create_user(
            username="conta_ct", password="x", first_name="Laura", last_name="Diaz"
        )
        Permisos.objects.create(
            usuario=cls.conta,
            usa_contabilidad=True,
            maneja_contabilidad=True,
            autoriza_contabilidad=True,  # incluso teniéndolo, no aprueba lo propio
            usa_pagos=True,
            ve_cuentas=True,
            usa_compras=True,
        )
        cls.autoriza = User.objects.create_user(
            username="secadm_ct", password="x", first_name="Carlos", last_name="Vega"
        )
        Permisos.objects.create(
            usuario=cls.autoriza,
            usa_contabilidad=True,
            autoriza_contabilidad=True,
        )
        cls.lector = User.objects.create_user(username="lector_ct", password="x")
        Permisos.objects.create(usuario=cls.lector, usa_contabilidad=True)
        cls.sin_permiso = User.objects.create_user(username="nada_ct", password="x")

        cls.rubro_ing = Rubro.objects.get(codigo="4100")
        cls.rubro_mat = Rubro.objects.get(codigo="5100")
        cls.rubro_srv = Rubro.objects.get(codigo="5300")
        cls.rubro_com = Rubro.objects.get(codigo="5400")
        cls.centro_dir = CentroCosto.objects.get(clave="DIR")
        cls.centro_labs = CentroCosto.objects.get(clave="LABS")

    def _encender(self, *claves: str):
        for clave in claves:
            EstadoModulo.objects.update_or_create(
                clave=clave, defaults={"activo": True}
            )

    def _cli(self, usuario) -> APIClient:
        cli = APIClient()
        token = str(RefreshToken.for_user(usuario).access_token)
        cli.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cli

    def test_siembra_rubros_y_centros_iniciales(self):
        self.assertGreaterEqual(Rubro.objects.count(), 9)
        self.assertGreaterEqual(CentroCosto.objects.count(), 6)
        self.assertTrue(Rubro.objects.filter(codigo="5400").exists())
        self.assertTrue(CentroCosto.objects.filter(clave="TALLERES").exists())

    def test_modulo_apagado_y_permisos_con_jwt(self):
        EstadoModulo.objects.update_or_create(
            clave="contabilidad", defaults={"activo": False}
        )
        self.assertEqual(
            self._cli(self.admin).get("/api/contabilidad/estado/").status_code, 403
        )
        self._encender("contabilidad")
        self.assertEqual(
            self._cli(self.sin_permiso).get("/api/contabilidad/estado/").status_code,
            403,
        )
        self.assertEqual(
            self._cli(self.lector).get("/api/contabilidad/estado.xlsx").status_code,
            403,
        )
        self.assertEqual(
            self._cli(self.lector)
            .post(
                "/api/contabilidad/rubros/",
                {"codigo": "5999", "nombre": "X", "tipo": "egreso"},
                format="json",
            )
            .status_code,
            403,
        )

    def test_no_efectivo_separacion_funciones_uuid_y_comprobante_pdf(self):
        self._encender("contabilidad")
        hoy = timezone.localdate()
        cli_c = self._cli(self.conta)
        cli_a = self._cli(self.autoriza)

        # No admite efectivo
        r_ef = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "servicio",
                "rubro": self.rubro_srv.pk,
                "fecha": str(hoy),
                "monto": "500.00",
                "medio": "efectivo",
                "descripcion": "Pago prohibido",
                "beneficiario": "Proveedor X",
            },
            format="json",
        )
        self.assertEqual(r_ef.status_code, 400)

        # Servicio registrado por contabilidad queda pendiente
        g1 = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "servicio",
                "rubro": self.rubro_srv.pk,
                "centro": self.centro_dir.pk,
                "fecha": str(hoy),
                "monto": "1200.00",
                "medio": "transferencia",
                "descripcion": "Internet anual",
                "beneficiario": "Telmex",
                "folio_fiscal": "aaaabbbb-1111-2222-3333-444455556666",
            },
            format="json",
        )
        self.assertEqual(g1.status_code, 201, g1.data)
        self.assertEqual(g1.data["estado"], "pendiente")
        gid = g1.data["id"]

        # UUID duplicado -> 400
        dup = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "servicio",
                "rubro": self.rubro_srv.pk,
                "fecha": str(hoy),
                "monto": "100.00",
                "medio": "transferencia",
                "descripcion": "Duplicado",
                "beneficiario": "Telmex",
                "folio_fiscal": "AAAABBBB-1111-2222-3333-444455556666",
            },
            format="json",
        )
        self.assertEqual(dup.status_code, 400)

        # Quien lo creó NO puede autorizarlo -> 403
        self.assertEqual(
            cli_c.post(f"/api/contabilidad/gastos/{gid}/aprobar/").status_code, 403
        )
        # Otra persona con autoriza_contabilidad sí
        aprob = cli_a.post(f"/api/contabilidad/gastos/{gid}/aprobar/")
        self.assertEqual(aprob.status_code, 200)
        self.assertEqual(aprob.data["estado"], "autorizado")

        # Rechaza PDF falso y acepta PDF real con no-store
        falso = SimpleUploadedFile(
            "fake.pdf", b"NOT_A_PDF", content_type="application/pdf"
        )
        self.assertEqual(
            cli_c.post(
                f"/api/contabilidad/gastos/{gid}/comprobante/",
                {"archivo": falso},
                format="multipart",
            ).status_code,
            400,
        )
        real = SimpleUploadedFile(
            "factura_telmex.pdf",
            b"%PDF-1.4\n%ok\n",
            content_type="application/pdf",
        )
        up = cli_c.post(
            f"/api/contabilidad/gastos/{gid}/comprobante/",
            {"archivo": real},
            format="multipart",
        )
        self.assertEqual(up.status_code, 200)
        self.assertTrue(up.data["con_comprobante"])
        dl = self._cli(self.lector).get(f"/api/contabilidad/gastos/{gid}/comprobante/")
        self.assertEqual(dl.status_code, 200)
        self.assertTrue(dl.content.startswith(b"%PDF-"))
        self.assertEqual(dl["Cache-Control"], "private, no-store")

    def test_comision_conciliacion_salidas_y_entradas_y_salidas(self):
        self._encender("contabilidad", "pagos", "compras")
        hoy = timezone.localdate()
        cli_c = self._cli(self.conta)

        salida = Salida.objects.create(
            fecha=hoy,
            monto=Decimal("250.00"),
            descripcion="COMISION MANEJO CUENTA",
            orden=1,
            archivo="edo.xlsx",
            subido_por=self.admin,
        )
        # Comisión queda autorizada directamente
        com = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "comision",
                "rubro": self.rubro_com.pk,
                "centro": self.centro_dir.pk,
                "fecha": str(hoy),
                "monto": "250.00",
                "medio": "cargo_banco",
                "descripcion": "Comisión mensual Banorte",
                "beneficiario": "Banorte",
            },
            format="json",
        )
        self.assertEqual(com.status_code, 201)
        self.assertEqual(com.data["estado"], "autorizado")
        cid = com.data["id"]

        conc = cli_c.post(
            f"/api/contabilidad/gastos/{cid}/conciliar-salida/",
            {"salida": salida.pk},
            format="json",
        )
        self.assertEqual(conc.status_code, 200)
        self.assertTrue(conc.data["conciliado"])

        # Entradas y salidas refleja la comisión en _salio y cuadra con banco
        eys = cli_c.get(f"/api/pagos/entradas-y-salidas/?desde={hoy}&hasta={hoy}")
        self.assertEqual(eys.status_code, 200)
        self.assertEqual(eys.data["salio"]["total"], "250.00")
        self.assertEqual(eys.data["salio"]["por_conciliar"]["total"], "0.00")
        self.assertEqual(
            eys.data["salio"]["de_que"][0]["nombre"], "Comisiones bancarias"
        )

        # Deshacer desde compras.conciliacion libera también GastoDirecto
        salida.refresh_from_db()
        compras_conc.deshacer(salida)
        gd = GastoDirecto.objects.get(pk=cid)
        salida.refresh_from_db()
        self.assertIsNone(gd.salida_id)
        self.assertIsNone(salida.conciliado)

        # Volver a conciliar y anular gasto -> libera la salida
        cli_c.post(
            f"/api/contabilidad/gastos/{cid}/conciliar-salida/",
            {"salida": salida.pk},
            format="json",
        )
        self.assertEqual(
            self._cli(self.autoriza)
            .post(
                f"/api/contabilidad/gastos/{cid}/anular/",
                {"motivo": "Duplicada"},
                format="json",
            )
            .status_code,
            200,
        )
        salida.refresh_from_db()
        self.assertIsNone(salida.conciliado)

    def test_clasificacion_reporte_cierre_pdf_excel_tablero_y_vaciar(self):
        self._encender("contabilidad", "pagos", "compras", "tablero")
        hoy = timezone.localdate()
        cli_c = self._cli(self.conta)
        cli_a = self._cli(self.autoriza)

        concepto = Concepto.objects.create(
            clave=91,
            nombre="Cuota prueba CT",
            precio=Decimal("1000.00"),
            para=[TipoPersona.EXTERNO],
            activo=True,
        )
        cliente = Tercero.objects.create(nombre="Cliente CT", es_proveedor=True)
        ficha = Ficha.objects.create(
            tercero=cliente,
            tipo=TipoPersona.EXTERNO,
            referencia="202691000001015",
            monto=Decimal("1000.00"),
            vence=timezone.now() + timedelta(days=3),
            creada_por=self.admin,
        )
        Renglon.objects.create(
            ficha=ficha, concepto=concepto, cantidad=1, precio=Decimal("1000.00")
        )
        Pago.objects.create(
            ficha=ficha,
            fecha=hoy,
            monto=Decimal("1000.00"),
            clave="KEYCT1",
            confirmado_por=self.admin,
        )

        orden = Orden.objects.create(
            proveedor=cliente,
            creada_por=self.admin,
            autorizada=timezone.now(),
            autorizada_por=self.admin,
        )
        Egreso.objects.create(
            orden=orden,
            fecha=hoy,
            monto=Decimal("300.00"),
            medio=Egreso.Medio.TRANSFERENCIA,
            clave="EGRCT1",
            pagado_por=self.admin,
        )

        # Clasificar concepto y orden
        self.assertEqual(
            cli_c.post(
                "/api/contabilidad/clasificacion/concepto/",
                {"concepto": concepto.pk, "rubro": self.rubro_ing.pk},
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(
            cli_c.post(
                "/api/contabilidad/clasificacion/orden/",
                {
                    "orden": orden.pk,
                    "rubro": self.rubro_mat.pk,
                    "centro": self.centro_labs.pk,
                },
                format="json",
            ).status_code,
            200,
        )
        # Gasto directo de comisión (100.00)
        gd = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "comision",
                "rubro": self.rubro_com.pk,
                "centro": self.centro_dir.pk,
                "fecha": str(hoy),
                "monto": "100.00",
                "medio": "cargo_banco",
                "descripcion": "Comisión SPEI",
                "beneficiario": "Banorte",
            },
            format="json",
        )
        self.assertEqual(gd.status_code, 201)

        rep = cli_c.get(f"/api/contabilidad/estado/?desde={hoy}&hasta={hoy}")
        self.assertEqual(rep.status_code, 200)
        self.assertEqual(rep.data["ingresos_total"], "1000.00")
        self.assertEqual(rep.data["egresos_compras"], "300.00")
        self.assertEqual(rep.data["egresos_directos"], "100.00")
        self.assertEqual(rep.data["resultado_neto"], "600.00")

        # PDF y Excel sin caché
        pdf = cli_c.get(f"/api/contabilidad/estado.pdf?desde={hoy}&hasta={hoy}")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertEqual(pdf["Cache-Control"], "private, no-store")

        xls = cli_c.get(f"/api/contabilidad/estado.xlsx?desde={hoy}&hasta={hoy}")
        self.assertEqual(xls.status_code, 200)
        self.assertEqual(xls["Cache-Control"], "private, no-store")

        # Cierre mensual bloquea nuevas capturas; reapertura las vuelve a permitir
        cierre = cli_c.post(
            "/api/contabilidad/cierres/cerrar/",
            {"anio": hoy.year, "mes": hoy.month, "notas": "Cierre prueba"},
            format="json",
        )
        self.assertEqual(cierre.status_code, 201)
        self.assertEqual(cierre.data["resultado_neto"], "600.00")

        bloq = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "comision",
                "rubro": self.rubro_com.pk,
                "fecha": str(hoy),
                "monto": "10.00",
                "medio": "cargo_banco",
                "descripcion": "Bloqueado",
                "beneficiario": "Banorte",
            },
            format="json",
        )
        self.assertEqual(bloq.status_code, 400)

        reab = cli_a.post(
            f"/api/contabilidad/cierres/{cierre.data['id']}/reabrir/",
            {"motivo": "Ajuste de factura"},
            format="json",
        )
        self.assertEqual(reab.status_code, 200)
        self.assertEqual(reab.data["estado"], "reabierto")

        # Buscador universal y Tablero + PDF
        busq = cli_c.get(f"/api/buscar/?q={gd.data['folio']}")
        self.assertIn("Contabilidad", [x["grupo"] for x in busq.data["resultados"]])
        tab = self._cli(self.admin).get(
            f"/api/tablero/resumen/?desde={hoy}&hasta={hoy}"
        )
        self.assertEqual(
            tab.data["secciones"]["contabilidad"]["resultado_neto"], "600.00"
        )
        tab_pdf = self._cli(self.admin).get(
            f"/api/tablero/informe.pdf?desde={hoy}&hasta={hoy}"
        )
        self.assertTrue(tab_pdf.content.startswith(b"%PDF-"))

        # vaciar_documentos borra gastos, clasificaciones de orden y cierres;
        # conserva rubros y centros de costo.
        antes_rubros = Rubro.objects.count()
        antes_centros = CentroCosto.objects.count()
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertEqual(GastoDirecto.objects.count(), 0)
        self.assertEqual(ClasificacionOrden.objects.count(), 0)
        self.assertEqual(CierreMensual.objects.count(), 0)
        self.assertEqual(Rubro.objects.count(), antes_rubros)
        self.assertEqual(CentroCosto.objects.count(), antes_centros)

    def test_conciliacion_manual_gasto_directo(self):
        self._encender("contabilidad", "pagos", "compras")
        hoy = timezone.localdate()
        cli_c = self._cli(self.conta)
        cli_a = self._cli(self.autoriza)

        com = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "comision",
                "rubro": self.rubro_com.pk,
                "centro": self.centro_dir.pk,
                "fecha": str(hoy),
                "monto": "199.50",
                "medio": "cargo_banco",
                "descripcion": "Comisión SPEI manual",
                "beneficiario": "Banorte",
            },
            format="json",
        )
        self.assertEqual(com.status_code, 201)
        cid = com.data["id"]

        # Fecha anterior al gasto -> 400
        bad = cli_c.post(
            f"/api/contabilidad/gastos/{cid}/conciliar-manual/",
            {"fecha": str(hoy.replace(day=1)) if hoy.day > 1 else "2020-01-01"},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)

        # Conciliar manual OK
        ok = cli_c.post(
            f"/api/contabilidad/gastos/{cid}/conciliar-manual/",
            {"fecha": str(hoy), "descripcion": "Cargo visto en estado"},
            format="json",
        )
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertTrue(ok.data["conciliado"])
        sid = ok.data["salida"]
        self.assertEqual(Salida.objects.get(pk=sid).archivo, "manual-directo")

        # Desconciliar borra la salida manual-directo
        des = cli_c.post(
            f"/api/contabilidad/gastos/{cid}/desconciliar-salida/",
            {},
            format="json",
        )
        self.assertEqual(des.status_code, 200)
        self.assertFalse(des.data["conciliado"])
        self.assertFalse(Salida.objects.filter(pk=sid).exists())

        # Volver a conciliar manual y anular -> también borra la salida manual-directo
        ok2 = cli_c.post(
            f"/api/contabilidad/gastos/{cid}/conciliar-manual/",
            {"fecha": str(hoy)},
            format="json",
        )
        self.assertEqual(ok2.status_code, 200)
        sid2 = ok2.data["salida"]
        anu = cli_a.post(
            f"/api/contabilidad/gastos/{cid}/anular/",
            {"motivo": "Error de captura"},
            format="json",
        )
        self.assertEqual(anu.status_code, 200)
        self.assertFalse(Salida.objects.filter(pk=sid2).exists())

        # Mes cerrado bloquea conciliación manual
        from contabilidad.models import CierreMensual

        com2 = cli_c.post(
            "/api/contabilidad/gastos/",
            {
                "tipo": "comision",
                "rubro": self.rubro_com.pk,
                "centro": self.centro_dir.pk,
                "fecha": str(hoy),
                "monto": "50.00",
                "medio": "cargo_banco",
                "descripcion": "Comisión cerrada",
                "beneficiario": "Banorte",
            },
            format="json",
        )
        CierreMensual.objects.create(
            anio=hoy.year,
            mes=hoy.month,
            estado=CierreMensual.Estado.CERRADO,
            cerrado_por=self.conta,
        )
        cerrado = cli_c.post(
            f"/api/contabilidad/gastos/{com2.data['id']}/conciliar-manual/",
            {"fecha": str(hoy)},
            format="json",
        )
        self.assertEqual(cerrado.status_code, 400)
