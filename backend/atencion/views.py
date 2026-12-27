"""API de Atención: gestión del personal y buzón del alumno."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Case, Count, Q, When
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.serializers import ValidationError

from acceso.modulos import encendidos
from constancias.busqueda import _numero_de_folio
from constancias.gestion import busca_nombre
from constancias.models import Alumno, permisos_de
from constancias.periodos import habiles_despues
from solicitudes.views import PortalView

from .models import Caso, RespuestaCaso
from .serializers import (
    AtenderCasoSerializer,
    CasoDetalleSerializer,
    CasoSerializer,
    MensajeSerializer,
    NuevoCasoSerializer,
)

DIAS_RESPUESTA = 5
MAX_POR_CONTESTAR = 5


def sin_cerrar(**cual) -> Caso:
    """El caso, apartado para que dos personas a la vez no se encimen."""
    caso = get_object_or_404(Caso.objects.select_for_update(), **cual)
    if caso.estado == Caso.Estado.CERRADA:
        raise ValidationError({"detail": "Este caso ya está cerrado."})
    return caso


class AtiendeAtencion(IsAuthenticated):
    """El administrador o quien tiene permiso para atender y responder casos."""

    message = "No tienes permiso para atender casos de Atención."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).atiende_atencion
        )


class CasoViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Bandeja de dudas, quejas y sugerencias para el personal."""

    lookup_value_regex = r"\d+"

    def get_permissions(self):
        """Consultar va con entrar; mover, responder o cerrar requiere atender."""
        solo_ver = self.action in ("list", "retrieve", "resumen", "personas")
        return [IsAuthenticated() if solo_ver else AtiendeAtencion()]

    def get_serializer_class(self):
        """El listado no carga las respuestas."""
        if self.action in ("retrieve", "atender", "responder", "cerrar"):
            return CasoDetalleSerializer
        return CasoSerializer

    def get_queryset(self):
        """Filtra por estado, categoría, tipo o búsqueda."""
        qs = Caso.objects.select_related("alumno", "asignado_a")
        if self.action != "list":
            return qs.prefetch_related("respuestas__autor_personal", "respuestas__caso")
        params = self.request.query_params
        estado = params.get("estado", "abiertos")
        if estado == "abiertos":
            # Primero lo que falta contestar, y de eso, lo que vence antes.
            contestada = Q(estado=Caso.Estado.RESPONDIDA)
            qs = qs.filter(estado__in=Caso.ABIERTOS).order_by(
                Case(When(contestada, then=1), default=0), "limite", "id"
            )
        elif estado == "vencidos":
            qs = qs.filter(
                estado__in=Caso.POR_CONTESTAR,
                limite__lt=timezone.localdate(),
            )
        elif estado in dict(Caso.Estado.choices):
            qs = qs.filter(estado=estado)
        if categoria := params.get("categoria", "").strip():
            qs = qs.filter(categoria=categoria)
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if texto := params.get("q", "").strip()[:60]:
            filtro = (
                busca_nombre("asunto", texto)
                | busca_nombre("alumno__nombre", texto)
                | Q(alumno__matricula__icontains=texto)
            )
            if (numero := _numero_de_folio(texto, "AT")) is not None:
                filtro |= Q(pk=numero)
            qs = qs.filter(filtro)
        return qs

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def atender(self, request, pk=None):
        """Asigna responsable o pasa el caso a ``en_atencion``."""
        caso = sin_cerrar(pk=pk)
        entrada = AtenderCasoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        cambios = []
        if "asignado_a" in entrada.validated_data:
            caso.asignado_a = entrada.validated_data["asignado_a"]
            cambios.append("asignado_a")
        if "estado" in entrada.validated_data:
            caso.estado = entrada.validated_data["estado"]
            cambios.append("estado")
        elif caso.estado == Caso.Estado.ABIERTA and caso.asignado_a_id:
            caso.estado = Caso.Estado.EN_ATENCION
            cambios.append("estado")
        if cambios:
            caso.save(update_fields=cambios)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def responder(self, request, pk=None):
        """Agrega respuesta del personal y marca el caso como respondido."""
        caso = sin_cerrar(pk=pk)
        entrada = MensajeSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        RespuestaCaso.objects.create(
            caso=caso,
            autor_personal=request.user,
            de_alumno=False,
            mensaje=entrada.validated_data["mensaje"].strip(),
        )
        caso.estado = Caso.Estado.RESPONDIDA
        cambios = ["estado"]
        if not caso.respondido:
            caso.respondido = timezone.now()
            cambios.append("respondido")
        if not caso.asignado_a_id:
            caso.asignado_a = request.user
            cambios.append("asignado_a")
        caso.save(update_fields=cambios)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def cerrar(self, request, pk=None):
        """Da por cerrado un caso, si ya se le contestó al alumno."""
        caso = sin_cerrar(pk=pk)
        if not caso.respondido:
            msg = "Contéstale antes de cerrarlo, para que sepa en qué quedó."
            raise ValidationError({"detail": msg})
        caso.estado = Caso.Estado.CERRADA
        caso.cerrado = timezone.now()
        caso.save(update_fields=["estado", "cerrado"])
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=False)
    def personas(self, request):
        """Personal activo que puede atender casos."""
        lista = [
            {"id": u.pk, "nombre": u.get_full_name() or u.get_username()}
            for u in get_user_model().objects.filter(is_active=True)
            if permisos_de(u).atiende_atencion
        ]
        return Response(lista)

    @action(detail=False)
    def resumen(self, request):
        """Indicadores rápidos para bandeja e Inicio."""
        hoy = timezone.localdate()
        base = Caso.objects.all()
        respondidos = base.filter(respondido__isnull=False).values_list(
            "creado", "respondido"
        )
        dias = [(r - c).total_seconds() / 86400 for c, r in respondidos]
        promedio = round(sum(dias) / len(dias), 1) if dias else None
        por_categoria = {
            fila["categoria"]: fila["total"]
            for fila in base.filter(estado__in=Caso.ABIERTOS)
            .values("categoria")
            .annotate(total=Count("id"))
        }
        return Response(
            {
                "abiertos": base.filter(estado__in=Caso.ABIERTOS).count(),
                "vencidos": base.filter(
                    estado__in=Caso.POR_CONTESTAR,
                    limite__lt=hoy,
                ).count(),
                "respondidos": base.filter(respondido__isnull=False).count(),
                "dias_promedio": promedio,
                "por_categoria": por_categoria,
            }
        )


