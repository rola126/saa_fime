"""Comando: guarda qué clases tocaban en los días que ya pasaron.

Lo corre el contenedor cada hora (``docker/entrypoint.sh``): así, aunque nadie entre en
varios días, cambiar el horario no cambia la asistencia de antes.
"""

from django.core.management.base import BaseCommand

from horarios.asistencia import poner_al_dia


class Command(BaseCommand):
    """Toma el horario de los días que faltan; repetirlo no hace nada."""

    help = "Guarda qué clases tocaban en los días que ya pasaron, para la asistencia."

    def handle(self, *args, **options):
        """No dice nada."""
        poner_al_dia()
