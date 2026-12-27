import zipfile
from datetime import timedelta
from io import BytesIO

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from constancias.models import Carrera, Documento, PlanEstudios, TipoDocumento
from constancias.tests import personal

RESUMEN = "/api/reportes/resumen/"
EXCEL = "/api/reportes/documentos.xlsx"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class ReportesBase(TestCase):
    """Datos y ayudas comunes (no tiene pruebas propias)."""

    @classmethod
    def setUpTestData(cls):
        carrera = Carrera.objects.create(nombre="IMTC", siglas="IMTC")
        PlanEstudios.objects.create(carrera=carrera, clave="A34", duracion_semestres=9)
        otra = Carrera.objects.create(nombre="IAS", siglas="IAS")
        PlanEstudios.objects.create(carrera=otra, clave="B1", duracion_semestres=9)
        cls.tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Constancia", cuerpo="{nombre}"
        )
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec1 = personal("sec1", password="x", first_name="Ana", last_name="López")
        cls.sec2 = personal("sec2", password="x")

    def cliente(self, usuario=None):
        client = APIClient()
        if usuario:
            client.force_authenticate(usuario)
        return client

    def emitir(self, usuario, pago="pagado", carrera="IMTC", plan="A34", tipo=None):
        r = self.cliente(usuario).post(
            "/api/documentos/",
            {
                "alumno": {
                    "matricula": f"{Documento.objects.count() + 1:07d}",
                    "nombre": "juan perez",
                    "carrera": carrera,
                    "plan": plan,
                },
                "tipo": (tipo or self.tipo).pk,
                "campos": {},
                "estado_pago": pago,
                "recibo": "R-1" if pago == "pagado" else "",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        return Documento.objects.get(folio=r.data["folio"])

    def resumen(self, usuario=None, **params):
        return self.cliente(usuario or self.admin).get(RESUMEN, params)


class ResumenTest(ReportesBase):
    # --- acceso -------------------------------------------------------
    def test_los_reportes_son_solo_del_administrador(self):
        for url in (RESUMEN, EXCEL):
            self.assertEqual(self.cliente().get(url).status_code, 401, url)
            self.assertEqual(self.cliente(self.sec1).get(url).status_code, 403, url)
            self.assertEqual(self.cliente(self.admin).get(url).status_code, 200, url)

    # --- resumen ------------------------------------------------------
    def test_resumen_sin_documentos_viene_en_ceros(self):
        r = self.resumen()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            (r.data["total"], r.data["vigentes"], r.data["cancelados"]), (0, 0, 0)
        )
        self.assertEqual([p["total"] for p in r.data["por_pago"]], [0, 0, 0, 0])
        self.assertEqual(r.data["por_tipo"], [])

    def test_resumen_cuenta_por_pago_tipo_emisor_y_carrera(self):
        self.emitir(self.sec1, "pagado")
        self.emitir(self.sec1, "pendiente")
        self.emitir(self.sec2, "beca", carrera="IAS", plan="B1")
        cancelado = self.emitir(self.sec2, "pendiente")
        r = self.cliente(self.admin).post(
            f"/api/documentos/{cancelado.folio}/cancelar/",
            {"motivo": "error"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)

        datos = self.resumen().data
        self.assertEqual(datos["total"], 4)
        self.assertEqual(datos["vigentes"], 3)
        self.assertEqual(datos["cancelados"], 1)
        # El pago solo cuenta los vigentes: el cancelado «No pagado» no estorba.
        pagos = {p["clave"]: p["total"] for p in datos["por_pago"]}
        self.assertEqual(pagos, {"pagado": 1, "pendiente": 1, "beca": 1, "gratis": 0})
        self.assertEqual(
            datos["por_tipo"],
            [{"nombre": "Constancia", "total": 4, "cancelados": 1}],
        )
        emisores = {
            e["nombre"]: (e["total"], e["cancelados"]) for e in datos["por_emisor"]
        }
        self.assertEqual(emisores, {"Ana López": (2, 0), "sec2": (2, 1)})
        carreras = {c["nombre"]: c["total"] for c in datos["por_carrera"]}
        self.assertEqual(carreras, {"IMTC": 2, "IAS": 1})

    def test_resumen_no_trae_montos(self):
        self.emitir(self.sec1)
        texto = str(self.resumen().data).lower()
        # «Sin costo» es un estado de pago, no una cantidad.
        for palabra in ("monto", "cobrado", "importe", "$"):
            self.assertNotIn(palabra, texto)

    def test_el_periodo_incluye_el_primero_y_el_ultimo_dia(self):
        hoy = timezone.localdate()
        viejo = self.emitir(self.sec1)
        medio = self.emitir(self.sec1)
        nuevo = self.emitir(self.sec1)
        hora = timezone.localtime().replace(hour=12)  # mediodía local, no UTC
        for doc, dias in ((viejo, 10), (medio, 5)):
            Documento.objects.filter(pk=doc.pk).update(
                fecha=hora - timedelta(days=dias)
            )
        Documento.objects.filter(pk=nuevo.pk).update(fecha=timezone.now())

        def total(**params):
            return self.resumen(**params).data["total"]

        self.assertEqual(total(), 3)
        self.assertEqual(total(desde=(hoy - timedelta(days=5)).isoformat()), 2)
        self.assertEqual(total(hasta=(hoy - timedelta(days=5)).isoformat()), 2)
        dia = (hoy - timedelta(days=5)).isoformat()
        self.assertEqual(total(desde=dia, hasta=dia), 1)
        self.assertEqual(total(desde=hoy.isoformat(), hasta=hoy.isoformat()), 1)
        self.assertEqual(total(desde=(hoy + timedelta(days=1)).isoformat()), 0)

    def test_la_serie_va_por_dia_con_ceros_en_los_dias_sin_documentos(self):
        hoy = timezone.localdate()
        doc = self.emitir(self.sec1)
        self.emitir(self.sec1)
        hora = timezone.localtime().replace(hour=12)  # mediodía local, no UTC
        Documento.objects.filter(pk=doc.pk).update(fecha=hora - timedelta(days=2))
        desde = (hoy - timedelta(days=3)).isoformat()
        serie = self.resumen(desde=desde, hasta=hoy.isoformat()).data["serie"]
        self.assertEqual(serie["agrupar"], "dia")
        self.assertEqual([p["total"] for p in serie["puntos"]], [0, 1, 0, 1])
        self.assertEqual(serie["puntos"][0]["fecha"], desde)
        self.assertEqual(serie["puntos"][-1]["fecha"], hoy.isoformat())

    def test_sin_fechas_la_serie_empieza_en_el_primer_documento(self):
        doc = self.emitir(self.sec1)
        hora = timezone.localtime().replace(hour=12)  # mediodía local, no UTC
        Documento.objects.filter(pk=doc.pk).update(fecha=hora - timedelta(days=4))
        serie = self.resumen().data["serie"]
        self.assertEqual(serie["agrupar"], "dia")
        self.assertEqual(len(serie["puntos"]), 5)
        self.assertEqual(serie["puntos"][0]["total"], 1)

    def test_un_periodo_largo_se_agrupa_por_mes(self):
        doc = self.emitir(self.sec1)
        self.emitir(self.sec1)
        Documento.objects.filter(pk=doc.pk).update(
            fecha=timezone.now() - timedelta(days=200)
        )
        serie = self.resumen().data["serie"]
        self.assertEqual(serie["agrupar"], "mes")
        self.assertTrue(all(p["fecha"].endswith("-01") for p in serie["puntos"]))
        self.assertEqual(sum(p["total"] for p in serie["puntos"]), 2)
        self.assertGreaterEqual(len(serie["puntos"]), 6)

    def test_la_serie_sin_documentos_ni_fechas_viene_vacia(self):
        self.assertEqual(self.resumen().data["serie"], {"agrupar": "dia", "puntos": []})

    def test_el_resumen_repite_el_periodo_pedido(self):
        r = self.resumen(desde="2026-01-01", hasta="2026-01-31", tipo=self.tipo.pk)
        self.assertEqual(r.data["desde"], "2026-01-01")
        self.assertEqual(r.data["hasta"], "2026-01-31")
        self.assertEqual(r.data["tipo"], self.tipo.pk)
        sin = self.resumen().data
        self.assertEqual((sin["desde"], sin["hasta"], sin["tipo"]), (None, None, None))

    def test_filtra_por_tipo(self):
        otro = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Otro", cuerpo="{nombre}"
        )
        self.emitir(self.sec1)
        self.emitir(self.sec1, tipo=otro)
        self.emitir(self.sec1, tipo=otro)
        self.assertEqual(self.resumen().data["total"], 3)
        self.assertEqual(self.resumen(tipo=otro.pk).data["total"], 2)
        self.assertEqual(self.resumen(tipo=self.tipo.pk).data["total"], 1)

    def test_filtros_invalidos_se_rechazan(self):
        casos = [
            {"desde": "ayer"},
            {"hasta": "2026-13-45"},
            {"desde": "2026-02-01", "hasta": "2026-01-01"},
            {"desde": "0001-01-01", "hasta": "9999-12-31"},
            {"tipo": "9999"},
            {"tipo": "abc"},
        ]
        for params in casos:
            for url in (RESUMEN, EXCEL):
                r = self.cliente(self.admin).get(url, params)
                self.assertEqual(r.status_code, 400, (url, params))

    def test_filtros_vacios_se_ignoran(self):
        self.emitir(self.sec1)
        r = self.resumen(desde="", hasta="", tipo="")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["total"], 1)