class MisCasosView(PortalView):
    """El alumno abre una duda, queja o sugerencia desde su página."""

    def initial(self, request, *args, **kwargs):
        """Exige el módulo Atención encendido además de la sesión del alumno."""
        if "atencion" not in encendidos():
            raise NotFound
        super().initial(request, *args, **kwargs)

    @transaction.atomic
    def post(self, request):
        """Abre un caso nuevo (máximo 5 sin contestar por alumno)."""
        alumno = Alumno.objects.select_for_update().get(pk=request.user.alumno_id)
        esperan = Caso.objects.filter(alumno=alumno, estado__in=Caso.POR_CONTESTAR)
        if esperan.count() >= MAX_POR_CONTESTAR:
            msg = (
                f"Ya tienes {MAX_POR_CONTESTAR} casos sin contestar. "
                "Espera a que te respondan alguno para enviar otro."
            )
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)
        entrada = NuevoCasoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        Caso.objects.create(
            alumno=alumno,
            **entrada.validated_data,
            limite=habiles_despues(timezone.localdate(), DIAS_RESPUESTA),
        )
        return self.datos(request.user)


class ResponderMiCasoView(MisCasosView):
    """El alumno contesta un seguimiento dentro de su propio caso."""

    @transaction.atomic
    def post(self, request, pk: int):
        """Agrega mensaje del alumno y reabre ``respondida`` → ``en_atencion``.

        Si ya se le había contestado, el plazo vuelve a empezar.
        """
        caso = sin_cerrar(pk=pk, alumno=request.user.alumno)
        entrada = MensajeSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        RespuestaCaso.objects.create(
            caso=caso,
            de_alumno=True,
            mensaje=entrada.validated_data["mensaje"].strip(),
        )
        if caso.estado == Caso.Estado.RESPONDIDA:
            caso.estado = Caso.Estado.EN_ATENCION
            caso.limite = habiles_despues(timezone.localdate(), DIAS_RESPUESTA)
            caso.save(update_fields=["estado", "limite"])
        return self.datos(request.user)
