"""Gestión desde el sistema (solo administrador): usuarios, carreras y tipos.

Es la versión de uso diario de lo que también se puede hacer en ``/admin/``. Nada se
borra: los usuarios se desactivan y las carreras y planes se marcan como inactivos,
porque los documentos ya emitidos dependen de ellos.
"""

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count
from rest_framework import mixins, serializers, viewsets

from .models import Alumno, Carrera, Documento, PlanEstudios, TipoDocumento
from .permissions import EsAdministrador
from .serializers import _imprimible

User = get_user_model()
logger = logging.getLogger(__name__)


class _SinBorrado(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Base: solo el administrador; se lista, crea y edita (PATCH), nunca se borra."""

    permission_classes = [EsAdministrador]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]


# --- Usuarios --------------------------------------------------------------------


class UsuarioSerializer(serializers.ModelSerializer):
    """Usuario con su rol: administrador (``is_staff``) o secretaria."""

    es_admin = serializers.BooleanField(
        source="is_staff", required=False, default=False
    )
    password = serializers.CharField(
        write_only=True,
        required=False,
        trim_whitespace=False,
        max_length=128,
        style={"input_type": "password"},
    )
    documentos = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "first_name", "last_name", "email", "es_admin",
            "is_active", "password", "last_login", "documentos",
        ]  # fmt: skip
        read_only_fields = ["last_login"]
        extra_kwargs = {
            "username": {
                "error_messages": {"unique": "Ya existe un usuario con ese nombre."}
            },
            "first_name": {"max_length": 100},
            "last_name": {"max_length": 100},
        }

    def get_documentos(self, obj) -> int:
        """Cuántos documentos ha emitido (el listado ya lo trae calculado)."""
        if hasattr(obj, "documentos"):
            return obj.documentos
        return Documento.objects.filter(emitido_por=obj).count()

    def validate_username(self, valor: str) -> str:
        """El nombre de usuario no se cambia: los documentos quedan a su nombre."""
        if self.instance and valor != self.instance.username:
            raise serializers.ValidationError(
                "El nombre de usuario no se puede cambiar."
            )
        return valor

    def validate(self, attrs):
        """Contraseña obligatoria al crear y válida; no dejarse sin acceso."""
        usuario = self.instance
        password = attrs.get("password")
        if usuario is None and not password:
            raise serializers.ValidationError({"password": "Escribe una contraseña."})
        if password:
            candidato = usuario or User(
                username=attrs.get("username", ""),
                first_name=attrs.get("first_name", ""),
                last_name=attrs.get("last_name", ""),
                email=attrs.get("email", ""),
            )
            try:
                validate_password(password, candidato)
            except DjangoValidationError as error:
                raise serializers.ValidationError(
                    {"password": list(error.messages)}
                ) from error
        if usuario and usuario.pk == self.context["request"].user.pk:
            if not attrs.get("is_staff", usuario.is_staff):
                raise serializers.ValidationError(
                    {"es_admin": "No puedes quitarte tu propio rol de administrador."}
                )
            if not attrs.get("is_active", usuario.is_active):
                raise serializers.ValidationError(
                    {"is_active": "No puedes desactivar tu propia cuenta."}
                )
        return attrs

    def create(self, validated_data):
        """Crea el usuario; un administrador también es superusuario de /admin/."""
        password = validated_data.pop("password")
        usuario = User(**validated_data)
        usuario.is_superuser = usuario.is_staff
        usuario.set_password(password)
        usuario.save()
        return usuario

    def update(self, instance, validated_data):
        """Edita datos, rol y estado; con ``password`` la restablece."""
        password = validated_data.pop("password", None)
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.is_superuser = instance.is_staff
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class UsuarioViewSet(_SinBorrado):
    """Alta, edición y baja lógica (desactivar) de usuarios."""

    serializer_class = UsuarioSerializer
    queryset = User.objects.annotate(documentos=Count("documento")).order_by(
        "-is_active", "-is_staff", "username"
    )

    def perform_create(self, serializer):
        """Deja constancia de quién creó la cuenta."""
        usuario = serializer.save()
        logger.info("Usuario %s creado por %s", usuario.username, self.request.user)

    def perform_update(self, serializer):
        """Deja constancia de quién cambió la cuenta y si se restableció la clave."""
        usuario = serializer.save()
        logger.info(
            "Usuario %s modificado por %s (contraseña restablecida: %s)",
            usuario.username,
            self.request.user,
            "password" in serializer.validated_data,
        )


# --- Carreras y planes -------------------------------------------------------------


class PlanGestionSerializer(serializers.ModelSerializer):
    """Plan de estudios; su clave y su carrera no cambian después de creado."""

    carrera = serializers.PrimaryKeyRelatedField(queryset=Carrera.objects.all())

    class Meta:
        model = PlanEstudios
        fields = ["id", "carrera", "clave", "duracion_semestres", "activo"]
        validators = []  # la unicidad se revisa abajo, con un mensaje claro

    def validate_clave(self, valor: str) -> str:
        """La clave se imprime en el documento."""
        return _imprimible(valor.strip())

    def validate(self, attrs):
        """Una clave por carrera, y ni clave ni carrera cambian al editar."""
        if self.instance:
            for campo in ("carrera", "clave"):
                if campo in attrs and attrs[campo] != getattr(self.instance, campo):
                    raise serializers.ValidationError(
                        {campo: "No se puede cambiar; crea un plan nuevo."}
                    )
        else:
            repetido = PlanEstudios.objects.filter(
                carrera=attrs["carrera"], clave=attrs["clave"]
            ).exists()
            if repetido:
                raise serializers.ValidationError(
                    {"clave": "Esa carrera ya tiene un plan con esa clave."}
                )
        return attrs


class PlanViewSet(
    mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    """Alta de planes y cambio de duración o estado."""

    permission_classes = [EsAdministrador]
    http_method_names = ["post", "patch", "head", "options"]
    serializer_class = PlanGestionSerializer
    queryset = PlanEstudios.objects.all()


class CarreraGestionSerializer(serializers.ModelSerializer):
    """Carrera con todos sus planes (activos e inactivos)."""

    planes = PlanGestionSerializer(many=True, read_only=True)

    class Meta:
        model = Carrera
        fields = ["id", "nombre", "siglas", "activa", "planes"]
        extra_kwargs = {"nombre": {"validators": []}}  # la unicidad se revisa abajo

    def validate_nombre(self, valor: str) -> str:
        """El nombre se imprime en los documentos y no se repite."""
        valor = _imprimible(valor.strip())
        otras = Carrera.objects.filter(nombre=valor)
        if self.instance:
            otras = otras.exclude(pk=self.instance.pk)
        if otras.exists():
            raise serializers.ValidationError("Ya existe una carrera con ese nombre.")
        return valor

    def validate_siglas(self, valor: str) -> str:
        """Las siglas también se imprimen."""
        return _imprimible(valor.strip())

    @transaction.atomic
    def update(self, instance, validated_data):
        """Al renombrar, los alumnos ya registrados pasan al nombre nuevo."""
        anterior = instance.nombre
        carrera = super().update(instance, validated_data)
        if carrera.nombre != anterior:
            Alumno.objects.filter(carrera=anterior).update(carrera=carrera.nombre)
        return carrera


class CarreraViewSet(_SinBorrado):
    """Carreras del catálogo con sus planes."""

    serializer_class = CarreraGestionSerializer
    queryset = Carrera.objects.prefetch_related("planes")


# --- Tipos de documento ------------------------------------------------------------


class TipoGestionSerializer(serializers.ModelSerializer):
    """Opciones de un tipo; el texto de la hoja y los campos se editan en /admin/."""

    clave = serializers.CharField(read_only=True)
    documentos = serializers.SerializerMethodField()

    class Meta:
        model = TipoDocumento
        fields = [
            "id", "clave", "nombre", "formato", "folio_prefijo", "firmante_cargo",
            "firmante_nombre", "activo", "lleva_pago", "acepta_planes_inactivos",
            "documentos",
        ]  # fmt: skip
        read_only_fields = ["nombre"]

    def get_documentos(self, obj) -> int:
        """Cuántos documentos de este tipo se han emitido."""
        if hasattr(obj, "documentos"):
            return obj.documentos
        return obj.documento_set.count()

    def validate_firmante_cargo(self, valor: str) -> str:
        """El cargo se imprime en la hoja."""
        return _imprimible(valor.strip())

    def validate_firmante_nombre(self, valor: str) -> str:
        """El nombre del firmante se imprime en la hoja."""
        return _imprimible(valor.strip())

    def validate(self, attrs):
        """El nombre del firmante va con su cargo; no dejar documentos sin cobrar."""
        tipo = self.instance
        cargo = attrs.get("firmante_cargo", tipo.firmante_cargo)
        nombre = attrs.get("firmante_nombre", tipo.firmante_nombre)
        if nombre and not cargo:
            raise serializers.ValidationError(
                {"firmante_cargo": "Escribe también el cargo del firmante."}
            )
        if tipo.lleva_pago and attrs.get("lleva_pago") is False:
            pendientes = Documento.objects.filter(
                tipo=tipo, estado_pago=Documento.Pago.PENDIENTE
            ).count()
            if pendientes:
                raise serializers.ValidationError(
                    {
                        "lleva_pago": f"Hay {pendientes} documento(s) de este tipo "
                        "sin pagar: registra su pago o cancélalos antes de quitar "
                        "el control de pago."
                    }
                )
        return attrs


class TipoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Tipos de documento (también los inactivos) y sus opciones."""

    permission_classes = [EsAdministrador]
    pagination_class = None
    http_method_names = ["get", "patch", "head", "options"]
    serializer_class = TipoGestionSerializer
    queryset = TipoDocumento.objects.annotate(documentos=Count("documento"))
