"""Comando: copia de seguridad de la base de datos (Postgres).

Todo lo que importa (documentos, PDF emitidos, usuarios, padrón) está en la base, así
que este archivo es el respaldo: ``pg_dump`` en formato personalizado (se restaura con
``pg_restore``). Se comprueba antes de darlo por bueno.
"""

import os
import shutil
import subprocess  # nosec B404
import tempfile
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from acceso.bitacora import anotar

PREFIJO = "db-"


class Command(BaseCommand):
    """Crea un respaldo de la base y borra los más viejos de la misma carpeta."""

    help = "Crea una copia de seguridad de la base de datos."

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
        parser.add_argument(
            "--cifrar",
            action="store_true",
            help="Cifra el respaldo con AES-256 (PBKDF2) usando la variable "
            "RESPALDO_CLAVE_CIFRADO del entorno y borra el archivo sin cifrar.",
        )

    def handle(self, *args, **options):
        """Hace el respaldo y escribe su ruta como última línea."""
        carpeta = Path(options["carpeta"] or Path(tempfile.gettempdir()) / "respaldos")
        carpeta.mkdir(parents=True, exist_ok=True)
        # nosemgrep
        os.chmod(carpeta, 0o700)  # noqa: S103 - solo el dueño
        sello = datetime.now().strftime("%Y%m%d-%H%M%S")
        destino = carpeta / f"{PREFIJO}{sello}.dump"
        cifrar = options["cifrar"] or os.environ.get("RESPALDO_CIFRAR") == "1"
        try:
            self._postgres(destino)
            if cifrar:
                destino = self._cifrar(destino)
        except CommandError as error:
            destino.unlink(missing_ok=True)
            self._anotar("No se pudo respaldar el sistema", str(error))
            raise
        os.chmod(destino, 0o600)
        self._borrar_viejos(carpeta, options["dias"])
        self._anotar("Respaldó el sistema", str(destino))
        self.stdout.write(
            self.style.SUCCESS(f"Respaldo listo ({destino.stat().st_size // 1024} KB):")
        )
        self.stdout.write(str(destino))

    def _anotar(self, accion: str, detalle: str) -> None:
        """En la bitácora: de ahí sale en Inicio cuántos días van sin respaldo."""
        # Antes de actualizar, la bitácora puede no existir todavía o ser otra.
        with suppress(DatabaseError):
            anotar("Sistema", accion, detalle=detalle)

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
            # El comando es fijo; la dirección de la base sale de la configuración.
            # nosemgrep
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

    def _cifrar(self, origen: Path) -> Path:
        """Cifra ``origen`` a ``.enc`` con AES-256-CBC y borra el archivo plano."""
        clave = os.environ.get("RESPALDO_CLAVE_CIFRADO", "")
        if not clave:
            raise CommandError(
                "Para cifrar el respaldo define RESPALDO_CLAVE_CIFRADO en el entorno."
            )
        if not shutil.which("openssl"):
            raise CommandError(
                "No se encontró openssl. La imagen de Docker lo trae; en otra "
                "instalación, instálalo para poder cifrar respaldos."
            )
        cifrado = origen.with_name(f"{origen.name}.enc")
        entorno = {**os.environ, "RESPALDO_CLAVE_CIFRADO": clave}
        try:
            # nosemgrep
            subprocess.run(  # noqa: S603  # nosec B603
                [  # noqa: S607
                    "openssl",
                    "enc",
                    "-aes-256-cbc",
                    "-pbkdf2",
                    "-salt",
                    "-in",
                    str(origen),
                    "-out",
                    str(cifrado),
                    "-pass",
                    "env:RESPALDO_CLAVE_CIFRADO",
                ],
                env=entorno,
                check=True,
                capture_output=True,
                text=True,
            )
            self._comprobar_cifrado(cifrado, entorno)
        except subprocess.CalledProcessError as error:
            cifrado.unlink(missing_ok=True)
            raise CommandError(
                f"openssl falló al cifrar: {(error.stderr or '').strip() or error}"
            ) from error
        origen.unlink(missing_ok=True)
        return cifrado

    def _comprobar_cifrado(self, cifrado: Path, entorno: dict[str, str]) -> None:
        """Comprueba que el archivo cifrado se descifra y ``pg_restore`` lo lee."""
        # nosemgrep
        with subprocess.Popen(  # noqa: S603  # nosec B603
            [  # noqa: S607
                "openssl",
                "enc",
                "-d",
                "-aes-256-cbc",
                "-pbkdf2",
                "-in",
                str(cifrado),
                "-pass",
                "env:RESPALDO_CLAVE_CIFRADO",
            ],
            env=entorno,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as descifra:
            # nosemgrep
            revisa = subprocess.run(  # noqa: S603  # nosec B603
                ["pg_restore", "--list"],  # noqa: S607
                stdin=descifra.stdout,
                capture_output=True,
                text=True,
                check=False,
            )
            if descifra.stdout:
                descifra.stdout.close()
            err_ssl = (
                descifra.stderr.read().decode(errors="replace").strip()
                if descifra.stderr
                else ""
            )
            if descifra.wait() != 0:
                cifrado.unlink(missing_ok=True)
                raise CommandError(
                    f"No se pudo comprobar el descifrado: {err_ssl or 'error'}"
                )
            if revisa.returncode != 0:
                cifrado.unlink(missing_ok=True)
                raise CommandError(
                    f"El respaldo cifrado no es válido: {revisa.stderr.strip()}"
                )

    def _borrar_viejos(self, carpeta: Path, dias: int) -> None:
        """Borra los respaldos (``db-*``) de esa carpeta con más de ``dias`` días."""
        limite = time.time() - dias * 86400
        for archivo in carpeta.glob(f"{PREFIJO}*"):
            if archivo.is_file() and archivo.stat().st_mtime < limite:
                archivo.unlink()