class ExcelTest(ReportesBase):
    def libro(self, **params):
        r = self.cliente(self.admin).get(EXCEL, params)
        self.assertEqual(r.status_code, 200)
        return r, load_workbook(BytesIO(r.content))

    def test_la_descarga_es_un_xlsx_con_dos_hojas(self):
        self.emitir(self.sec1)
        r, libro = self.libro()
        self.assertEqual(r["Content-Type"], XLSX)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertIn(".xlsx", r["Content-Disposition"])
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertEqual(libro.sheetnames, ["Resumen", "Documentos"])

    def test_el_nombre_del_archivo_lleva_el_periodo(self):
        r, _ = self.libro(desde="2026-12-01", hasta="2026-12-31")
        self.assertIn("documentos_2026-12-01_2026-12-31.xlsx", r["Content-Disposition"])
        r, _ = self.libro()
        self.assertIn('filename="documentos.xlsx"', r["Content-Disposition"])

    def test_la_hoja_de_documentos_tiene_una_fila_por_documento(self):
        a = self.emitir(self.sec1, "pagado")
        b = self.emitir(self.sec2, "pendiente", carrera="IAS", plan="B1")
        self.cliente(self.admin).post(
            f"/api/documentos/{b.folio}/cancelar/",
            {"motivo": "duplicado"},
            format="json",
        )
        _, libro = self.libro()
        filas = list(libro["Documentos"].iter_rows(values_only=True))
        self.assertEqual(
            filas[0][:5], ("Folio", "Fecha", "Tipo", "Matrícula / expediente", "Nombre")
        )
        self.assertEqual(len(filas), 3)
        por_folio = {fila[0]: fila for fila in filas[1:]}
        fila_a, fila_b = por_folio[a.folio], por_folio[b.folio]
        self.assertEqual(fila_a[2], "Constancia")
        self.assertEqual(fila_a[4], "JUAN PEREZ")
        self.assertEqual(fila_a[5:9], ("IMTC", "A34", "Pagado", "R-1"))
        self.assertEqual(fila_a[10:12], ("Ana López", "Vigente"))
        self.assertEqual(fila_b[7], "No pagado")
        self.assertEqual(fila_b[10:13], ("sec2", "Cancelado", "duplicado"))

    def test_solo_incluye_el_periodo_pedido(self):
        viejo = self.emitir(self.sec1)
        nuevo = self.emitir(self.sec1)
        Documento.objects.filter(pk=viejo.pk).update(
            fecha=timezone.now() - timedelta(days=40)
        )
        desde = (timezone.localdate() - timedelta(days=7)).isoformat()
        _, libro = self.libro(desde=desde)
        folios = [
            f[0] for f in libro["Documentos"].iter_rows(min_row=2, values_only=True)
        ]
        self.assertEqual(folios, [nuevo.folio])

    def test_la_hoja_resumen_repite_los_conteos(self):
        self.emitir(self.sec1, "pagado")
        self.emitir(self.sec1, "beca")
        _, libro = self.libro(tipo=self.tipo.pk)
        celdas = [
            valor
            for fila in libro["Resumen"].iter_rows(values_only=True)
            for valor in fila
            if valor is not None
        ]
        self.assertIn("Tipo: Constancia", celdas)
        self.assertIn("Emitidos", celdas)
        self.assertIn("Por quien emitió", celdas)
        self.assertIn("Beca", celdas)

    def test_la_hoja_resumen_dice_el_periodo_en_palabras(self):
        casos = [
            ({}, "Periodo: todos los documentos"),
            ({"desde": "2026-12-01"}, "Periodo: desde el 01/12/2026"),
            ({"hasta": "2026-12-31"}, "Periodo: hasta el 31/12/2026"),
            (
                {"desde": "2026-12-01", "hasta": "2026-12-31"},
                "Periodo: del 01/12/2026 al 31/12/2026",
            ),
        ]
        for params, esperado in casos:
            _, libro = self.libro(**params)
            self.assertEqual(libro["Resumen"]["A2"].value, esperado)

    def test_sin_documentos_el_libro_sigue_siendo_valido(self):
        _, libro = self.libro()
        self.assertEqual(libro["Documentos"].max_row, 1)

    def test_lo_que_escribe_la_gente_nunca_es_una_formula(self):
        doc = self.emitir(self.sec1)
        for peligro in ('=HYPERLINK("http://malo.example","clic")', "+1+1", "@SUMA(1)"):
            Documento.objects.filter(pk=doc.pk).update(observaciones=peligro)
            r, libro = self.libro()
            celda = libro["Documentos"]["J2"]
            self.assertEqual(celda.value, peligro)
            self.assertEqual(celda.data_type, "s", peligro)
            with zipfile.ZipFile(BytesIO(r.content)) as zf:
                for nombre in zf.namelist():
                    if nombre.startswith("xl/worksheets/"):
                        self.assertNotIn(b"<f>", zf.read(nombre), nombre)

    def test_caracteres_de_control_no_rompen_la_descarga(self):
        doc = self.emitir(self.sec1)
        # Postgres no admite el carácter NUL en un texto (la API tampoco lo deja pasar).
        sucio = "a\x07bc" if connection.vendor == "postgresql" else "a\x07b\x00c"
        Documento.objects.filter(pk=doc.pk).update(observaciones=sucio)
        _, libro = self.libro()
        self.assertEqual(libro["Documentos"]["J2"].value, "abc")
