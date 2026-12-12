from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from constancias.models import TipoDocumento

TIPOS = [
    ("Constancia de Estudios",
     "A quien corresponda:\n\nPor medio de la presente se hace constar que <b>{nombre}</b>, con matrícula "
     "<b>{matricula}</b>, es alumno(a) regular de la carrera de <b>{carrera}</b>, cursando el semestre "
     "<b>{semestre}</b> en el periodo <b>{periodo}</b>.\n\nSe extiende la presente a petición del "
     "interesado el día {fecha}, para los fines legales que a él convengan.", 30),
    ("Constancia de Terminación de Estudios",
     "A quien corresponda:\n\nSe hace constar que <b>{nombre}</b>, con matrícula <b>{matricula}</b>, "
     "concluyó satisfactoriamente la totalidad de los créditos de la carrera de <b>{carrera}</b>, "
     "con un promedio general de <b>{promedio}</b>.\n\nSe extiende la presente el día {fecha}, para "
     "los fines que al interesado convengan.", 100),
]


class Command(BaseCommand):
    help = "Crea plantillas de documento iniciales y (opcional) el usuario administrador."

    def add_arguments(self, p):
        p.add_argument("--admin-user")
        p.add_argument("--admin-password")

    def handle(self, *a, **o):
        for nombre, cuerpo, costo in TIPOS:
            TipoDocumento.objects.get_or_create(nombre=nombre, defaults=dict(cuerpo=cuerpo, costo=costo))
        if o["admin_user"] and o["admin_password"]:
            User.objects.create_superuser(o["admin_user"], password=o["admin_password"])
        self.stdout.write(self.style.SUCCESS("Datos iniciales listos."))
