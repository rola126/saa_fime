import io
from datetime import date
from importlib import import_module
from unittest import mock

from django.apps import apps
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from constancias import plantillas
from constancias.models import CampoTipo, Documento, TipoDocumento
from constancias.pdf import render_cuerpo
from constancias.periodos import periodo_escolar
from constancias.serializers import detalles_de
from constancias.tests.test_gestion import GestionBase

M = import_module("constancias.migrations.0017_campo_periodo_escolar")
T = CampoTipo.Tipo
ETIQUETA = "Periodo escolar (se calcula con la fecha de expedición)"


class PeriodoEscolarTest(SimpleTestCase):
    def test_de_enero_a_junio_es_enero_junio_del_mismo_anio(self):
        for dia in (date(2026, 1, 1), date(2026, 3, 15), date(2026, 6, 30)):
            self.assertEqual(periodo_escolar(dia), "Enero – junio 2026", dia)

    def test_de_agosto_a_diciembre_es_agosto_diciembre_del_mismo_anio(self):
        for dia in (date(2026, 8, 1), date(2026, 10, 9), date(2026, 12, 31)):
            self.assertEqual(periodo_escolar(dia), "Agosto – diciembre 2026", dia)

    def test_julio_de_vacaciones_cuenta_con_el_semestre_que_termino(self):
        self.assertEqual(periodo_escolar(date(2026, 7, 1)), "Enero – junio 2026")
        self.assertEqual(periodo_escolar(date(2026, 7, 31)), "Enero – junio 2026")

    def test_usa_el_anio_de_la_fecha(self):
        self.assertEqual(periodo_escolar(date(2025, 12, 31)), "Agosto – diciembre 2025")
        self.assertEqual(periodo_escolar(date(2027, 1, 1)), "Enero – junio 2027")


