"""Entrada al sistema en dos pasos, módulos y consulta de la bitácora."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import update_last_login
from django.db.models import Q
from django.http import Http404
from rest_framework import generics, serializers
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from constancias.permissions import EsAdministrador
from constancias.throttles import LoginPorUsuarioThrottle

from . import segundo_paso
from .bitacora import anotar
from .models import EstadoModulo, Evento
from .modulos import MODULOS, Modulo, encendidos

CODIGO_MALO = "El código no es correcto o ya se usó. Espera el siguiente."


class EntradaSerializer(TokenObtainPairSerializer):
    """Usuario, contraseña y el código de la app; sin él, lo pide."""

    codigo = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        """Los tokens solo salen con la contraseña y el código correctos."""
        tokens = super().validate(attrs)
        codigo = attrs.get("codigo", "").strip()
        if not codigo:
            return {
                "falta_codigo": True,
                "configurar": segundo_paso.preparar(self.user),
            }
        if not segundo_paso.comprobar(self.user, codigo):
            raise serializers.ValidationError({"codigo": [CODIGO_MALO]})
        update_last_login(None, self.user)
        return tokens


class LoginView(TokenObtainPairView):
    """Inicio de sesión con límite de intentos contra fuerza bruta."""

    serializer_class = EntradaSerializer
    throttle_classes = [ScopedRateThrottle, LoginPorUsuarioThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        """Entra, y deja en la bitácora tanto la entrada como el intento fallido."""
        try:
            respuesta = super().post(request, *args, **kwargs)
        except segundo_paso.DemasiadosCodigosError as error:
            raise Throttled(segundo_paso.VENTANA) from error
        except AuthenticationFailed:
            self._anotar_fallo(request, "Contraseña equivocada al entrar")
            raise
        except serializers.ValidationError as error:
            if "codigo" in error.detail:
                self._anotar_fallo(request, "Código equivocado al entrar")
            raise
        if "access" in respuesta.data:
            anotar(request.data["username"], "Entró al sistema", request=request)
        return respuesta

    @staticmethod
    def _anotar_fallo(request, accion: str) -> None:
        """Solo con nombres que existen: hay quien escribe ahí su contraseña."""
        nombre = request.data["username"]
        existe = get_user_model().objects.filter(username=nombre).exists()
        anotar(nombre if existe else "(desconocido)", accion, request=request)


class EstadoSerializer(serializers.Serializer):
    """Encender o apagar."""

    activo = serializers.BooleanField()


class ModulosView(APIView):
    """El catálogo de módulos (solo administrador)."""

    permission_classes = [EsAdministrador]

    @staticmethod
    def datos(modulo: Modulo, activos: set[str]) -> dict:
        """Un módulo como lo ve la pantalla."""
        return {
            "clave": modulo.clave,
            "nombre": modulo.nombre,
            "descripcion": modulo.descripcion,
            "activo": modulo.clave in activos,
            "permisos": [
                {"clave": clave, "etiqueta": etiqueta}
                for clave, etiqueta in modulo.permisos
            ],
        }

    def get(self, request):
        """Todos, encendidos o no, con los permisos que reparten."""
        activos = encendidos()
        return Response([self.datos(m, activos) for m in MODULOS])


class ModuloView(APIView):
    """Encender o apagar un módulo (solo administrador). Sus datos no se tocan."""

    permission_classes = [EsAdministrador]

    def patch(self, request, clave):
        """Vale para todos desde la siguiente petición."""
        modulo = next((m for m in MODULOS if m.clave == clave), None)
        if modulo is None:
            raise Http404
        entrada = EstadoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        EstadoModulo.objects.update_or_create(
            clave=clave, defaults=entrada.validated_data
        )
        return Response(ModulosView.datos(modulo, encendidos()))


class EventoSerializer(serializers.ModelSerializer):
    """Un renglón de la bitácora."""

    class Meta:
        model = Evento
        fields = ["id", "fecha", "usuario", "ip", "accion", "objeto", "detalle"]


class BitacoraView(generics.ListAPIView):
    """Quién hizo qué, lo más reciente primero (solo administrador, solo lectura)."""

    permission_classes = [EsAdministrador]
    serializer_class = EventoSerializer

    def get_queryset(self):
        """Lo que coincida con ``q``; quién vio datos, solo con ``todo``."""
        eventos = Evento.objects.all()
        if "todo" not in self.request.query_params:
            eventos = eventos.filter(consulta=False)
        texto = self.request.query_params.get("q", "").strip()
        if not texto:
            return eventos
        return eventos.filter(
            Q(usuario__icontains=texto)
            | Q(accion__icontains=texto)
            | Q(objeto__icontains=texto)
            | Q(detalle__icontains=texto)
        )
