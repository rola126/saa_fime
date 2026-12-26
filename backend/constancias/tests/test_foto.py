import base64
import io
import re
from unittest import mock

from django.core.management import call_command
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from constancias import foto as fotografia
from constancias import integridad
from constancias.models import Documento, FotoDocumento, TipoDocumento
from constancias.pdf import (
    ANCHO,
    FOTO_ANCHO,
    MARGEN_X,
    RELLENO_FICHA,
    SEPARACION_FOTO,
    _estilos,
    _ficha,
    _nombre_completo,
)
from constancias.services import cancelar_documento, estado_de, pdf_de
from constancias.tests import personal

ALUMNO = {
    "matricula": "20123456",
    "nombre": "Juan Carlos Pérez Hernández",
    "carrera": "Ingeniería en Sistemas Computacionales",
    "plan": "A14",
}
CAMPOS_ESTUDIOS = {
    "periodo": "Agosto-Diciembre 2026",
    "semestre": "7",
    "situacion": "regular",
}


def imagen(formato="JPEG", tam=(600, 800), color=(120, 140, 200), modo="RGB", **kw):
    """Bytes de una imagen lisa del formato pedido."""
    salida = io.BytesIO()
    Image.new(modo, tam, color).save(salida, formato, **kw)
    return salida.getvalue()


def data_url(contenido: bytes, tipo="image/jpeg") -> str:
    return f"data:{tipo};base64,{base64.b64encode(contenido).decode()}"