class EmitirConPeriodoTest(GestionBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.tipo.cuerpo = "{nombre} cursa {periodo}, semestre {semestre}."
        cls.tipo.save()
        CampoTipo.objects.create(
            tipo_documento=cls.tipo, clave="periodo", etiqueta=ETIQUETA, tipo=T.PERIODO,
            requerido=True, orden=0,
        )  # fmt: skip
        CampoTipo.objects.create(
            tipo_documento=cls.tipo, clave="semestre", etiqueta="Semestre",
            tipo=T.SEMESTRE, requerido=True, orden=1,
        )  # fmt: skip

    def emitir_periodo(self, usuario=None, **extra):
        campos = {"semestre": "3", **extra.pop("campos", {})}
        return self.emitir(usuario, campos=campos, **extra)

    def hoy(self, dia):
        return mock.patch(
            "constancias.serializers.timezone.localdate", return_value=dia
        )

    def test_no_hay_que_capturarlo_aunque_sea_obligatorio(self):
        r = self.emitir_periodo()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(
            Documento.objects.get().datos["periodo"],
            periodo_escolar(timezone.localdate()),
        )

    def test_emitido_de_enero_a_junio_dice_enero_junio_del_anio(self):
        with self.hoy(date(2026, 3, 10)):
            self.assertEqual(self.emitir_periodo().status_code, 201)
        self.assertEqual(Documento.objects.get().datos["periodo"], "Enero – junio 2026")

    def test_emitido_de_agosto_a_diciembre_dice_agosto_diciembre_del_anio(self):
        with self.hoy(date(2026, 10, 5)):
            self.assertEqual(self.emitir_periodo().status_code, 201)
        self.assertEqual(
            Documento.objects.get().datos["periodo"], "Agosto – diciembre 2026"
        )

    def test_lo_que_mande_el_cliente_se_ignora(self):
        with self.hoy(date(2026, 3, 10)):
            r = self.emitir_periodo(campos={"periodo": "Enero – junio 2031"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Documento.objects.get().datos["periodo"], "Enero – junio 2026")

    def test_lo_que_mande_el_cliente_no_se_valida_ni_estorba(self):
        r = self.emitir_periodo(campos={"periodo": "cualquier cosa Ł ▮"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(
            Documento.objects.get().datos["periodo"],
            periodo_escolar(timezone.localdate()),
        )

    def test_si_el_administrador_cambia_la_fecha_el_periodo_la_sigue(self):
        r = self.emitir_periodo(self.admin, fecha="2025-02-03")
        self.assertEqual(r.status_code, 201, r.data)
        doc = Documento.objects.get()
        self.assertEqual(doc.datos["periodo"], "Enero – junio 2025")
        self.assertEqual(timezone.localdate(doc.fecha), date(2025, 2, 3))

    def test_una_fecha_de_agosto_en_adelante_da_el_segundo_semestre(self):
        r = self.emitir_periodo(self.admin, fecha="2025-08-01")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(
            Documento.objects.get().datos["periodo"], "Agosto – diciembre 2025"
        )

    def test_la_hoja_y_el_detalle_lo_muestran(self):
        with self.hoy(date(2026, 10, 5)):
            self.emitir_periodo()
        doc = Documento.objects.get()
        self.assertIn("cursa Agosto – diciembre 2026", render_cuerpo(doc))
        detalle = {f["etiqueta"]: f["valor"] for f in detalles_de(doc)}
        self.assertEqual(detalle["Periodo escolar"], "Agosto – diciembre 2026")

    def test_el_dia_del_documento_y_el_del_periodo_son_el_mismo(self):
        # Pasada la medianoche el «hoy» del servidor cambia: el documento se sella
        # con el mismo día con el que se calculó el periodo.
        with self.hoy(date(2026, 6, 30)):
            self.assertEqual(self.emitir_periodo().status_code, 201)
        doc = Documento.objects.get()
        self.assertEqual(doc.datos["periodo"], "Enero – junio 2026")
        self.assertEqual(timezone.localdate(doc.fecha), date(2026, 6, 30))

    def test_un_documento_sin_campo_de_periodo_no_se_toca(self):
        sin = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Sin periodo", cuerpo="{nombre}"
        )
        r = self.emitir(tipo=sin)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertNotIn("periodo", Documento.objects.get().datos)


class PeriodoEnLosDocumentosDeFabricaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())

    def test_estudios_y_promedio_lo_calculan_la_terminacion_no_lo_pide(self):
        for nombre in ("Constancia de Estudios", "Constancia de Estudios con Promedio"):
            campo = TipoDocumento.objects.get(nombre=nombre).campos.get(clave="periodo")
            self.assertEqual(campo.tipo, T.PERIODO, nombre)
        terminacion = TipoDocumento.objects.get(
            nombre="Constancia de Terminación de Estudios"
        )
        self.assertFalse(terminacion.campos.filter(clave="periodo").exists())

    def test_las_plantillas_de_fabrica_siguen_siendo_validas(self):
        for tipo in TipoDocumento.objects.all():
            validas = {v["clave"] for v in plantillas.variables(tipo)}
            self.assertEqual(plantillas.validar_cuerpo(tipo.cuerpo, validas), [], tipo)

    def test_la_vista_previa_trae_un_periodo_de_ejemplo(self):
        tipo = TipoDocumento.objects.get(nombre="Constancia de Estudios")
        doc, _ = plantillas.comprobar(tipo)
        self.assertEqual(doc.datos["periodo"], periodo_escolar(timezone.localdate()))
        self.assertIn(doc.datos["periodo"], plantillas.texto_de_ejemplo(doc))


class CambiarElTipoDeUnCampoDePeriodoTest(GestionBase):
    def setUp(self):
        self.campo = CampoTipo.objects.create(
            tipo_documento=self.tipo, clave="periodo", etiqueta="Periodo",
            tipo=T.PERIODO, orden=0,
        )  # fmt: skip

    def cambiar(self, tipo):
        return self.api("patch", f"/campos/{self.campo.pk}/", {"tipo": tipo})

    def con_documentos(self):
        self.assertEqual(self.emitir().status_code, 201)

    def test_periodo_y_texto_se_intercambian_aunque_ya_haya_documentos(self):
        self.con_documentos()
        self.assertEqual(self.cambiar("texto").status_code, 200)
        self.assertEqual(self.cambiar("periodo").status_code, 200)

    def test_los_demas_cambios_de_tipo_siguen_bloqueados_con_documentos(self):
        self.con_documentos()
        for tipo in ("fecha", "numero", "semestre"):
            r = self.cambiar(tipo)
            self.assertEqual(r.status_code, 400, tipo)
            self.assertIn("tipo", r.data)

    def test_sin_documentos_se_cambia_a_lo_que_sea(self):
        self.assertEqual(self.cambiar("fecha").status_code, 200)

    def test_se_puede_crear_un_campo_de_periodo(self):
        r = self.api(
            "post",
            "/campos/",
            {"tipo_documento": self.tipo.pk, "clave": "ciclo", "etiqueta": "Ciclo",
             "tipo": "periodo"},
        )  # fmt: skip
        self.assertEqual(r.status_code, 201, r.data)


class MigracionDelPeriodoTest(TestCase):
    def tipo_con_periodo(self, nombre, etiqueta, valor_inicial="", requerido=False):
        tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre=nombre, cuerpo="{periodo}"
        )
        return CampoTipo.objects.create(
            tipo_documento=tipo, clave="periodo", etiqueta=etiqueta,
            tipo=T.TEXTO, requerido=requerido, valor_inicial=valor_inicial,
        )  # fmt: skip

    def test_estudios_y_promedio_pasan_a_calcularse(self):
        e = self.tipo_con_periodo(
            "Constancia de Estudios", M.ETIQUETAS["Constancia de Estudios"][0]
        )
        p = self.tipo_con_periodo(
            "Constancia de Promedio", M.ETIQUETAS["Constancia de Promedio"][0]
        )
        M.calcular_periodo(apps, None)
        for campo in (e, p):
            campo.refresh_from_db()
            self.assertEqual(campo.tipo, T.PERIODO)
            self.assertTrue(campo.requerido)
            self.assertEqual(campo.etiqueta, ETIQUETA)

    def test_una_etiqueta_personalizada_se_respeta(self):
        campo = self.tipo_con_periodo("Constancia de Estudios", "Ciclo escolar")
        M.calcular_periodo(apps, None)
        campo.refresh_from_db()
        self.assertEqual((campo.tipo, campo.etiqueta), (T.PERIODO, "Ciclo escolar"))

    def test_el_valor_inicial_ya_no_aplica(self):
        campo = self.tipo_con_periodo(
            "Constancia de Estudios", "x", valor_inicial="Agosto 2020"
        )
        M.calcular_periodo(apps, None)
        campo.refresh_from_db()
        self.assertEqual(campo.valor_inicial, "")

    def test_otros_documentos_y_otros_campos_no_se_tocan(self):
        otro = self.tipo_con_periodo("Carta propia", "Periodo")
        ajeno = CampoTipo.objects.create(
            tipo_documento=otro.tipo_documento, clave="motivo", etiqueta="Motivo"
        )
        mismo_nombre = CampoTipo.objects.create(
            tipo_documento=TipoDocumento.objects.create(
                folio_prefijo="SACAD",
                nombre="Constancia de Estudios",
                cuerpo="{nombre}",
                activo=False,
            ),
            clave="grupo",
            etiqueta="Grupo",
        )
        M.calcular_periodo(apps, None)
        for campo in (otro, ajeno, mismo_nombre):
            campo.refresh_from_db()
            self.assertEqual(campo.tipo, T.TEXTO)

    def test_es_idempotente_y_tiene_reversa(self):
        campo = self.tipo_con_periodo(
            "Constancia de Promedio", M.ETIQUETAS["Constancia de Promedio"][0]
        )
        M.calcular_periodo(apps, None)
        M.calcular_periodo(apps, None)
        campo.refresh_from_db()
        self.assertEqual(campo.tipo, T.PERIODO)
        M.volver_a_capturar(apps, None)
        campo.refresh_from_db()
        self.assertEqual(campo.tipo, T.TEXTO)
        self.assertEqual(campo.etiqueta, M.ETIQUETAS["Constancia de Promedio"][0])
