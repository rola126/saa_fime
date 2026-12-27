import os
import subprocess
import tempfile
import time
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import ProgrammingError
from django.test import TestCase

from acceso.models import Evento


def correr(**opciones):
    salida = StringIO()
    call_command("respaldar", stdout=salida, **opciones)
    return salida.getvalue().strip().splitlines()[-1]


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
        evento = Evento.objects.get()
        self.assertEqual(
            (evento.usuario, evento.accion, evento.detalle),
            ("Sistema", "Respaldó el sistema", str(ruta)),
        )

    def test_borra_solo_los_respaldos_viejos_de_esa_carpeta(self):
        def falso(comando, **kw):
            if comando[0] == "pg_dump":
                Path(next(a for a in comando if a.startswith("--file="))[7:]).touch()
            return subprocess.CompletedProcess(comando, 0, "", "")

        self.con_postgres(falso)
        viejo = self.carpeta / "db-20200101-000000.dump"
        reciente = self.carpeta / "db-20991231-000000.dump"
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
        evento = Evento.objects.get()
        self.assertEqual(evento.accion, "No se pudo respaldar el sistema")
        self.assertIn("server version mismatch", evento.detalle)

    def test_si_la_bitacora_todavia_no_existe_el_respaldo_queda_hecho(self):
        def falso(comando, **kw):
            if comando[0] == "pg_dump":
                Path(next(a for a in comando if a.startswith("--file="))[7:]).touch()
            return subprocess.CompletedProcess(comando, 0, "", "")

        self.con_postgres(falso)
        sin_bitacora = mock.patch(
            "constancias.management.commands.respaldar.anotar",
            side_effect=ProgrammingError,
        )
        with sin_bitacora:
            self.assertTrue(Path(correr(carpeta=str(self.carpeta))).exists())

    def test_sin_el_cliente_de_postgres_explica_que_falta(self):
        self.con_postgres(None)
        sin_cliente = mock.patch(
            "constancias.management.commands.respaldar.shutil.which", return_value=None
        )
        with sin_cliente, self.assertRaisesMessage(CommandError, "pg_dump"):
            correr(carpeta=str(self.carpeta))
