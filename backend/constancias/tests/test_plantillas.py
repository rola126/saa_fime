import io
import re
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from PIL import Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Table

from constancias.foto import procesar as procesar_foto
from constancias.models import (
    Carrera,
    Documento,
    Puesto,
    TipoDocumento,
)
from constancias.pdf import (
    ANCHO,
    MARGEN_X,
    RENGLONES_NOMBRE,
    TAMANOS_NOMBRE,
    TITULO_MINIMO,
    _CajaValidacion,
    _contenido,
    _estilos,
    _nombre_completo,
    _titulo_en_un_renglon,
    render_cuerpo,
)
from constancias.serializers import detalles_de, etiqueta_corta
from constancias.services import emitir_documento, pdf_de

ALUMNO = {
    "matricula": "20123456",
    "nombre": "Juan Carlos Pérez Hernández",
    "carrera": "Ingeniería Mecánica Electricista",
    "plan": "966",
}
TERMINACION = "Constancia de Terminación de Estudios"
ESTUDIOS = "Constancia de Estudios"
PROMEDIO = "Constancia de Estudios con Promedio"
NO_ADEUDO = "Constancia de No Adeudo"
PARCIALES = "Constancia de Estudios Parciales"
JUSTIFICANTE = "Justificante de Faltas"


def paginas(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page(?!s)", pdf))


def imagenes_en(pdf: bytes) -> int:
    return len(re.findall(rb"/Subtype /Image", pdf))


class PlantillasInicialesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.usuario = User.objects.create_user("sec", password="x")

    def emitir(self, tipo, campos, alumno=None):
        return emitir_documento(
            usuario=self.usuario,
            tipo=TipoDocumento.objects.get(nombre=tipo),
            datos_alumno=alumno or ALUMNO,
            campos=campos,
            estado_pago="pagado",
            recibo="R-1",
        )

    def terminacion(self, **campos):
        base = {"fecha_egreso": "2026-06", "promedio": "88.14"}
        return self.emitir(TERMINACION, {**base, **campos})

    def test_terminacion_no_lleva_destinatario(self):
        tipo = TipoDocumento.objects.get(nombre=TERMINACION)
        self.assertFalse(tipo.campos.filter(clave="dirigida_a").exists())
        texto = render_cuerpo(self.terminacion())
        self.assertNotIn("corresponda", texto.lower())
        self.assertTrue(texto.startswith("La Universidad"))

    def test_la_fecha_de_egreso_es_solo_mes_y_anio(self):
        campo = TipoDocumento.objects.get(nombre=TERMINACION).campos.get(
            clave="fecha_egreso"
        )
        self.assertEqual(campo.tipo, "mes_anio")
        texto = render_cuerpo(self.terminacion())
        self.assertIn("| Fecha de egreso | junio de 2026 |", texto)
        self.assertNotIn("30 de junio", texto)

    def test_terminacion_no_pide_ni_imprime_la_generacion(self):
        tipo = TipoDocumento.objects.get(nombre=TERMINACION)
        self.assertEqual(
            list(tipo.campos.values_list("clave", flat=True)),
            ["fecha_egreso", "promedio"],
        )
        self.assertNotIn("Generación", render_cuerpo(self.terminacion()))

    def test_a_quien_se_le_emite_cada_uno(self):
        tipos = TipoDocumento.objects.filter(para_empleados=False)
        para = {t.nombre: t.para for t in tipos if t.para != "activo"}
        self.assertEqual(
            para, {TERMINACION: "egresado", NO_ADEUDO: "egresado", PARCIALES: "baja"}
        )
        sin_adeudos = tipos.filter(sin_adeudos=True)
        self.assertEqual([t.nombre for t in sin_adeudos], [NO_ADEUDO])
        # Las dos se cobran, y nacen apagadas: el administrador revisa su texto.
        for tipo in tipos.filter(nombre__in=[NO_ADEUDO, PARCIALES]):
            self.assertEqual((tipo.lleva_pago, tipo.activo), (True, False))

    def test_estudios_parciales_dice_hasta_donde_curso_y_su_ultima_inscripcion(self):
        campos = {"semestre": "3", "ultima_inscripcion": "2026-2"}
        documento = self.emitir(PARCIALES, campos)
        texto = render_cuerpo(documento)
        self.assertIn("| Cursó hasta | 3.º semestre, de 10 |", texto)
        self.assertIn("| Última inscripción | Agosto – diciembre 2026 |", texto)
        self.assertEqual(paginas(pdf_de(documento)), 1)
        valores = [d["valor"] for d in detalles_de(documento)]
        self.assertIn("Agosto – diciembre 2026", valores)

    def test_no_adeudo_dice_que_es_a_la_fecha(self):
        documento = self.emitir(NO_ADEUDO, {})
        self.assertIn("a la fecha de expedición", render_cuerpo(documento))
        self.assertEqual(paginas(pdf_de(documento)), 1)

    def test_mecatronica_se_llama_ingenieria_mecatronica(self):
        carrera = Carrera.objects.get(siglas="IMTC")
        self.assertEqual(carrera.nombre, "Ingeniería Mecatrónica")
        self.assertFalse(Carrera.objects.filter(nombre__contains="en Mecatr").exists())

    def test_terminacion_lleva_la_informacion_academica(self):
        texto = render_cuerpo(self.terminacion())
        for esperado in (
            "Ingeniería Mecánica Electricista",
            "966 (10 semestres)",
            "junio de 2026",
            "| Promedio general | 88.14 |",
            "Unidad Norte",
        ):
            self.assertIn(esperado, texto)

    def test_terminacion_cabe_en_una_hoja_incluso_con_textos_largos(self):
        alumno = {
            **ALUMNO,
            "nombre": "María Guadalupe de la Cruz Rodríguez-Villarreal",
            "carrera": "Ingeniería en Sistemas Computacionales",
            "plan": "A14",
        }
        doc = self.emitir(
            TERMINACION,
            {
                "fecha_egreso": "2025-12",
                "promedio": "95.5",
            },
            alumno,
        )
        self.assertEqual(paginas(pdf_de(doc)), 1)

    def test_estudios_sigue_funcionando(self):
        doc = self.emitir(
            ESTUDIOS,
            {
                "periodo": "Agosto-Diciembre 2026",
                "semestre": "7",
                "situacion": "regular",
            },
        )
        self.assertEqual(paginas(pdf_de(doc)), 1)
        self.assertEqual(Documento.objects.count(), 1)

    def promedio(self, **campos):
        base = {
            "periodo": "Agosto – diciembre 2026",
            "semestre": "7",
            "promedio": "88.14",
        }
        return self.emitir(PROMEDIO, {**base, **campos})

    def test_la_constancia_de_promedio_existe_y_tiene_su_numero(self):
        tipo = TipoDocumento.objects.get(nombre=PROMEDIO)
        self.assertEqual(tipo.clave, "03")  # 01 Estudios, 02 Terminación
        self.assertEqual(
            list(tipo.campos.values_list("clave", flat=True)),
            ["periodo", "semestre", "promedio"],
        )
        self.assertEqual(tipo.campos.get(clave="promedio").tipo, "promedio")

    def test_la_constancia_de_promedio_lleva_los_datos_academicos(self):
        texto = render_cuerpo(self.promedio())
        for esperado in (
            "Ingeniería Mecánica Electricista",
            "Licenciatura",
            "966",
            "7.º de 10",
            "Agosto – diciembre 2026",
            "88.14 (escala de 0 a 100)",
            "Unidad Norte",
        ):
            self.assertIn(esperado, texto)
        self.assertNotIn("corresponda", texto.lower())

    def test_la_constancia_de_promedio_cabe_en_una_hoja_y_se_valida_por_codigo(self):
        doc = self.promedio(promedio="9.00")
        self.assertEqual(paginas(pdf_de(doc)), 1)
        self.assertRegex(doc.codigo, r"^[A-Z0-9]{12}$")

    def test_cargar_inicial_no_duplica_ni_pisa_la_constancia_de_promedio(self):
        tipo = TipoDocumento.objects.get(nombre=PROMEDIO)
        ana = Puesto.objects.create(cargo="Jefa", nombre="Lic. Ana Pérez")
        tipo.puesto_firmante = ana  # ajustado en el panel
        tipo.save()
        call_command("cargar_inicial", stdout=io.StringIO())
        self.assertEqual(TipoDocumento.objects.filter(nombre=PROMEDIO).count(), 1)
        self.assertEqual(
            TipoDocumento.objects.get(nombre=PROMEDIO).puesto_firmante, ana
        )

    def test_la_constancia_de_pago_nace_apagada_y_se_queda_como_la_dejen(self):
        tipo = TipoDocumento.objects.get(nombre="Constancia de Pago")
        self.assertFalse(tipo.activo)
        campos = {
            "concepto": "Inscripción",
            "monto": "$1,250.00 M.N.",
            "fecha_pago": "2026-12-01",
            "recibo_pago": "A-778",
        }
        texto = render_cuerpo(self.emitir(tipo.nombre, campos))
        for esperado in ("$1,250.00 M.N.", "1 de diciembre de 2026", "A-778"):
            self.assertIn(esperado, texto)
        TipoDocumento.objects.filter(pk=tipo.pk).update(activo=True)
        call_command("cargar_inicial", actualizar=True, stdout=io.StringIO())
        tipo.refresh_from_db()
        self.assertTrue(tipo.activo)

    def justificante(self, **campos):
        base = {"fecha_inicio": "2026-12-10", "motivo": "Salud"}
        return self.emitir(JUSTIFICANTE, {**base, **campos})

    def test_el_justificante_existe_con_su_numero_y_formato_sencillo(self):
        tipo = TipoDocumento.objects.get(nombre=JUSTIFICANTE)
        self.assertEqual(tipo.clave, "04")
        self.assertFalse(tipo.lleva_pago)  # siempre es gratis
        # De alumnos, los demás sí llevan control de pago (la laboral es de empleados).
        sin_pago = TipoDocumento.objects.filter(lleva_pago=False, para_empleados=False)
        self.assertEqual(sin_pago.count(), 1)
        self.assertEqual(tipo.formato, TipoDocumento.Formato.SENCILLO)
        campos = {c.clave: c for c in tipo.campos.all()}
        self.assertEqual(
            list(campos), ["fecha_inicio", "fecha_fin", "motivo", "comprobante"]
        )
        obligatorios = {k for k, c in campos.items() if c.requerido}
        self.assertEqual(obligatorios, {"fecha_inicio", "motivo"})
        self.assertEqual(
            campos["motivo"].lista_opciones(),
            [
                "Salud",
                "Familiar",
                "Actividad académica o institucional",
                "Trámite oficial",
                "Causa de fuerza mayor",
            ],
        )

    def test_las_constancias_siguen_con_el_formato_oficial(self):
        for nombre in (ESTUDIOS, TERMINACION, PROMEDIO):
            tipo = TipoDocumento.objects.get(nombre=nombre)
            self.assertEqual(tipo.formato, TipoDocumento.Formato.OFICIAL, nombre)

    def test_el_justificante_de_un_dia(self):
        texto = render_cuerpo(self.justificante(comprobante="Constancia médica"))
        for esperado in (
            "justifica las faltas del(la) estudiante",
            "Matrícula: 20123456 · Ingeniería Mecánica Electricista",
            "! Faltas justificadas | 10 de diciembre de 2026",
            "! Motivo | Salud",
            "! Documento presentado | Constancia médica",
            "Unidad Norte",
        ):
            self.assertIn(esperado, texto)
        self.assertNotIn("A los docentes", texto)

    def test_el_justificante_de_varios_dias_y_sin_documento(self):
        texto = render_cuerpo(
            self.justificante(fecha_inicio="2026-12-07", fecha_fin="2026-12-11")
        )
        self.assertIn("! Faltas justificadas | del 7 al 11 de diciembre de 2026", texto)
        self.assertNotIn("Documento presentado", texto)
        self.assertNotIn("{", texto)  # ninguna variable quedó sin llenar

    def cierre(self, doc):
        """Textos del cierre (de ATENTAMENTE al cargo) y lo que viene después."""
        piezas = _contenido(doc)
        textos = [getattr(p, "text", getattr(p, "texto", "")) for p in piezas]
        i = textos.index("ATENTAMENTE")
        return textos[i:], piezas[i:]

    def test_el_justificante_cierra_con_atentamente_el_lema_y_control_escolar(self):
        textos, _ = self.cierre(self.justificante())
        cierre = [t for t in textos if t]
        self.assertEqual(
            cierre,
            [
                "ATENTAMENTE",
                "\u00abEn el bien fincamos el saber\u00bb",
                f"Control Escolar de la {settings.DEPENDENCIA}, {settings.UNIDAD}",
            ],
        )  # sin nombre todavía: solo el cargo

    def test_el_firmante_del_justificante_no_es_el_director(self):
        textos, _ = self.cierre(self.justificante())
        self.assertNotIn(settings.FIRMANTE_NOMBRE, textos)
        self.assertNotIn(settings.FIRMANTE_CARGO, textos)

    def test_con_el_nombre_de_control_escolar_se_imprime_antes_del_cargo(self):
        puesto = TipoDocumento.objects.get(nombre=JUSTIFICANTE).puesto_firmante
        puesto.nombre = "Lic. Ana Pérez López"
        puesto.save()
        textos, _ = self.cierre(self.justificante())
        cierre = [t for t in textos if t]
        self.assertEqual(cierre[2], "Lic. Ana Pérez López")
        self.assertTrue(cierre[3].startswith("Control Escolar de la"))

    def test_en_el_justificante_la_validacion_va_despues_del_cierre(self):
        _, piezas = self.cierre(self.justificante())
        self.assertIsInstance(piezas[-1], _CajaValidacion)

    def test_actualizar_plantillas_restaura_quien_firma_sin_borrar_nombres(self):
        control = TipoDocumento.objects.get(nombre=JUSTIFICANTE).puesto_firmante
        control.nombre = "Lic. Ana Pérez López"
        control.save()
        TipoDocumento.objects.filter(nombre=JUSTIFICANTE).update(puesto_firmante=None)
        call_command("cargar_inicial", "--actualizar", stdout=io.StringIO())
        tipo = TipoDocumento.objects.get(nombre=JUSTIFICANTE)
        self.assertEqual(tipo.puesto_firmante, control)
        self.assertEqual(tipo.firmante[0], "Lic. Ana Pérez López")

    def test_el_justificante_cabe_en_una_hoja_y_trae_el_codigo_de_validacion(self):
        doc = self.justificante(comprobante="Constancia médica")
        pdf = pdf_de(doc)
        self.assertEqual(paginas(pdf), 1)
        self.assertGreaterEqual(imagenes_en(pdf), 3)  # logos + QR

    def test_el_qr_del_formato_sencillo_va_una_sola_vez_y_el_oficial_no_lo_lleva_dentro(
        self,
    ):
        cajas = [
            p for p in _contenido(self.justificante()) if isinstance(p, _CajaValidacion)
        ]
        self.assertEqual(len(cajas), 1)
        estudios = self.emitir(
            ESTUDIOS,
            {
                "periodo": "Agosto-Diciembre 2026",
                "semestre": "7",
                "situacion": "regular",
            },
        )
        self.assertFalse(
            [p for p in _contenido(estudios) if isinstance(p, _CajaValidacion)]
        )  # el oficial lo dibuja al pie de la hoja

    def test_el_detalle_muestra_las_etiquetas_sin_las_instrucciones_del_formulario(
        self,
    ):
        doc = self.justificante(fecha_fin="2026-12-11", comprobante="Receta")
        etiquetas = [f["etiqueta"] for f in detalles_de(doc)]
        self.assertIn("Último día", etiquetas)
        self.assertIn("Documento que presentó, si aplica", etiquetas)
        self.assertFalse([e for e in etiquetas if "(" in e])

    def test_etiqueta_corta_no_deja_vacia_una_etiqueta_que_es_solo_parentesis(self):
        self.assertEqual(
            etiqueta_corta("Promedio general (de 0 a 100)"), "Promedio general"
        )
        self.assertEqual(etiqueta_corta("(solo esto)"), "(solo esto)")
        self.assertEqual(etiqueta_corta("Sin paréntesis"), "Sin paréntesis")

    def test_el_justificante_cabe_en_una_hoja_con_todos_los_datos_y_foto(self):
        retrato = io.BytesIO()
        Image.new("RGB", (600, 800), (120, 140, 200)).save(retrato, "JPEG")
        doc = emitir_documento(
            usuario=self.usuario,
            tipo=TipoDocumento.objects.get(nombre=JUSTIFICANTE),
            datos_alumno={**ALUMNO, "nombre": " ".join(["FERNÁNDEZ"] * 12)},
            campos={
                "fecha_inicio": "2026-12-30",
                "fecha_fin": "2027-01-02",
                "motivo": "Actividad académica o institucional",
                "comprobante": "Oficio de comisión de la Dirección de la Facultad",
            },
            estado_pago="beca",
            foto=procesar_foto(retrato.getvalue()),
        )
        self.assertTrue(doc.tiene_foto)
        self.assertEqual(paginas(pdf_de(doc)), 1)

    def nombre_impreso(self, doc):
        """Párrafo del nombre tal como se compone en la hoja."""
        for flujo in _contenido(doc):
            celdas = getattr(flujo, "_cellvalues", None)
            estilo = getattr(celdas[0][0], "style", None) if celdas else None
            if estilo is not None and estilo.name == "nombre_ajustado":
                return celdas[0][0]
        self.fail("no se encontró el nombre en la hoja")

    def renglones_en_la_ficha(self, doc):
        ficha = next(
            f
            for f in _contenido(doc)
            if getattr(f, "_cellvalues", None)
            and getattr(f._cellvalues[0][0], "style", None)  # noqa: SLF001
            and f._cellvalues[0][0].style.name == "nombre_ajustado"  # noqa: SLF001
        )
        ficha.wrap(ANCHO - 2 * MARGEN_X, 10_000)  # la tabla compone con su relleno
        celda = ficha._cellvalues[0][0]  # noqa: SLF001
        parrafo = celda[0] if isinstance(celda, (list, tuple)) else celda
        return len(parrafo.blPara.lines)

    def test_un_nombre_larguisimo_se_imprime_completo_en_las_dos_constancias(self):
        nombre = (
            "JOSÉ FRANCISCO JAVIER DE JESÚS MARÍA GUADALUPE FERNÁNDEZ DE LA CRUZ "
            "Y RODRÍGUEZ-VILLARREAL DE LA GARZA SALINAS MARTÍNEZ DEL BOSQUE "
            "SÁNCHEZ ESPINOZA CASTAÑEDA JOSÉ FRANCISCO JAVIER DE JESÚS MARÍA"
        )
        self.assertGreater(len(nombre), 190)
        alumno = {**ALUMNO, "nombre": nombre}
        estudios = {
            "periodo": "Agosto-Diciembre 2026",
            "semestre": "9",
            "situacion": "irregular",
            # El receso vacacional agrega un párrafo: el caso más apretado.
            "periodos_vacacionales": "del 29 de marzo al 9 de abril de 2027 y del 28 de junio al 30 de julio de 2027",  # noqa: E501
        }
        terminacion = {"fecha_egreso": "2026-06", "promedio": "88.14"}
        for tipo, campos in ((ESTUDIOS, estudios), (TERMINACION, terminacion)):
            with self.subTest(tipo=tipo):
                doc = self.emitir(tipo, campos, alumno)
                self.assertEqual(paginas(pdf_de(doc)), 1)
                impreso = self.nombre_impreso(doc)
                self.assertEqual(impreso.text, nombre)  # ni una letra de menos
                self.assertLess(impreso.style.fontSize, TAMANOS_NOMBRE[0])
                # Lo que de verdad se compone es lo mismo que se midió.
                self.assertEqual(
                    len(impreso.blPara.lines), self.renglones_en_la_ficha(doc)
                )

    def test_un_nombre_normal_conserva_su_tamano(self):
        doc = self.emitir(
            ESTUDIOS, {"periodo": "x", "semestre": "1", "situacion": "regular"}
        )
        self.assertEqual(self.nombre_impreso(doc).style.fontSize, TAMANOS_NOMBRE[0])


class NombreCompletoTest(TestCase):
    ancho = 15.5 * cm

    def componer(self, texto):
        return _nombre_completo(texto, _estilos()["nombre"], self.ancho)

    def test_un_nombre_corto_va_a_tamano_completo_en_un_renglon(self):
        parrafo = self.componer("JUAN CARLOS PÉREZ HERNÁNDEZ")
        self.assertEqual(parrafo.style.fontSize, TAMANOS_NOMBRE[0])
        self.assertEqual(len(parrafo.blPara.lines), 1)

    def test_hasta_tres_renglones_no_se_achica(self):
        nombre = " ".join(["FERNÁNDEZ"] * 12)  # ~3 renglones a 16 pt
        parrafo = self.componer(nombre)
        self.assertEqual(parrafo.style.fontSize, TAMANOS_NOMBRE[0])
        self.assertLessEqual(len(parrafo.blPara.lines), RENGLONES_NOMBRE)

    def test_si_pasa_de_tres_renglones_baja_la_letra_sin_cortar_nada(self):
        nombre = " ".join(["FERNÁNDEZ"] * 16)
        parrafo = self.componer(nombre)
        self.assertLess(parrafo.style.fontSize, TAMANOS_NOMBRE[0])
        self.assertGreaterEqual(parrafo.style.fontSize, TAMANOS_NOMBRE[-1])
        self.assertEqual(parrafo.text, nombre)

    def test_un_nombre_absurdo_se_queda_en_el_minimo_pero_completo(self):
        nombre = " ".join(["FERNÁNDEZ"] * 60)
        parrafo = self.componer(nombre)
        self.assertEqual(parrafo.style.fontSize, TAMANOS_NOMBRE[-1])
        self.assertEqual(parrafo.text, nombre)

    def test_el_interlineado_acompana_al_tamano(self):
        parrafo = self.componer(" ".join(["FERNÁNDEZ"] * 16))
        self.assertGreater(parrafo.style.leading, parrafo.style.fontSize)


class FolioDeFabricaTest(TestCase):
    def test_las_constancias_nacen_sin_folio_y_el_justificante_con_ce(self):
        call_command("cargar_inicial", stdout=io.StringIO())
        prefijos = dict(TipoDocumento.objects.values_list("nombre", "folio_prefijo"))
        self.assertEqual((prefijos[ESTUDIOS], prefijos[JUSTIFICANTE]), ("", "CE"))
        self.assertIsNone(
            Documento.siguiente_folio(TipoDocumento.objects.get(nombre=ESTUDIOS))
        )


class FolioPorTipoTest(TestCase):
    """Cada área (prefijo) lleva su propio consecutivo, que reinicia cada año."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.usuario = User.objects.create_user("sec", password="x")
        TipoDocumento.objects.filter(folio_prefijo="").update(folio_prefijo="SACAD")
        cls.estudios = TipoDocumento.objects.get(nombre=ESTUDIOS)
        cls.justificante = TipoDocumento.objects.get(nombre=JUSTIFICANTE)
        cls.anio = timezone.localdate().year

    def emitir(self, tipo):
        campos = {
            ESTUDIOS: {"periodo": "x", "semestre": "7", "situacion": "regular"},
            JUSTIFICANTE: {"fecha_inicio": "2026-12-10", "motivo": "Salud"},
        }[tipo.nombre]
        return emitir_documento(
            usuario=self.usuario,
            tipo=tipo,
            datos_alumno=ALUMNO,
            campos=campos,
            estado_pago="beca",
        ).folio

    def test_el_justificante_usa_el_prefijo_de_control_escolar(self):
        self.assertEqual(self.justificante.folio_prefijo, "CE")
        self.assertEqual(self.emitir(self.justificante), f"CE-{self.anio}-00001")

        self.assertEqual(self.emitir(self.estudios), f"SACAD-{self.anio}-00001")

    def test_los_consecutivos_son_independientes(self):
        folios = [
            self.emitir(t)
            for t in (
                self.estudios,
                self.justificante,
                self.estudios,
                self.estudios,
                self.justificante,
            )
        ]
        a = self.anio
        self.assertEqual(
            folios,
            [
                f"SACAD-{a}-00001",
                f"CE-{a}-00001",
                f"SACAD-{a}-00002",
                f"SACAD-{a}-00003",
                f"CE-{a}-00002",
            ],
        )

    def test_los_tipos_con_el_mismo_prefijo_comparten_consecutivo(self):
        promedio = TipoDocumento.objects.get(nombre=PROMEDIO)
        self.emitir(self.estudios)
        promedio_folio = emitir_documento(
            usuario=self.usuario,
            tipo=promedio,
            datos_alumno=ALUMNO,
            campos={"periodo": "x", "semestre": "7", "promedio": "88.14"},
            estado_pago="beca",
        ).folio
        self.assertEqual(promedio_folio, f"SACAD-{self.anio}-00002")

    def test_cada_ano_reinicia_el_consecutivo_de_cada_prefijo(self):
        proximo = timezone.localdate().replace(year=self.anio + 1, month=1, day=15)
        self.emitir(self.justificante)
        with mock.patch("constancias.models.timezone.localdate", return_value=proximo):
            self.assertEqual(
                Documento.siguiente_folio(self.justificante),
                f"CE-{self.anio + 1}-00001",
            )

    def test_el_folio_aparece_en_la_hoja_con_su_prefijo(self):
        folio = self.emitir(self.justificante)
        documento = Documento.objects.get(folio=folio)
        titulo = next(p for p in _contenido(documento) if isinstance(p, Table))
        self.assertEqual([p.text for p in titulo._cellvalues[0][1]], ["FOLIO", folio])  # noqa: SLF001

    def test_el_prefijo_se_guarda_en_mayusculas_y_sin_espacios(self):
        self.justificante.folio_prefijo = "  ce "
        self.justificante.save()
        self.justificante.refresh_from_db()
        self.assertEqual(self.justificante.folio_prefijo, "CE")

    def test_el_prefijo_solo_admite_letras_numeros_y_guiones(self):
        for malo in ("C E", "CE/1", "CE_1", "-CE", "CE-", "CE--1", "ÑU", "x" * 16):
            self.justificante.folio_prefijo = malo
            with self.assertRaises(ValidationError, msg=malo):
                self.justificante.full_clean()
        for bueno in ("", "CE", "ce", "FIME-CE", "CE2"):
            self.justificante.folio_prefijo = bueno
            self.justificante.full_clean()  # no lanza

    def test_el_prefijo_mas_largo_cabe_en_el_folio(self):
        self.justificante.folio_prefijo = "A" * 15
        self.justificante.save()
        folio = self.emitir(self.justificante)  # lanza si no cabe en el campo
        self.assertLessEqual(len(folio), Documento._meta.get_field("folio").max_length)

    def test_actualizar_plantillas_restaura_el_prefijo_del_justificante(self):
        self.justificante.folio_prefijo = "XX"
        self.justificante.save()
        call_command("cargar_inicial", "--actualizar", stdout=io.StringIO())
        self.assertEqual(
            TipoDocumento.objects.get(nombre=JUSTIFICANTE).folio_prefijo, "CE"
        )


class FirmanteDelTipoTest(TestCase):
    def tipo(self, **kw):
        return TipoDocumento(nombre="T", cuerpo="x", **kw)

    def test_sin_firmante_propio_firma_el_director(self):
        self.assertEqual(
            self.tipo().firmante, (settings.FIRMANTE_NOMBRE, settings.FIRMANTE_CARGO)
        )

    def test_con_un_puesto_sin_nombre_solo_sale_el_puesto(self):
        puesto = Puesto(cargo="Control Escolar")
        self.assertEqual(
            self.tipo(puesto_firmante=puesto).firmante, ("", "Control Escolar")
        )

    def test_con_un_puesto_y_su_nombre(self):
        puesto = Puesto(cargo="Control Escolar", nombre="Ana")
        self.assertEqual(
            self.tipo(puesto_firmante=puesto).firmante, ("Ana", "Control Escolar")
        )


class TituloTest(TestCase):
    estilo = ParagraphStyle("t", fontName="Times-Roman", fontSize=21, leading=24)

    def test_un_titulo_corto_conserva_su_tamano(self):
        ajustado = _titulo_en_un_renglon("Constancia de Estudios", self.estilo, 11 * cm)
        self.assertIs(ajustado, self.estilo)

    def test_un_titulo_largo_se_achica_para_caber_en_un_renglon(self):
        ancho = 11 * cm
        ajustado = _titulo_en_un_renglon(TERMINACION, self.estilo, ancho)
        self.assertLess(ajustado.fontSize, 21)
        self.assertGreaterEqual(ajustado.fontSize, TITULO_MINIMO)
        self.assertGreater(ajustado.leading, ajustado.fontSize)

    def test_si_ni_achicado_cabe_se_queda_en_el_minimo(self):
        ajustado = _titulo_en_un_renglon(TERMINACION * 3, self.estilo, 11 * cm)
        self.assertEqual(ajustado.fontSize, TITULO_MINIMO)
