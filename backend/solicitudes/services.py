"""Qué puede pedir cada alumno, y atender lo que pidió."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from acceso.modulos import encendidos
from constancias.models import (
    Alumno,
    CampoTipo,
    Documento,
    PlanEstudios,
    TipoDocumento,
)
from constancias.serializers import CAMPOS_AUTOMATICOS, del_padron, validar_padron
from pagos.adeudos import exigir_cuotas, lo_que_debe
from pagos.models import Concepto

from .models import Solicitud


def duracion_de(alumno: Alumno) -> int:
    """Semestres de su plan; 0 si no está en el catálogo."""
    plan = PlanEstudios.objects.filter(
        carrera__nombre=alumno.carrera, clave=alumno.plan
    ).first()
    return plan.duracion_semestres if plan else 0


def por_llenar(tipo: TipoDocumento, alumno: Alumno, duracion: int) -> list[CampoTipo]:
    """Lo que el sistema no sabe: ni se pone solo ni viene en el padrón."""
    return [
        c
        for c in tipo.campos.all()
        if c.tipo not in CAMPOS_AUTOMATICOS
        and not del_padron(c, alumno)
        # Sin su plan no se sabe cuántos semestres hay: lo llena la secretaria.
        and (duracion or c.tipo != CampoTipo.Tipo.SEMESTRE)
    ]


def que_puede_pedir(alumno: Alumno) -> list[TipoDocumento]:
    """Los que el administrador puso en línea y le corresponden según el padrón."""

    def le_toca(tipo) -> bool:
        try:
            validar_padron(alumno, tipo)
        except ValidationError:
            return False
        return True

    tipos = TipoDocumento.objects.filter(
        activo=True, en_linea=True, para_empleados=False
    ).prefetch_related("campos")
    return [t for t in tipos if le_toca(t)]


def servicios_para(perfil: str) -> list[dict]:
    """Lo que se le anuncia a ese perfil (``TipoPersona``), con su precio."""
    if "pagos" not in encendidos():
        return []
    suyos = Concepto.objects.filter(activo=True, en_linea=True, para__contains=[perfil])
    return list(suyos.values("id", "nombre", "precio"))


def pedir(alumno: Alumno, tipo: TipoDocumento, campos: dict) -> Solicitud:
    """Deja su solicitud para la secretaria; una a la vez de cada documento."""
    from laboratorios.services import adeudos_de_material

    exigir_cuotas(alumno)
    if tipo.sin_adeudos and (debe := lo_que_debe(alumno)):
        msg = f"Debes {'; '.join(debe)}. Pídelo cuando tu pago ya esté validado."
        raise ValidationError({"tipo": msg})
    if tipo.sin_adeudos and (material := adeudos_de_material(alumno)):
        msg = (
            f"Tienes material pendiente en laboratorios: {'; '.join(material)}. "
            "Devuélvelo o resuélvelo para poder pedirlo."
        )
        raise ValidationError({"tipo": msg})
    suyas = Solicitud.objects.filter(alumno=alumno, tipo=tipo, rechazo="")
    # Si se canceló el que se le hizo, su solicitud volvió a la lista.
    nueva = not suyas.filter(documento__cancelado=True).exists()
    if nueva:
        solicitud, nueva = suyas.get_or_create(
            alumno=alumno,
            tipo=tipo,
            rechazo="",
            documento=None,
            defaults={"campos": campos},
        )
    if not nueva:
        raise ValidationError({"tipo": "Ya lo pediste: te avisamos aquí mismo."})
    return solicitud


def _pendiente(solicitud: Solicitud) -> Solicitud:
    """La misma, apartada para que no la atiendan dos personas a la vez."""
    solicitud = Solicitud.objects.select_for_update().get(pk=solicitud.pk)
    if solicitud.situacion != "pedida":
        msg = "Ya la atendió otra persona. Ciérrala y vuelve a abrirla."
        raise ValidationError({"detail": msg})
    return solicitud


@transaction.atomic
def rechazar(solicitud: Solicitud, usuario, motivo: str) -> None:
    """No se puede hacer: se le dice por qué, y puede pedirlo otra vez."""
    solicitud = _pendiente(solicitud)
    solicitud.rechazo = motivo
    _atendida(solicitud, usuario)


@transaction.atomic
def emitir(solicitud: Solicitud, usuario, hacer) -> Documento:
    """Hace el documento y lo enlaza, o no se hace nada."""
    solicitud = _pendiente(solicitud)
    documento = hacer()
    pedido = (solicitud.alumno_id, solicitud.tipo_id)
    if (documento.alumno_id, documento.tipo_id) != pedido:
        msg = "No es lo que se pidió: es otro alumno u otro documento."
        raise ValidationError({"general": msg})
    solicitud.documento = documento
    _atendida(solicitud, usuario)
    return documento


def _atendida(solicitud: Solicitud, usuario) -> None:
    solicitud.atendida, solicitud.atendida_por = timezone.now(), usuario
    solicitud.save()
