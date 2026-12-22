import os
import sqlite3
import subprocess
import tempfile
import time
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase, TransactionTestCase

from constancias.models import Carrera


def correr(**opciones):
    salida = StringIO()
    call_command("respaldar", stdout=salida, **opciones)
    return salida.getvalue().strip().splitlines()[-1]


class RespaldarSqliteTest(TransactionTestCase):
    """Con SQLite (el valor por defecto de las pruebas).

    Sin la transacción que envuelve a ``TestCase``: SQLite no copia una base con una
    escritura sin confirmar.
    """

    def setUp(self):
        if connection.vendor != "sqlite":
            self.skipTest("Estas pruebas son de SQLite")
        self.carpeta = Path(tempfile.mkdtemp())

    def test_el_respaldo_abre_y_trae_los_datos(self):
        Carrera.objects.create(nombre="Ingeniería de prueba", siglas="IP")
        ruta = Path(correr(carpeta=str(self.carpeta)))
        self.assertTrue(ruta.name.startswith("db-") and ruta.suffix == ".sqlite3")
        copia = sqlite3.connect(ruta)
        try:
            n = copia.execute(
                "SELECT COUNT(*) FROM constancias_carrera WHERE nombre = ?",
                ["Ingeniería de prueba"],
            ).fetchone()[0]
        finally:
            copia.close()
        self.assertEqual(n, 1)

    def test_el_respaldo_es_solo_del_dueno(self):
        ruta = Path(correr(carpeta=str(self.carpeta)))
        if os.name == "posix":
            self.assertEqual(ruta.stat().st_mode & 0o077, 0)

    def test_borra_solo_los_respaldos_viejos_de_esa_carpeta(self):
        viejo = self.carpeta / "db-20200101-000000.sqlite3"
        reciente = self.carpeta / "db-20991231-000000.sqlite3"
        ajeno = self.carpeta / "notas.txt"
        for archivo in (viejo, reciente, ajeno):
            archivo.write_text("x")
        hace_mucho = time.time() - 40 * 86400
        os.utime(viejo, (hace_mucho, hace_mucho))
        os.utime(ajeno, (hace_mucho, hace_mucho))
        correr(carpeta=str(self.carpeta), dias=14)
        self.assertFalse(viejo.exists())
        self.assertTrue(reciente.exists())
        self.assertTrue(ajeno.exists())  # solo toca los db-*


class RespaldarEnTransaccionTest(TestCase):
    def test_avisa_en_vez_de_colgarse_si_hay_una_transaccion_abierta(self):
        if connection.vendor != "sqlite":
            self.skipTest("Solo SQLite se cuelga con una transacción abierta")
        # TestCase envuelve cada prueba en una transacción: justo el caso a evitar.
        with self.assertRaisesMessage(CommandError, "transacción abierta"):
            correr(carpeta=str(Path(tempfile.mkdtemp())))


class RespaldarPostgresTest(TestCase):
    """El volcado de Postgres, con ``pg_dump`` simulado (no hace falta tenerlo)."""

    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.bd = {
            "HOST": "postgres.railway.internal",
            "PORT": "5432",
            "USER": "postgres",
            "PASSWORD": "secreta",
            "NAME": "railway",
        }

    def con_postgres(self, ejecutar):
        parches = (
            mock.patch(
                "constancias.management.commands.respaldar.connection.vendor",
                "postgresql",
            ),
            mock.patch.dict(
                "django.conf.settings.DATABASES", {"default": self.bd}, clear=False
            ),
            mock.patch(
                "constancias.management.commands.respaldar.shutil.which",
                return_value="/usr/bin/x",
            ),
            mock.patch(
                "constancias.management.commands.respaldar.subprocess.run",
                side_effect=ejecutar,
            ),
        )
        for p in parches:
            p.start()
            self.addCleanup(p.stop)

    def test_llama_a_pg_dump_con_la_clave_en_el_entorno_y_no_en_la_linea(self):
        llamadas = []

        def falso(comando, **kw):
            llamadas.append((comando, kw))
            if comando[0] == "pg_dump":
                Path(
                    next(a for a in comando if a.startswith("--file="))[7:]
                ).write_bytes(b"PGDMP")
            return subprocess.CompletedProcess(comando, 0, "", "")

        self.con_postgres(falso)
        ruta = Path(correr(carpeta=str(self.carpeta)))
        self.assertEqual(ruta.suffix, ".dump")
        dump, restore = llamadas
        self.assertEqual(dump[0][0], "pg_dump")
        self.assertIn("--format=custom", dump[0])
        self.assertIn("--host=postgres.railway.internal", dump[0])
        self.assertIn("--port=5432", dump[0])
        self.assertEqual(dump[1]["env"]["PGPASSWORD"], "secreta")
        self.assertFalse(any("secreta" in parte for parte in dump[0]))
        self.assertEqual(restore[0][:2], ["pg_restore", "--list"])

    def test_si_pg_dump_falla_no_deja_un_respaldo_a_medias(self):
        def falso(comando, **kw):
            Path(next(a for a in comando if a.startswith("--file="))[7:]).write_bytes(
                b"x"
            )
            raise subprocess.CalledProcessError(
                1, comando, stderr="server version mismatch"
            )

        self.con_postgres(falso)
        with self.assertRaisesMessage(CommandError, "server version mismatch"):
            correr(carpeta=str(self.carpeta))
        self.assertEqual(list(self.carpeta.iterdir()), [])

    def test_sin_el_cliente_de_postgres_explica_que_falta(self):
        self.con_postgres(None)
        sin_cliente = mock.patch(
            "constancias.management.commands.respaldar.shutil.which", return_value=None
        )
        with sin_cliente, self.assertRaisesMessage(CommandError, "pg_dump"):
            correr(carpeta=str(self.carpeta))
