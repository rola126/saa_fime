"""El aviso, lo que cada alumno puede hacer con sus datos y quien lo atiende."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from acceso.bitacora import anotar
from acceso.modulos import encendidos
from constancias.gestion import busca_nombre
from constancias.models import Alumno
from constancias.permissions import EsAdministrador
from solicitudes.views import PortalView

from . import expediente, services
from .models import Peticion
from .serializers import (
    AnotarSerializer,
    AtenderSerializer,
    AvisoSerializer,
    PedirSerializer,
    PeticionSerializer,
)


class AvisoPublicoView(APIView):
    """El aviso vigente, sin cuenta."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        """``None`` si no se ha publicado ninguno o el módulo está apagado."""
        aviso = services.aviso_vigente()
        return Response({"aviso": aviso and AvisoSerializer(aviso).data})


# --- El alumno, en su página -----------------------------------------------
class MisDatosView(PortalView):
    """Lo que puede hacer con sus datos."""

    def initial(self, request, *args, **kwargs):
        """Además de su página, este módulo tiene que estar encendido."""
        if "privacidad" not in encendidos():
            raise NotFound
        super().initial(request, *args, **kwargs)

    def post(self, request):
        """Pide algo sobre ellos."""
        entrada = PedirSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.pedir(**entrada.validated_data, alumno=request.user.alumno)
        return self.datos(request.user)


class EnteradoView(MisDatosView):
    """Dice que leyó el aviso."""

    def post(self, request):
        """Queda la prueba, y sigue a su página."""
        services.enterar(alumno=request.user.alumno)
        return self.datos(request.user)


class MiExpedienteView(MisDatosView):
    """Descarga todo lo que hay de él."""

    http_method_names = ["get"]

    def get(self, request):
        """Sin esperar a que nadie se lo dé."""
        quien = request.user.get_username()
        anotar(quien, "Descargó todos sus datos", request=request)
        return expediente.en_excel(request.user.alumno)


# --- Quien atiende ---------------------------------------------------------
class AvisoView(APIView):
    """El aviso vigente y cuántos lo han leído; publicar otro es del administrador."""

    def get_permissions(self):
        """Leerlo, cualquiera del módulo."""
        solo_lee = self.request.method in SAFE_METHODS
        return [IsAuthenticated() if solo_lee else EsAdministrador()]

    def get(self, request):
        """Vacío mientras no haya uno."""
        aviso = services.aviso_vigente()
        if aviso is None:
            return Response({"aviso": None, "enterados": 0})
        return Response(
            {
                "aviso": AvisoSerializer(aviso).data,
                "enterados": aviso.enterados.count(),
            }
        )

    def post(self, request):
        """Una versión nueva: todos la tienen que leer otra vez."""
        entrada = AvisoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        entrada.save(publicado_por=request.user)
        return Response(entrada.data, status=status.HTTP_201_CREATED)


class PeticionViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Lo que piden sobre sus datos; lo que vence antes, primero."""

    lookup_value_regex = r"\d+"
    serializer_class = PeticionSerializer

    def get_queryset(self):
        """En la lista, las que se buscan."""
        qs = Peticion.objects.select_related("alumno", "registrada_por", "atendida_por")
        if self.action != "list":
            return qs
        params = self.request.query_params
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                Q(alumno__matricula__icontains=texto) | busca_nombre("nombre", texto)
            )
        if params.get("estado") == "atendidas":
            return qs.exclude(resultado="").order_by("-atendida")
        return qs.filter(resultado="").order_by("limite", "id")

    def create(self, request):
        """La de quien la pide en persona."""
        entrada = AnotarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nueva = services.pedir(**entrada.validated_data, registrada_por=request.user)
        datos = self.get_serializer(nueva).data
        return Response(datos, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def atender(self, request, pk=None):
        """Cómo terminó, y qué se le contesta."""
        entrada = AtenderSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.atender(self.get_object(), request.user, **entrada.validated_data)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["get"])
    def excel(self, request, pk=None):
        """Todo lo que hay de quien la pidió, para dárselo."""
        peticion = self.get_object()
        alumno = get_object_or_404(Alumno, pk=peticion.alumno_id)
        quien = request.user.get_username()
        accion = "Descargó todos los datos de una persona"
        anotar(quien, accion, alumno.matricula, peticion.folio, request)
        return expediente.en_excel(alumno)
