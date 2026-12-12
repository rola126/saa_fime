"""Comando: genera el par de llaves de firma."""

from django.core.management.base import BaseCommand

from constancias import firma


class Command(BaseCommand):
    """Genera el par de llaves Ed25519 con el que se firman los documentos."""

    help = "Genera el par de llaves Ed25519 con el que se firman los documentos."

    def add_arguments(self, parser):
        """Declara la opción ``--forzar``."""
        parser.add_argument(
            "--forzar",
            action="store_true",
            help="Reemplaza las llaves (invalida todos los sellos anteriores).",
        )

    def handle(self, *args, **options):
        """Crea las llaves e imprime la pública."""
        try:
            firma.generar_llaves(options["forzar"])
        except FileExistsError as error:
            self.stderr.write(str(error))
            return
        self.stdout.write(
            self.style.SUCCESS(
                "Llaves creadas en keys/. Respáldalas; no las subas a git."
            )
        )
        self.stdout.write(
            "Llave pública (compártela con la web de la FIME):\n"
            + firma.llave_publica_pem()
        )
