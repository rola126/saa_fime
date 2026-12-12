from importlib import import_module

from django.apps import apps
from django.test import TestCase

from constancias.models import CampoTipo, TipoDocumento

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
