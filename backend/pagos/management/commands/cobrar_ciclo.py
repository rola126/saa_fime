"""Comando: al empezar el ciclo, carga su cuota interna a cada alumno activo.

Lo corre el contenedor cada hora (``docker/entrypoint.sh``): así también le llega a
quien se agrega después al padrón, y repetirlo no cobra dos veces.
"""

from django.core.management.base import BaseCommand

from pagos.adeudos import cobrar_el_ciclo


class Command(BaseCommand):
    """Carga la cuota del ciclo a quien le falte."""

    help = "Al empezar el ciclo, carga su cuota interna a cada alumno activo."

    def handle(self, *args, **options):
        """Dice a cuántos; si no había nada que cargar, no dice nada."""
        for cuota, cuantos in cobrar_el_ciclo().items():
            self.stdout.write(f"{cuota}: se cargó a {cuantos}.")
