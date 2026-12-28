"""Comando: arma el horario de un semestre.

Lo lanza la pantalla (``horarios.views_armado``) aparte del servidor web: tarda unos
tres minutos y va con menos prioridad, para no frenar a los demás.
"""

import logging
import os

from django.core.management.base import BaseCommand
from django.utils import timezone

from horarios.models import Armado

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Arma y deja dicho cómo quedó."""

    help = "Arma el horario de un semestre («2027-2») respetando lo puesto a mano."

    def add_arguments(self, parser):
        """El semestre."""
        parser.add_argument("periodo")

    def handle(self, *args, **options):
        """Pase lo que pase, avisa que terminó."""
        # Se carga aquí: pesa, y solo hace falta para esto.
        from horarios.armar import Armador, CambioMientrasError

        if hasattr(os, "nice"):  # en Windows no hay
            os.nice(10)
        armado = Armado.objects.get(periodo=options["periodo"])
        try:
            resultado = Armador(armado.periodo, sabado=armado.sabado).armar()
        except CambioMientrasError:
            msg = "Alguien cambió algo a mano mientras se armaba. Vuelve a armarlo."
            resultado = {"error": msg}
        except Exception:
            logger.exception("No se pudo armar el horario de %s", armado.periodo)
            resultado = {"error": "Algo falló y no se cambió nada. Vuelve a armarlo."}
        Armado.objects.filter(pk=armado.pk).update(
            termino=timezone.now(), resultado=resultado
        )
