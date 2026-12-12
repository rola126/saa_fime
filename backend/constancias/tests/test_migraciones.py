from importlib import import_module

from django.apps import apps
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from constancias.models import ALFABETO_CODIGO, CampoTipo, TipoDocumento

M = import_module("constancias.migrations.0005_destinatario_opcional_en_estudios")
T = CampoTipo.Tipo


class DestinatarioOpcionalTest(TestCase):
    def estudios_viejo(self, cuerpo):
        tipo = TipoDocumento.objects.create(nombre=M.TIPO, cuerpo=cuerpo)
        for orden, clave in enumerate(["periodo", "semestre"]):
            CampoTipo.objects.create(
                tipo_documento=tipo, clave=clave, etiqueta=clave, orden=orden
            )
        return tipo

    def test_cambia_solo_el_encabezado_y_crea_el_campo_al_principio(self):
        tipo = self.estudios_viejo("A quien corresponda:\n\nTexto editado {nombre}.")
        M.volver_opcional(apps, None)
        tipo.refresh_from_db()
        self.assertEqual(
            tipo.cuerpo, "[si:dirigida_a]{dirigida_a}:\n\n[/si]Texto editado {nombre}."
        )
        claves = [c.clave for c in tipo.campos.all()]
        self.assertEqual(claves, ["dirigida_a", "periodo", "semestre"])
        self.assertEqual(tipo.campos.first().valor_inicial, "A quien corresponda")
        self.assertFalse(tipo.campos.first().requerido)

    def test_es_idempotente_y_respeta_plantillas_ya_modificadas(self):
        tipo = self.estudios_viejo("Otro encabezado {nombre}.")
        M.volver_opcional(apps, None)
        tipo.refresh_from_db()
        self.assertEqual(tipo.cuerpo, "Otro encabezado {nombre}.")
        self.assertFalse(tipo.campos.filter(clave="dirigida_a").exists())

        tipo.cuerpo = "A quien corresponda:\n\nHola."
        tipo.save()
        M.volver_opcional(apps, None)
        M.volver_opcional(apps, None)  # segunda vez: no duplica
        self.assertEqual(tipo.campos.filter(clave="dirigida_a").count(), 1)

    def test_reversa(self):
        tipo = self.estudios_viejo("A quien corresponda:\n\nHola.")
        M.volver_opcional(apps, None)
        M.volver_fijo(apps, None)
        tipo.refresh_from_db()
        self.assertEqual(tipo.cuerpo, "A quien corresponda:\n\nHola.")
        self.assertFalse(tipo.campos.filter(clave="dirigida_a").exists())


class ValidacionDigitalTest(TransactionTestCase):
    """La migración 0006 da código a los documentos que ya existían."""

    antes = [("constancias", "0005_destinatario_opcional_en_estudios")]
    despues = [("constancias", "0006_validacion_digital")]

    def migrar(self, destino):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(destino)
        return ejecutor.loader.project_state(destino).apps

    def tearDown(self):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())

    def test_los_documentos_existentes_reciben_un_codigo_unico(self):
        viejas = self.migrar(self.antes)

        def modelo(app, nombre):
            return viejas.get_model(app, nombre).objects

        usuario = modelo("auth", "User").create(username="u")
        tipo = modelo("constancias", "TipoDocumento").create(nombre="T", cuerpo="x")
        alumno = modelo("constancias", "Alumno").create(
            matricula="1", nombre="A", carrera="C"
        )
        for n in range(1, 4):
            modelo("constancias", "Documento").create(
                folio=f"FIME-2026-00000{n}",
                tipo=tipo,
                alumno=alumno,
                emitido_por=usuario,
                huella="h",
                sello="s",
            )

        nuevas = self.migrar(self.despues)
        codigos = list(
            nuevas.get_model("constancias", "Documento").objects.values_list(
                "codigo", flat=True
            )
        )
        self.assertEqual(len(set(codigos)), 3)
        for codigo in codigos:
            self.assertEqual(len(codigo), 12)
            self.assertTrue(set(codigo) <= set(ALFABETO_CODIGO))
