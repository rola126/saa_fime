from importlib import import_module

from django.apps import apps
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from constancias.models import (
    ALFABETO_CODIGO,
    Alumno,
    CampoTipo,
    Carrera,
    TipoDocumento,
)

M = import_module("constancias.migrations.0005_destinatario_opcional_en_estudios")
M7 = import_module("constancias.migrations.0007_mes_y_anio_y_mecatronica")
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


class RenombrarMecatronicaTest(TestCase):
    def test_renombra_la_carrera_y_a_sus_alumnos(self):
        Carrera.objects.create(nombre=M7.ANTES, siglas="IMTC")
        Carrera.objects.create(nombre="Ingeniería Biomédica", siglas="IB")
        Alumno.objects.create(matricula="1", nombre="A", carrera=M7.ANTES)
        Alumno.objects.create(matricula="2", nombre="B", carrera="Ingeniería Biomédica")
        M7.renombrar_carrera(apps, None)
        self.assertEqual(Carrera.objects.get(siglas="IMTC").nombre, M7.DESPUES)
        self.assertEqual(Alumno.objects.get(matricula="1").carrera, M7.DESPUES)
        self.assertEqual(
            Alumno.objects.get(matricula="2").carrera, "Ingeniería Biomédica"
        )

    def test_no_mezcla_carreras_si_el_nombre_nuevo_ya_existe(self):
        Carrera.objects.create(nombre=M7.ANTES, siglas="IMTC")
        Carrera.objects.create(nombre=M7.DESPUES, siglas="MEC")
        M7.renombrar_carrera(apps, None)
        self.assertTrue(Carrera.objects.filter(nombre=M7.ANTES).exists())

    def test_reversa(self):
        Carrera.objects.create(nombre=M7.DESPUES, siglas="IMTC")
        M7.restaurar_carrera(apps, None)
        self.assertEqual(Carrera.objects.get().nombre, M7.ANTES)


class NombreEmitidoTest(TransactionTestCase):
    """La 0022 renombra la constancia de promedio sin invalidar las ya emitidas."""

    antes = [("constancias", "0021_quitar_firmante_escrito")]
    despues = [("constancias", "0022_nombre_de_tipo_emitido")]

    def migrar(self, destino):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(destino)
        return ejecutor.loader.project_state(destino).apps

    def tearDown(self):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())

    def test_lo_emitido_conserva_su_nombre(self):
        viejas = self.migrar(self.antes)

        def modelo(app, nombre):
            return viejas.get_model(app, nombre).objects

        tipo = modelo("constancias", "TipoDocumento").create(
            nombre="Constancia de Promedio", numero=3, cuerpo="x"
        )
        modelo("constancias", "Documento").create(
            folio="SACAD-2026-00001", codigo="A" * 12, tipo=tipo, huella="h",
            alumno=modelo("constancias", "Alumno").create(
                matricula="1", nombre="A", carrera="C"
            ),
            emitido_por=modelo("auth", "User").create(username="u"),
        )  # fmt: skip

        nuevas = self.migrar(self.despues)
        documento = nuevas.get_model("constancias", "Documento").objects.get()
        self.assertEqual(documento.tipo_nombre, "Constancia de Promedio")
        self.assertEqual(documento.tipo.nombre, "Constancia de Estudios con Promedio")


class PuestosTest(TransactionTestCase):
    """La migración 0020 pasa el firmante escrito en cada tipo al catálogo de puestos."""

    antes = [("constancias", "0019_periodos_vacacionales")]
    despues = [("constancias", "0021_quitar_firmante_escrito")]

    def migrar(self, destino):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(destino)
        return ejecutor.loader.project_state(destino).apps

    def tearDown(self):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())

    def test_cada_tipo_queda_con_quien_ya_firmaba(self):
        viejas = self.migrar(self.antes)
        tipos = viejas.get_model("constancias", "TipoDocumento").objects
        control = f"Control Escolar de la {settings.DEPENDENCIA}, {settings.UNIDAD}"
        for numero, (nombre, cargo, firmante) in enumerate(
            [
                ("A", "", ""),
                ("B", control, "Lic. Ana"),
                ("C", "Jefa de área", "Eva"),
            ],
            1,
        ):
            tipos.create(
                nombre=nombre, numero=numero, cuerpo="x",
                firmante_cargo=cargo, firmante_nombre=firmante,
            )  # fmt: skip

        nuevas = self.migrar(self.despues)
        firma = {
            t.nombre: t.puesto_firmante
            and (t.puesto_firmante.cargo, t.puesto_firmante.nombre)
            for t in nuevas.get_model("constancias", "TipoDocumento").objects.all()
        }
        self.assertEqual(
            firma,
            {"A": None, "B": (control, "Lic. Ana"), "C": ("Jefa de área", "Eva")},
        )
        puestos = nuevas.get_model("constancias", "Puesto").objects
        self.assertEqual(puestos.filter(cargo=control).count(), 1)  # no se duplica
        self.assertEqual(puestos.count(), 5)


class NumeroDeTipoTest(TransactionTestCase):
    """La migración 0008 numera los tipos que ya existían."""

    antes = [("constancias", "0007_mes_y_anio_y_mecatronica")]
    despues = [("constancias", "0008_numero_de_tipo")]

    def migrar(self, destino):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(destino)
        return ejecutor.loader.project_state(destino).apps

    def tearDown(self):
        ejecutor = MigrationExecutor(connection)
        ejecutor.loader.build_graph()
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())

    def test_los_iniciales_son_01_y_02_y_los_demas_siguen(self):
        viejas = self.migrar(self.antes)
        tipos = viejas.get_model("constancias", "TipoDocumento").objects
        # Creados en otro orden: primero uno propio, luego los dos iniciales.
        for nombre in (
            "Carta de buena conducta",
            "Constancia de Terminación de Estudios",
            "Constancia de Estudios",
            "Otra más",
        ):
            tipos.create(nombre=nombre, cuerpo="x")

        nuevas = self.migrar(self.despues)
        numeros = dict(
            nuevas.get_model("constancias", "TipoDocumento").objects.values_list(
                "nombre", "numero"
            )
        )
        self.assertEqual(
            numeros,
            {
                "Constancia de Estudios": 1,
                "Constancia de Terminación de Estudios": 2,
                "Carta de buena conducta": 3,
                "Otra más": 4,
            },
        )
