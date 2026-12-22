"""Comando: copia de seguridad coherente de la base de datos (SQLite o Postgres).

Todo lo que importa (documentos, PDF emitidos, usuarios, padrón) está en la base, así
que este archivo es el respaldo. SQLite: copia con la API de respaldo (coherente aunque
el sistema esté en uso). Postgres: ``pg_dump`` en formato personalizado (se restaura
con ``pg_restore``). Cada respaldo se comprueba antes de darlo por bueno.
"""

import os
import shutil
import sqlite3
import subprocess  # nosec B404
import tempfile
import time
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

PREFIJO = "db-"


class Command(BaseCommand):
    """Crea un respaldo de la base y borra los más viejos de la misma carpeta."""

    help = "Crea una copia de seguridad de la base de datos (SQLite o Postgres)."

    def add_arguments(self, parser):
        """Declara las opciones."""
        parser.add_argument(
            "--carpeta",
            default="",
            help="Dónde guardar el respaldo (por defecto, una carpeta temporal del "
            "sistema; en Railway, descárgalo enseguida: el disco se borra al "
            "redesplegar).",
        )
        parser.add_argument(
            "--dias",
            type=int,
            default=14,
            help="Cuántos días se conservan los respaldos viejos de esa carpeta (14).",
        )

    def handle(self, *args, **options):
        """Hace el respaldo y escribe su ruta como última línea."""
        carpeta = Path(options["carpeta"] or Path(tempfile.gettempdir()) / "respaldos")
        carpeta.mkdir(parents=True, exist_ok=True)
        os.chmod(carpeta, 0o700)  # noqa: S103 - solo el dueño
        sello = datetime.now().strftime("%Y%m%d-%H%M%S")
        if connection.vendor == "sqlite":
            destino = carpeta / f"{PREFIJO}{sello}.sqlite3"
            self._sqlite(destino)
        elif connection.vendor == "postgresql":
            destino = carpeta / f"{PREFIJO}{sello}.dump"
            self._postgres(destino)
        else:
            raise CommandError(f"Base de datos no admitida: {connection.vendor}")
        os.chmod(destino, 0o600)
        self._borrar_viejos(carpeta, options["dias"])
        self.stdout.write(
            self.style.SUCCESS(f"Respaldo listo ({destino.stat().st_size // 1024} KB):")
        )
        self.stdout.write(str(destino))

    def _sqlite(self, destino: Path) -> None:
        """Copia con la API de respaldo de SQLite y revisa que no esté dañada."""
        if connection.in_atomic_block:
            # SQLite reintentaría sin fin copiar con una escritura sin confirmar.
            raise CommandError(
                "No se puede respaldar dentro de una transacción abierta."
            )
        connection.ensure_connection()
        copia = sqlite3.connect(destino)
        try:
            connection.connection.backup(copia)
            resultado = copia.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            copia.close()
        if resultado != "ok":
            destino.unlink(missing_ok=True)
            raise CommandError(f"El respaldo salió dañado: {resultado}")

    def _postgres(self, destino: Path) -> None:
        """Vuelca la base con ``pg_dump`` y revisa que ``pg_restore`` pueda leerla."""
        if not (shutil.which("pg_dump") and shutil.which("pg_restore")):
            raise CommandError(
                "No se encontró pg_dump/pg_restore. La imagen de Docker los trae "
                "(postgresql-client); en otra instalación, instala el cliente de "
                "Postgres."
            )
        bd = settings.DATABASES["default"]
        entorno = {**os.environ, "PGPASSWORD": str(bd.get("PASSWORD", ""))}
        comando = [
            "pg_dump",
            "--format=custom",
            "--no-owner",
            "--no-privileges",
            f"--file={destino}",
            f"--host={bd['HOST']}",
            f"--username={bd['USER']}",
            f"--dbname={bd['NAME']}",
        ]
        if bd.get("PORT"):
            comando.append(f"--port={bd['PORT']}")
        try:
            subprocess.run(  # noqa: S603  # nosec B603
                comando, env=entorno, check=True, capture_output=True, text=True
            )
            subprocess.run(  # noqa: S603  # nosec B603
                ["pg_restore", "--list", str(destino)],  # noqa: S607
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as error:
            destino.unlink(missing_ok=True)
            raise CommandError(
                f"pg_dump falló: {(error.stderr or '').strip() or error}"
            ) from error

    def _borrar_viejos(self, carpeta: Path, dias: int) -> None:
        """Borra los respaldos (``db-*``) de esa carpeta con más de ``dias`` días."""
        limite = time.time() - dias * 86400
        for archivo in carpeta.glob(f"{PREFIJO}*"):
            if archivo.is_file() and archivo.stat().st_mtime < limite:
                archivo.unlink()