def paginas(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page(?!s)", pdf))


def imagenes_en(pdf: bytes) -> int:
    return len(re.findall(rb"/Subtype /Image", pdf))


class ProcesarFotoTest(TestCase):
    def procesada(self, contenido):
        return Image.open(io.BytesIO(fotografia.procesar(contenido)))

    def test_deja_siempre_un_jpeg_vertical_del_mismo_tamano(self):
        for contenido in (
            imagen("JPEG", (600, 800)),  # vertical
            imagen("JPEG", (1200, 800)),  # horizontal: se recorta
            imagen("PNG", (500, 500)),  # cuadrada
            imagen("JPEG", (3000, 4000)),  # muy grande: se reduce
        ):
            foto = self.procesada(contenido)
            self.assertEqual(foto.format, "JPEG")
            self.assertEqual(foto.size, fotografia.FOTO_PX)
            self.assertEqual(foto.mode, "RGB")

    def test_la_foto_procesada_es_ligera(self):
        self.assertLess(len(fotografia.procesar(imagen(tam=(3000, 4000)))), 100_000)

    def test_quita_los_metadatos_de_la_camara(self):
        original = Image.new("RGB", (600, 800), "gray")
        exif = original.getexif()
        exif[0x010F] = "CamaraX"  # fabricante
        exif[0x0131] = "Programa de edición"
        crudo = io.BytesIO()
        original.save(crudo, "JPEG", exif=exif)
        self.assertGreater(len(Image.open(io.BytesIO(crudo.getvalue())).getexif()), 0)
        self.assertEqual(len(self.procesada(crudo.getvalue()).getexif()), 0)

    def test_respeta_la_orientacion_de_la_camara(self):
        # Foto de celular: guardada acostada con la marca «girar 90°».
        original = Image.new("RGB", (800, 600), "blue")
        original.paste("red", (0, 0, 400, 600))  # mitad izquierda roja
        exif = original.getexif()
        exif[0x0112] = 6  # se ve girada 90° a la derecha: la izquierda queda arriba
        crudo = io.BytesIO()
        original.save(crudo, "JPEG", exif=exif, quality=95)
        foto = self.procesada(crudo.getvalue()).convert("RGB")
        ancho, alto = foto.size
        arriba = foto.getpixel((ancho // 2, alto // 10))
        abajo = foto.getpixel((ancho // 2, alto * 9 // 10))
        self.assertGreater(arriba[0], arriba[2])  # arriba, rojo
        self.assertGreater(abajo[2], abajo[0])  # abajo, azul

    def test_lo_transparente_queda_en_blanco(self):
        transparente = imagen("PNG", (500, 600), (0, 0, 0, 0), "RGBA")
        esquina = self.procesada(transparente).getpixel((5, 5))
        self.assertTrue(all(canal > 240 for canal in esquina))

    def test_rechaza_lo_que_no_es_una_imagen_jpg_o_png(self):
        for malo in (
            b"",
            b"hola, no soy una imagen",
            b"%PDF-1.4 ...",
            b"<svg xmlns='http://www.w3.org/2000/svg'/>",
            imagen("GIF", (600, 800)),
            imagen("BMP", (600, 800)),
            imagen("JPEG", (600, 800))[:200],  # truncada
        ):
            with self.assertRaises(fotografia.FotoInvalidaError, msg=malo[:20]):
                fotografia.procesar(malo)

    def test_rechaza_una_imagen_muy_pequena(self):
        with self.assertRaisesMessage(fotografia.FotoInvalidaError, "muy pequeña"):
            fotografia.procesar(imagen(tam=(200, 300)))

    def test_rechaza_una_imagen_enorme_aunque_pese_poco(self):
        with (
            mock.patch.object(fotografia, "FOTO_MAX_PIXELES", 10_000),
            self.assertRaisesMessage(fotografia.FotoInvalidaError, "demasiado grande"),
        ):
            fotografia.procesar(imagen("PNG", (300, 300)))

    def test_decodifica_data_url_y_base64_simple(self):
        contenido = imagen()
        self.assertEqual(fotografia.decodificar(data_url(contenido)), contenido)
        simple = base64.b64encode(contenido).decode()
        self.assertEqual(fotografia.decodificar(simple), contenido)

    def test_rechaza_base64_mal_formado_o_pesado(self):
        for malo in ("###", "data:image/jpeg;base64,@@@@", "abc"):
            with self.assertRaises(fotografia.FotoInvalidaError, msg=malo):
                fotografia.decodificar(malo)
        pesado = base64.b64encode(b"x" * (fotografia.FOTO_MAX_BYTES + 1)).decode()
        with self.assertRaisesMessage(fotografia.FotoInvalidaError, "pesa demasiado"):
            fotografia.decodificar(pesado)


class FotoEnDocumentoTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", verbosity=0)
        cls.secretaria = personal("sec", password="x")
        TipoDocumento.objects.filter(folio_prefijo="").update(folio_prefijo="SACAD")
        cls.estudios = TipoDocumento.objects.get(nombre="Constancia de Estudios")

    def cliente(self, usuario=None):
        cliente = APIClient()
        if usuario:
            cliente.force_authenticate(usuario)
        return cliente

    def emitir(self, tipo=None, campos=None, **extra):
        cuerpo = {
            "alumno": ALUMNO,
            "tipo": (tipo or self.estudios).pk,
            "campos": CAMPOS_ESTUDIOS if campos is None else campos,
            "estado_pago": "beca",
            **extra,
        }
        return self.cliente(self.secretaria).post(
            "/api/documentos/", cuerpo, format="json"
        )

    def emitir_con_foto(self, **extra):
        r = self.emitir(foto=data_url(imagen()), **extra)
        self.assertEqual(r.status_code, 201, r.data)
        return Documento.objects.get(folio=r.data["folio"])

    # --- emisión ------------------------------------------------------------
    def test_emitir_con_foto_la_guarda_sellada_y_la_pone_en_la_hoja(self):
        documento = self.emitir_con_foto()
        self.assertTrue(documento.tiene_foto)
        foto = FotoDocumento.objects.get(documento=documento)
        self.assertEqual(integridad.sha256(bytes(foto.imagen)), documento.huella_foto)
        self.assertEqual(Image.open(io.BytesIO(bytes(foto.imagen))).format, "JPEG")
        self.assertEqual(estado_de(documento), "vigente")
        sin_foto = self.emitir()
        self.assertEqual(
            imagenes_en(pdf_de(documento)),
            imagenes_en(pdf_de(Documento.objects.get(folio=sin_foto.data["folio"])))
            + 1,
        )

    def test_la_respuesta_avisa_si_lleva_foto_sin_devolverla(self):
        con = self.emitir(foto=data_url(imagen())).data
        sin = self.emitir().data
        self.assertTrue(con["tiene_foto"])
        self.assertFalse(sin["tiene_foto"])
        self.assertNotIn("foto", con)

    def test_de_un_cancelado_se_hace_otro_sin_volver_a_capturar(self):
        malo = self.emitir_con_foto(
            estado_pago="pagado", recibo="R-7", observaciones="Urge"
        )
        cancelar_documento(malo, "Semestre equivocado", self.secretaria)
        ruta = f"/api/documentos/{malo.folio}/captura/"
        captura = self.cliente(self.secretaria).get(ruta).data
        self.assertEqual(captura["alumno"], {**ALUMNO, "nombre": malo.datos["nombre"]})
        # lo que pone el sistema (el periodo) no se copia: se calcula otra vez
        self.assertEqual(
            captura["campos"],
            {"dirigida_a": "", "semestre": "7", "situacion": "regular"},
        )

        captura["campos"]["semestre"] = "8"
        r = self.cliente(self.secretaria).post(
            "/api/documentos/", captura, format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)
        nuevo = Documento.objects.get(folio=r.data["folio"])
        self.assertEqual(nuevo.datos, {**malo.datos, "semestre": "8"})
        self.assertEqual(
            (nuevo.estado_pago, nuevo.recibo, nuevo.observaciones),
            ("pagado", "R-7", "Urge"),
        )
        self.assertTrue(nuevo.tiene_foto)
        self.assertEqual(estado_de(nuevo), "vigente")

        # lleva la fotografía: a quien no emite ese documento no se le da
        self.secretaria.permisos.documentos_quitados.add(self.estudios)
        self.assertEqual(self.cliente(self.secretaria).get(ruta).status_code, 403)

    def test_sin_foto_todo_sigue_igual_y_la_huella_no_cambia(self):
        documento = Documento.objects.get(folio=self.emitir().data["folio"])
        self.assertFalse(documento.tiene_foto)
        self.assertFalse(FotoDocumento.objects.exists())
        self.assertNotIn(b'"foto"', integridad.payload_canonico(documento))
        self.assertEqual(estado_de(documento), "vigente")

    def test_la_huella_de_los_datos_incluye_la_foto(self):
        documento = self.emitir_con_foto()
        self.assertIn(b'"foto"', integridad.payload_canonico(documento))
        documento.huella_foto = integridad.sha256(b"otra foto")
        self.assertFalse(integridad.datos_integros(documento))

    def test_foto_en_blanco_equivale_a_no_mandar_foto(self):
        r = self.emitir(foto="")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertFalse(r.data["tiene_foto"])

    def test_una_foto_invalida_se_rechaza_sin_gastar_folio(self):
        antes = Documento.siguiente_folio(self.estudios)
        for malo in (
            data_url(b"hola", "image/jpeg"),
            data_url(imagen(tam=(100, 100))),
            data_url(imagen("GIF")),
            "no-es-base64!!",
        ):
            r = self.emitir(foto=malo)
            self.assertEqual(r.status_code, 400, malo[:30])
            self.assertIn("foto", r.data, malo[:30])
        self.assertEqual(Documento.objects.count(), 0)
        self.assertEqual(Documento.siguiente_folio(self.estudios), antes)

    def test_la_foto_no_se_pide_ni_se_acepta_al_actualizar_el_pago(self):
        documento = self.emitir_con_foto()
        r = self.cliente(self.secretaria).patch(
            f"/api/documentos/{documento.folio}/",
            {"observaciones": "x", "foto": data_url(imagen())},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            integridad.sha256(bytes(FotoDocumento.objects.get().imagen)),
            documento.huella_foto,
        )

    # --- integridad -----------------------------------------------------------
    def test_cambiar_la_foto_guardada_marca_el_documento_como_alterado(self):
        documento = self.emitir_con_foto()
        FotoDocumento.objects.update(imagen=imagen("JPEG", (400, 480), "red"))
        self.assertEqual(estado_de(documento), "alterado")
        r = self.cliente().get(f"/api/verificar/{documento.codigo}/")
        self.assertEqual(r.data["estado"], "alterado")
        self.assertFalse(r.data["valido"])

    def test_borrar_la_foto_guardada_marca_el_documento_como_alterado(self):
        documento = self.emitir_con_foto()
        FotoDocumento.objects.all().delete()
        self.assertEqual(estado_de(documento), "alterado")

    # --- portal público -------------------------------------------------------
    def test_el_portal_avisa_que_hay_foto_y_la_sirve_solo_con_el_codigo(self):
        documento = self.emitir_con_foto()
        datos = self.cliente().get(f"/api/verificar/{documento.codigo}/").data
        self.assertTrue(datos["documento"]["tiene_foto"])
        esperado = bytes(FotoDocumento.objects.get().imagen)
        for escrito in (
            documento.codigo,
            documento.codigo_visible,
            documento.codigo.lower(),
        ):
            r = self.cliente().get(f"/api/verificar/{escrito}/foto/")
            self.assertEqual(r.status_code, 200, escrito)
            self.assertEqual(r["Content-Type"], "image/jpeg")
            self.assertEqual(r["Cache-Control"], "private, no-store")
            self.assertEqual(r.content, esperado)

    def test_la_foto_no_se_busca_por_folio_ni_por_codigo_ajeno(self):
        documento = self.emitir_con_foto()
        for ruta in (documento.folio, "AAAA-BBBB-CCCC", "x"):
            r = self.cliente().get(f"/api/verificar/{ruta}/foto/")
            self.assertEqual(r.status_code, 404, ruta)

    def test_sin_foto_el_portal_no_ofrece_ninguna(self):
        documento = Documento.objects.get(folio=self.emitir().data["folio"])
        datos = self.cliente().get(f"/api/verificar/{documento.codigo}/").data
        self.assertFalse(datos["documento"]["tiene_foto"])
        r = self.cliente().get(f"/api/verificar/{documento.codigo}/foto/")
        self.assertEqual(r.status_code, 404)

    def test_un_documento_cancelado_deja_de_mostrar_la_foto(self):
        documento = self.emitir_con_foto()
        cancelar_documento(documento, "error de captura")
        r = self.cliente().get(f"/api/verificar/{documento.codigo}/foto/")
        self.assertEqual(r.status_code, 404)

    def test_el_portal_no_ofrece_el_pdf_con_foto_tampoco(self):
        documento = self.emitir_con_foto()
        for ruta in ("pdf", "archivo", "descargar"):
            r = self.cliente().get(f"/api/verificar/{documento.codigo}/{ruta}/")
            self.assertEqual(r.status_code, 404, ruta)

    # --- hoja -------------------------------------------------------------------
    def test_con_foto_las_tres_constancias_caben_en_una_hoja(self):
        largo = "José Francisco Javier de Jesús María Guadalupe Fernández de la Cruz"
        largo += " y Rodríguez-Villarreal de la Garza Salinas Martínez del Bosque"
        alumno = {**ALUMNO, "nombre": largo}
        casos = {
            "Constancia de Estudios": {
                **CAMPOS_ESTUDIOS,
                "periodos_vacacionales": "del 29 de marzo al 9 de abril de 2027 y del 28 de junio al 30 de julio de 2027",  # noqa: E501
            },
            "Constancia de Terminación de Estudios": {
                "fecha_egreso": "2026-06",
                "promedio": "88.14",
            },
            "Constancia de Estudios con Promedio": {
                "periodo": "Agosto – diciembre 2026",
                "semestre": "7",
                "promedio": "88.14",
            },
        }
        for nombre, campos in casos.items():
            with self.subTest(tipo=nombre):
                tipo = TipoDocumento.objects.get(nombre=nombre)
                r = self.emitir(tipo, campos, alumno=alumno, foto=data_url(imagen()))
                self.assertEqual(r.status_code, 201, r.data)
                documento = Documento.objects.get(folio=r.data["folio"])
                self.assertEqual(paginas(pdf_de(documento)), 1)

    def test_la_ficha_con_foto_tiene_el_texto_y_la_imagen_lado_a_lado(self):
        estilos = _estilos()
        ficha = _ficha("> JUAN\n> Matrícula: 1", estilos, imagen("JPEG", (400, 480)))
        self.assertEqual(len(ficha._cellvalues[0]), 2)  # noqa: SLF001
        self.assertEqual(ficha._colWidths[1], FOTO_ANCHO)  # noqa: SLF001
        sin = _ficha("> JUAN\n> Matrícula: 1", estilos)
        self.assertEqual(len(sin._cellvalues[0]), 1)  # noqa: SLF001

    def test_el_nombre_se_mide_con_el_ancho_que_deja_la_foto(self):
        nombre = " ".join(["FERNÁNDEZ"] * 14)
        estilos = _estilos()
        ficha = _ficha(f"> {nombre}\n> Matrícula: 1", estilos, imagen())
        ficha.wrap(ANCHO - 2 * MARGEN_X, 10_000)  # la tabla compone con sus rellenos
        texto = ficha._cellvalues[0][0][0]  # noqa: SLF001
        libre = (
            ANCHO
            - 2 * MARGEN_X
            - FOTO_ANCHO
            - RELLENO_FICHA[0]
            - RELLENO_FICHA[1]
            - SEPARACION_FOTO
        )
        self.assertAlmostEqual(texto.width, libre, places=2)  # el ancho medido
        self.assertEqual(texto.text, nombre)  # completo
        medido = _nombre_completo(nombre, estilos["nombre"], libre)
        self.assertEqual(len(medido.blPara.lines), len(texto.blPara.lines))
