"""El aviso vigente, quién lo leyó y las peticiones sobre datos personales."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from acceso.modulos import encendidos
from constancias.models import Alumno
from constancias.periodos import habiles_despues

from .models import Aviso, Enterado, Peticion

# Días hábiles para contestar, según la Ley General de Protección de Datos Personales
# en Posesión de Sujetos Obligados (artículo 45 en la versión de marzo de 2025).
# shortcut: tomado de un resumen; confirmarlo con la Unidad de Transparencia.
DIAS_PARA_CONTESTAR = 20


def aviso_vigente() -> Aviso | None:
    """El último publicado, si el módulo está encendido."""
    return Aviso.objects.first() if "privacidad" in encendidos() else None


def por_leer(alumno: Alumno) -> Aviso | None:
    """El vigente, mientras no diga que lo leyó."""
    aviso = aviso_vigente()
    leido = Enterado.objects.filter(aviso=aviso, alumno=alumno).exists()
    return None if leido else aviso


def enterar(**quien) -> None:
    """Deja la prueba de que ``alumno`` o ``ficha`` leyó el vigente, una sola vez."""
    if aviso := aviso_vigente():
        Enterado.objects.get_or_create(aviso=aviso, **quien)


def pedir(derecho: str, detalle: str, *, alumno=None, nombre="", **otros) -> Peticion:
    """Deja la petición, con el día límite para contestarla."""
    datos = {
        "nombre": alumno.nombre if alumno else nombre,
        "detalle": detalle,
        "limite": habiles_despues(timezone.localdate(), DIAS_PARA_CONTESTAR),
        **otros,
    }
    if alumno is None:
        return Peticion.objects.create(derecho=derecho, **datos)
    peticion, nueva = Peticion.objects.get_or_create(
        alumno=alumno, derecho=derecho, resultado="", defaults=datos
    )
    if not nueva:
        msg = f"Ya hay una igual sin contestar: {peticion.folio}."
        raise ValidationError({"derecho": msg})
    return peticion


@transaction.atomic
def atender(peticion: Peticion, usuario, resultado: str, respuesta: str) -> None:
    """Cómo terminó y qué se le contesta; una sola vez."""
    peticion = Peticion.objects.select_for_update().get(pk=peticion.pk)
    if peticion.resultado:
        msg = "Ya la atendió otra persona. Ciérrala y vuelve a abrirla."
        raise ValidationError({"detail": msg})
    peticion.resultado, peticion.respuesta = resultado, respuesta
    peticion.atendida, peticion.atendida_por = timezone.now(), usuario
    peticion.save()
