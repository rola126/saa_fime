"""Para cuando el único administrador pierde su celular y no puede entrar."""

from django.core.management.base import BaseCommand, CommandError

from acceso.bitacora import anotar
from acceso.models import SegundoPaso


class Command(BaseCommand):
    """Quita la app de códigos de un usuario."""

    help = "Quita la app de códigos de un usuario; la configura otra vez al entrar."

    def add_arguments(self, parser):
        """Pide el nombre de usuario."""
        parser.add_argument("usuario")

    def handle(self, *args, usuario, **options):
        """Borra su segundo paso y lo anota en la bitácora."""
        borrados, _ = SegundoPaso.objects.filter(usuario__username=usuario).delete()
        if not borrados:
            raise CommandError(f"{usuario} no tiene app de códigos.")
        anotar("(servidor)", "Quitó la app de códigos", usuario)
        self.stdout.write(f"Listo. {usuario} la configura al volver a entrar.")
