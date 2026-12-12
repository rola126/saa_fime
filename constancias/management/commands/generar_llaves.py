from django.core.management.base import BaseCommand

from constancias import firma


class Command(BaseCommand):
    help = "Genera el par de llaves Ed25519 con el que se firman los documentos."

    def add_arguments(self, parser):
        parser.add_argument("--forzar", action="store_true",
                            help="Reemplaza las llaves (invalida todos los sellos anteriores).")

    def handle(self, *a, **o):
        try:
            firma.generar_llaves(o["forzar"])
        except FileExistsError as e:
            self.stderr.write(str(e))
            return
        self.stdout.write(self.style.SUCCESS("Llaves creadas en keys/. Respáldalas y no las subas a git."))
        self.stdout.write("Llave pública (compártela con la web de la FIME):\n" + firma.llave_publica_pem())
