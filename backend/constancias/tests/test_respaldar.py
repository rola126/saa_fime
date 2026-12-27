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

    def test_cifra_con_clave_en_el_entorno_y_borra_el_archivo_plano(self):
        llamadas = []

        def falso_run(comando, **kw):
            llamadas.append((comando, kw))
            if comando[0] == "pg_dump":
                Path(
                    next(a for a in comando if a.startswith("--file="))[7:]
                ).write_bytes(b"PGDMP")
            elif comando[0] == "openssl":
                salida = Path(comando[comando.index("-out") + 1])
                salida.write_bytes(b"CIFRADO")
            return subprocess.CompletedProcess(comando, 0, "", "")

        class FalsoPopen:
            def __init__(self, comando, **kw):
                llamadas.append((comando, kw))
                self.stdout = mock.MagicMock()
                self.stderr = mock.MagicMock()
                self.stderr.read.return_value = b""

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def wait(self):
                return 0

        self.con_postgres(falso_run)
        with (
            mock.patch.dict(
                os.environ, {"RESPALDO_CLAVE_CIFRADO": "clave-larga-de-prueba"}
            ),
            mock.patch(
                "constancias.management.commands.respaldar.subprocess.Popen",
                FalsoPopen,
            ),
        ):
            ruta = Path(correr(carpeta=str(self.carpeta), cifrar=True))
        self.assertTrue(ruta.name.endswith(".dump.enc"))
        self.assertTrue(ruta.exists())
        self.assertFalse(ruta.with_suffix("").exists())
        ssl_cmd, ssl_kw = next(c for c in llamadas if c[0][0] == "openssl")
        self.assertIn("env:RESPALDO_CLAVE_CIFRADO", ssl_cmd)
        self.assertFalse(any("clave-larga-de-prueba" in parte for parte in ssl_cmd))
        self.assertEqual(
            ssl_kw["env"]["RESPALDO_CLAVE_CIFRADO"], "clave-larga-de-prueba"
        )
        self.assertEqual(Evento.objects.get().detalle, str(ruta))

    def test_cifrar_sin_clave_falla_y_borra_el_volcado_plano(self):
        def falso(comando, **kw):
            if comando[0] == "pg_dump":
                Path(
                    next(a for a in comando if a.startswith("--file="))[7:]
                ).write_bytes(b"PGDMP")
            return subprocess.CompletedProcess(comando, 0, "", "")

        self.con_postgres(falso)
        entorno = {k: v for k, v in os.environ.items() if k != "RESPALDO_CLAVE_CIFRADO"}
        with (
            mock.patch.dict(os.environ, entorno, clear=True),
            self.assertRaisesMessage(CommandError, "RESPALDO_CLAVE_CIFRADO"),
        ):
            correr(carpeta=str(self.carpeta), cifrar=True)
        self.assertEqual(list(self.carpeta.iterdir()), [])
        self.assertEqual(Evento.objects.get().accion, "No se pudo respaldar el sistema")

    def test_cifrar_sin_openssl_explica_que_falta(self):
        def falso(comando, **kw):
            if comando[0] == "pg_dump":
                Path(
                    next(a for a in comando if a.startswith("--file="))[7:]
                ).write_bytes(b"PGDMP")
            return subprocess.CompletedProcess(comando, 0, "", "")

        self.con_postgres(falso)
        which = mock.patch(
            "constancias.management.commands.respaldar.shutil.which",
            side_effect=lambda nombre: None if nombre == "openssl" else "/usr/bin/x",
        )
        with (
            which,
            mock.patch.dict(os.environ, {"RESPALDO_CLAVE_CIFRADO": "clave-prueba"}),
            self.assertRaisesMessage(CommandError, "openssl"),
        ):
            correr(carpeta=str(self.carpeta), cifrar=True)
        self.assertEqual(list(self.carpeta.iterdir()), [])
