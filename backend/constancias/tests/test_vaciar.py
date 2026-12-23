import io
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from PIL import Image

from constancias.foto import procesar
from constancias.models import (
    Alumno,
    ArchivoPdf,
    CampoTipo,
    Carrera,
    Documento,
    FotoDocumento,
    PlanEstudios,
    Puesto,
    TipoDocumento,
)
from constancias.services import emitir_documento

ALUMNO = {
    "matricula": "20123456",
    "nombre": "Juan Carlos Pérez Hernández",
    "carrera": "Ingeniería en Sistemas Computacionales",
    "plan": "A14",
}
ESTUDIOS = {"periodo": "x", "semestre": "7", "situacion": "regular"}
FALTAS = {"fecha_inicio": "2026-12-10", "motivo": "Salud"}


def foto() -> bytes:
    crudo = io.BytesIO()
    Image.new("RGB", (600, 800), (120, 140, 200)).save(crudo, "JPEG")
    return procesar(crudo.getvalue())


def ejecutar(*args) -> str:
    salida = io.StringIO()
    call_command("vaciar_documentos", *args, stdout=salida)
    return salida.getvalue()


class VaciarDocumentosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.secretaria = User.objects.create_user("sec", password="x")
        TipoDocumento.objects.filter(folio_prefijo="").update(folio_prefijo="SACAD")
        cls.estudios = TipoDocumento.objects.get(nombre="Constancia de Estudios")
        cls.faltas = TipoDocumento.objects.get(nombre="Justificante de Faltas")

    def setUp(self):
        self.emitir(self.estudios, ESTUDIOS)
        self.emitir(self.estudios, ESTUDIOS, {**ALUMNO, "matricula": "20999999"})
        self.emitir(self.faltas, FALTAS, foto=foto())

    def emitir(self, tipo, campos, alumno=None, **extra):
        return emitir_documento(
            usuario=self.secretaria,
            tipo=tipo,
            datos_alumno=alumno or ALUMNO,
            campos=campos,
            estado_pago="beca",
            **extra,
        )

    def conteos(self):
        return {
            "documentos": Documento.objects.count(),
            "pdf": ArchivoPdf.objects.count(),
            "fotos": FotoDocumento.objects.count(),
            "alumnos": Alumno.objects.count(),
        }

    # --- sin confirmar no se toca nada --------------------------------------
    def test_sin_confirmar_solo_muestra_lo_que_borraria(self):
        antes = self.conteos()
        texto = ejecutar()
        self.assertEqual(self.conteos(), antes)
        self.assertEqual(antes, {"documentos": 3, "pdf": 3, "fotos": 1, "alumnos": 2})
        self.assertIn("No se borró nada", texto)
        self.assertIn("--confirmar", texto)

    def test_el_resumen_dice_que_se_borra_y_que_se_conserva(self):
        texto = ejecutar()
        self.assertIn("Se borrará:", texto)
        for rotulo in ("documentos: 3", "archivos PDF emitidos: 3", "fotografías: 1"):
            self.assertIn(rotulo, texto)
        self.assertIn("alumnos: 2", texto)
        self.assertIn("Se conserva:", texto)
        self.assertIn(f"tipos de documento: {TipoDocumento.objects.count()}", texto)
        self.assertIn("usuarios", texto)

    def test_avisa_de_los_documentos_que_ya_se_enviaron_a_la_web(self):
        self.assertNotIn("sincronizar_web", ejecutar())
        Documento.objects.filter(folio__startswith="SACAD").update(
            sincronizado=timezone.now()
        )
        self.assertIn("2 documento(s) ya se enviaron a la web", ejecutar())

    # --- confirmado: borra lo operativo y conserva la configuración ---------
    def test_confirmado_deja_en_cero_documentos_pdf_fotos_y_alumnos(self):
        ejecutar("--confirmar")
        self.assertEqual(
            self.conteos(), {"documentos": 0, "pdf": 0, "fotos": 0, "alumnos": 0}
        )

    def test_conserva_carreras_planes_tipos_campos_y_usuarios(self):
        antes = (
            Carrera.objects.count(),
            PlanEstudios.objects.count(),
            TipoDocumento.objects.count(),
            CampoTipo.objects.count(),
            User.objects.count(),
        )
        ejecutar("--confirmar")
        self.assertEqual(
            antes,
            (
                Carrera.objects.count(),
                PlanEstudios.objects.count(),
                TipoDocumento.objects.count(),
                CampoTipo.objects.count(),
                User.objects.count(),
            ),
        )
        self.assertTrue(User.objects.filter(username="admin", is_staff=True).exists())

    def test_conserva_lo_editado_en_los_tipos(self):
        ana = Puesto.objects.create(cargo="Jefa", nombre="Lic. Ana Pérez")
        TipoDocumento.objects.filter(pk=self.faltas.pk).update(
            puesto_firmante=ana, folio_prefijo="CESC"
        )
        ejecutar("--confirmar")
        faltas = TipoDocumento.objects.get(pk=self.faltas.pk)
        self.assertEqual(faltas.puesto_firmante, ana)
        self.assertEqual(faltas.folio_prefijo, "CESC")
        self.assertEqual(faltas.clave, "04")  # el número de tipo no cambia

    def test_los_consecutivos_vuelven_a_empezar_en_uno(self):
        anio = timezone.localdate().year
        self.assertEqual(
            Documento.siguiente_folio(self.estudios), f"SACAD-{anio}-00003"
        )
        texto = ejecutar("--confirmar")
        self.assertEqual(
            Documento.siguiente_folio(self.estudios), f"SACAD-{anio}-00001"
        )
        self.assertEqual(Documento.siguiente_folio(self.faltas), f"CE-{anio}-00001")
        self.assertIn(f"SACAD-{anio}-00001", texto)
        self.assertIn(f"CE-{anio}-00001", texto)

    def test_despues_de_vaciar_se_puede_emitir_de_nuevo_y_los_id_arrancan_en_uno(self):
        ejecutar("--confirmar")
        doc = self.emitir(self.estudios, ESTUDIOS)
        anio = timezone.localdate().year
        self.assertEqual(doc.folio, f"SACAD-{anio}-00001")
        self.assertEqual(doc.pk, 1)
        self.assertEqual(Alumno.objects.get().pk, 1)

    def test_con_la_base_ya_vacia_no_falla(self):
        ejecutar("--confirmar")
        self.assertIn("la base quedó en cero", ejecutar("--confirmar"))

    def test_si_algo_falla_a_la_mitad_no_se_borra_nada(self):
        antes = self.conteos()
        manager = mock.MagicMock()
        manager.count.return_value = 0
        manager.all.return_value.delete.side_effect = RuntimeError("falla")
        with (
            mock.patch.object(Alumno, "objects", manager),
            self.assertRaises(RuntimeError),
        ):
            ejecutar("--confirmar")
        self.assertEqual(self.conteos(), antes)


class VaciarYRecuperarEspacioTest(TransactionTestCase):
    """Fuera de una transacción de prueba, el comando también compacta el archivo."""

    def test_compacta_la_base_sin_errores(self):
        call_command("cargar_inicial", stdout=io.StringIO())
        usuario = User.objects.create_user("sec", password="x")
        emitir_documento(
            usuario=usuario,
            tipo=TipoDocumento.objects.get(nombre="Constancia de Estudios"),
            datos_alumno=ALUMNO,
            campos=ESTUDIOS,
            estado_pago="beca",
        )
        self.assertIn("la base quedó en cero", ejecutar("--confirmar"))
        self.assertEqual(Documento.objects.count(), 0)
        self.assertEqual(TipoDocumento.objects.count(), 4)
