"""Comando: carga plantillas iniciales y, opcionalmente, el administrador."""

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from constancias.models import TipoDocumento

CIERRE = (
    "Se extiende la presente a petición del interesado, "
    "para los fines legales a que haya lugar."
)

TIPOS = [
    (
        "Constancia de Estudios",
        "A quien corresponda:\n\nPor medio de la presente se hace constar que "
        "<b>{nombre}</b>, con matrícula <b>{matricula}</b>, es alumno(a) regular "
        "de la carrera de <b>{carrera}</b>, cursando el semestre <b>{semestre}</b> "
        "en el periodo <b>{periodo}</b>.\n\n" + CIERRE,
        30,
    ),
    (
        "Constancia de Terminación de Estudios",
        "A quien corresponda:\n\nSe hace constar que <b>{nombre}</b>, con matrícula "
        "<b>{matricula}</b>, concluyó satisfactoriamente la totalidad de los "
        "créditos de la carrera de <b>{carrera}</b>, con un promedio general de "
        "<b>{promedio}</b>.\n\n" + CIERRE,
        100,
    ),
]


class Command(BaseCommand):
    """Crea plantillas de documento iniciales y (opcional) el administrador."""

    help = "Crea plantillas de documento iniciales y (opcional) el administrador."

    def add_arguments(self, parser):
        """Declara las opciones del administrador."""
        parser.add_argument("--admin-user")
        parser.add_argument("--admin-password")

    def handle(self, *args, **options):
        """Crea los datos iniciales sin duplicar."""
        for nombre, cuerpo, costo in TIPOS:
            TipoDocumento.objects.get_or_create(
                nombre=nombre, defaults={"cuerpo": cuerpo, "costo": costo}
            )
        if options["admin_user"] and options["admin_password"]:
            User.objects.create_superuser(
                options["admin_user"], password=options["admin_password"]
            )
        self.stdout.write(self.style.SUCCESS("Datos iniciales listos."))
