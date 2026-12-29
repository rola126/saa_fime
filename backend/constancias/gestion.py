"""Gestión desde el sistema: usuarios, carreras y tipos.

Solo del administrador, menos lo que también abre ``ConfiguraTramites``.

Es la versión de uso diario de lo que también se puede hacer en ``/admin/``. Nada se
borra: los usuarios se desactivan y las carreras y planes se marcan como inactivos,
porque los documentos ya emitidos dependen de ellos.
"""

import logging
import re
import secrets
import string
import unicodedata

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from acceso.bitacora import anotar
from acceso.models import SegundoPaso

from . import empleados, padron, plantillas
from .models import (
    INTERRUPTORES,
    Alumno,
    CampoTipo,
    CargaPadron,
    Carrera,
    Documento,
    Empleado,
    GrupoPermisos,
    PeriodoVacacional,
    Permisos,
    PlanEstudios,
    Puesto,
    TipoDocumento,
    permisos_propios,
)
from .pdf import rango_de_fechas
from .permissions import ConfiguraTramites, EsAdministrador, LlevaAlumnos
from .roles_optimos import (
    PLANTILLAS_GRUPOS,
    PLANTILLAS_POR_CLAVE,
    permisos_de_plantilla,
)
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


# --- Usuarios y grupos -----------------------------------------------------------


class PermisosSerializer(serializers.ModelSerializer):
    """Lo que se le da a una persona o a un grupo."""

    documentos = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=TipoDocumento.objects.all()
    )

    class Meta:
        model = Permisos
        fields = [*INTERRUPTORES, "documentos"]


class PermisosPropiosSerializer(PermisosSerializer):
    """Los de una persona: además, lo que se le quita aunque lo dé su grupo."""

    quitados = serializers.ListField(
        child=serializers.ChoiceField(choices=INTERRUPTORES), required=False
    )
    documentos_quitados = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=TipoDocumento.objects.all()
    )

    class Meta(PermisosSerializer.Meta):
        fields = [
            *PermisosSerializer.Meta.fields, "quitados", "documentos_quitados"
        ]  # fmt: skip


class GrupoSerializer(PermisosSerializer):
    """Un grupo con sus permisos; lo que no se manda al crearlo, no lo da."""

    personas = serializers.IntegerField(source="miembros.count", read_only=True)
    miembros = serializers.SerializerMethodField()

    class Meta:
        model = GrupoPermisos
        fields = [
            "id",
            "nombre",
            "personas",
            "miembros",
            *PermisosSerializer.Meta.fields,
        ]
        extra_kwargs = {
            "nombre": {
                "error_messages": {"unique": "Ya existe un grupo con ese nombre."}
            },
        }

    def get_miembros(self, obj) -> list[int]:
        """IDs de usuarios que pertenecen al grupo."""
        return [p.usuario_id for p in obj.miembros.all()]


class AplicarPlantillaSerializer(serializers.Serializer):
    """Aplicar una plantilla por clave o todas las faltantes."""

    clave = serializers.CharField(required=False, allow_blank=False, max_length=60)
    todas = serializers.BooleanField(required=False, default=False)
    actualizar_existentes = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        """Exige ``clave`` válida o ``todas=True``."""
        if attrs.get("todas"):
            return attrs
        clave = attrs.get("clave")
        if not clave or clave not in PLANTILLAS_POR_CLAVE:
            raise serializers.ValidationError(
                {"clave": "Elige una plantilla de grupo válida."}
            )
        return attrs


class MiembrosGrupoSerializer(serializers.Serializer):
    """Usuarios no administradores que deben quedar dentro de un grupo."""

    usuarios = serializers.ListField(
        child=serializers.IntegerField(), required=True, max_length=2000
    )

    def validate_usuarios(self, valor: list[int]) -> list[int]:
        """Solo usuarios existentes que no sean administradores."""
        ids = list(dict.fromkeys(valor))
        if not ids:
            return []
        encontrados = dict(
            User.objects.filter(pk__in=ids).values_list("pk", "is_staff")
        )
        if len(encontrados) != len(ids):
            raise serializers.ValidationError("Alguno de los usuarios no existe.")
        if any(encontrados.values()):
            raise serializers.ValidationError(
                "Los administradores ya tienen todo; no se agregan a grupos."
            )
        return ids


class GrupoViewSet(viewsets.ModelViewSet):
    """Alta, edición, plantillas, miembros y borrado de grupos."""

    permission_classes = [EsAdministrador]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    serializer_class = GrupoSerializer
    queryset = GrupoPermisos.objects.prefetch_related("documentos", "miembros")

    def perform_destroy(self, instance):
        """Con gente adentro no se borra: perderían sus permisos sin aviso."""
        if instance.miembros.exists():
            msg = "Tiene personas: quítalas primero del grupo en Usuarios."
            raise serializers.ValidationError({"detail": msg})
        instance.delete()

    @action(detail=False, methods=["get"])
    def plantillas(self, request):
        """Catálogo de grupos recomendados y si ya existen o coinciden."""
        existentes = {
            g.nombre.strip().casefold(): g for g in GrupoPermisos.objects.all()
        }
        salida = []
        for p in PLANTILLAS_GRUPOS:
            permisos = permisos_de_plantilla(p)
            actual = existentes.get(p.nombre.strip().casefold())
            coincide = actual is not None and all(
                getattr(actual, campo) == valor for campo, valor in permisos.items()
            )
            salida.append(
                {
                    "clave": p.clave,
                    "nombre": p.nombre,
                    "quien": p.quien,
                    "resumen": p.resumen,
                    "segregacion": p.segregacion,
                    "permisos": permisos,
                    "grupo_id": actual.pk if actual else None,
                    "coincide": coincide,
                }
            )
        return Response(salida)

    @action(detail=False, methods=["post"], url_path="aplicar-plantilla")
    @transaction.atomic
    def aplicar_plantilla(self, request):
        """Crea o actualiza uno o todos los grupos desde el catálogo recomendado."""
        entrada = AplicarPlantillaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        es_todas = datos.get("todas", False)
        actualizar = datos.get("actualizar_existentes", False)
        objetivos = (
            PLANTILLAS_GRUPOS if es_todas else (PLANTILLAS_POR_CLAVE[datos["clave"]],)
        )
        creados, actualizados = [], []
        ultimo_grupo = None
        for p in objetivos:
            permisos = permisos_de_plantilla(p)
            grupo = GrupoPermisos.objects.filter(nombre__iexact=p.nombre).first()
            if grupo is None:
                grupo = GrupoPermisos.objects.create(nombre=p.nombre, **permisos)
                creados.append(grupo.nombre)
            elif not es_todas or actualizar:
                for campo, valor in permisos.items():
                    setattr(grupo, campo, valor)
                grupo.save()
                if permisos.get("todos_los_documentos"):
                    grupo.documentos.clear()
                actualizados.append(grupo.nombre)
            ultimo_grupo = grupo
        respuesta = {"creados": creados, "actualizados": actualizados}
        if not es_todas and ultimo_grupo is not None:
            refrescado = self.get_queryset().get(pk=ultimo_grupo.pk)
            respuesta["grupo"] = GrupoSerializer(refrescado).data
        return Response(respuesta)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def miembros(self, request, pk=None):
        """Sincroniza quién pertenece a este grupo (solo personal no admin)."""
        grupo = self.get_object()
        entrada = MiembrosGrupoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        ids = set(entrada.validated_data["usuarios"])
        for permiso_actual in list(grupo.miembros.all()):
            if permiso_actual.usuario_id not in ids:
                permiso_actual.grupos.remove(grupo)
        if ids:
            for usuario in User.objects.filter(pk__in=ids):
                propios, _ = Permisos.objects.get_or_create(usuario=usuario)
                propios.grupos.add(grupo)
        refrescado = self.get_queryset().get(pk=grupo.pk)
        return Response(GrupoSerializer(refrescado).data)


class UsuarioSerializer(serializers.ModelSerializer):
    """Usuario: administrador (``is_staff``) o personal con grupos y permisos."""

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
    permisos = PermisosPropiosSerializer(required=False, write_only=True)
    grupos = serializers.PrimaryKeyRelatedField(
        many=True, required=False, write_only=True, queryset=GrupoPermisos.objects.all()
    )
    usa_codigo = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "first_name", "last_name", "email", "es_admin",
            "is_active", "password", "last_login", "documentos", "permisos",
            "grupos", "usa_codigo",
        ]  # fmt: skip
        read_only_fields = ["last_login"]
        extra_kwargs = {
            "username": {
                "error_messages": {"unique": "Ya existe un usuario con ese nombre."}
            },
            "first_name": {"max_length": 100},
            "last_name": {"max_length": 100},
        }

    def to_representation(self, instance):
        """Sus grupos y lo propio; el administrador puede todo y no lleva."""
        datos = super().to_representation(instance)
        if instance.is_staff:
            return {**datos, "permisos": None, "grupos": [], "grupos_nombres": []}
        p = getattr(instance, "permisos", None)
        if p is None:
            p = permisos_propios(instance)
        permisos = {campo: getattr(p, campo) for campo in (*INTERRUPTORES, "quitados")}
        for lista in ("documentos", "documentos_quitados"):
            permisos[lista] = [t.pk for t in getattr(p, lista).all()] if p.pk else []
        grupos_qs = list(p.grupos.all()) if p.pk else []
        grupos = [g.pk for g in grupos_qs]
        grupos_nombres = [g.nombre for g in grupos_qs]
        return {
            **datos,
            "permisos": permisos,
            "grupos": grupos,
            "grupos_nombres": grupos_nombres,
        }

    @staticmethod
    def _guardar_permisos(usuario, permisos, grupos):
        """Anota lo que se haya mandado; un administrador no lleva."""
        if usuario.is_staff:
            Permisos.objects.filter(usuario=usuario).delete()
        elif permisos is not None or grupos is not None:
            valores = dict(permisos or {})
            listas = {
                campo: valores.pop(campo)
                for campo in ("documentos", "documentos_quitados")
                if campo in valores
            }
            propios, _ = Permisos.objects.update_or_create(
                usuario=usuario, defaults=valores
            )
            for campo, tipos in listas.items():
                getattr(propios, campo).set(tipos)
            if grupos is not None:
                propios.grupos.set(grupos)
        usuario._state.fields_cache.pop("permisos", None)

    def get_usa_codigo(self, obj) -> bool:
        """Si ya configuró su app de códigos."""
        paso = getattr(obj, "segundo_paso", None)
        return paso is not None and paso.ultimo is not None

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

    @transaction.atomic
    def create(self, validated_data):
        """Crea el usuario; un administrador también es superusuario de /admin/."""
        password = validated_data.pop("password")
        grupos = validated_data.pop("grupos", None)
        permisos = validated_data.pop("permisos", None)
        usuario = User(**validated_data)
        usuario.is_superuser = usuario.is_staff
        # Ya la revisó «validate».
        # nosemgrep
        usuario.set_password(password)
        usuario.save()
        self._guardar_permisos(usuario, permisos, grupos)
        return usuario

    @transaction.atomic
    def update(self, instance, validated_data):
        """Edita datos, rol y estado; con ``password`` la restablece."""
        password = validated_data.pop("password", None)
        permisos = validated_data.pop("permisos", None)
        grupos = validated_data.pop("grupos", None)
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.is_superuser = instance.is_staff
        if password:
            # nosemgrep
            instance.set_password(password)
        instance.save()
        self._guardar_permisos(instance, permisos, grupos)
        return instance


class UsuarioViewSet(_SinBorrado):
    """Alta, edición y baja lógica (desactivar) de usuarios."""

    serializer_class = UsuarioSerializer
    queryset = (
        User.objects.annotate(documentos=Count("documento"))
        .select_related("segundo_paso")
        .prefetch_related("permisos__grupos")
        .order_by("-is_active", "-is_staff", "username")
    )

    @action(detail=True, methods=["post"], url_path="quitar-codigo")
    def quitar_codigo(self, request, pk=None):
        """Para quien cambió de celular: configura otra app la próxima vez que entre."""
        usuario = self.get_object()
        SegundoPaso.objects.filter(usuario=usuario).delete()
        return Response(self.get_serializer(self.get_object()).data)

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


# --- Tipos de documento y sus campos -----------------------------------------------

TEXTO_NUEVO = (
    "Se hace constar que <b>{nombre}</b>, con matrícula {matricula}, es estudiante "
    "de la carrera de {carrera}, plan de estudios {plan}."
)
AJUSTES_QUE_SE_COPIAN = (
    "formato",
    "folio_prefijo",
    "puesto_firmante",
    "lleva_pago",
    "acepta_planes_inactivos",
    "para_bajas",
    "sin_adeudos",
    "para_empleados",
    "lleva_validacion",
)


def _con_clave(error: serializers.ValidationError, clave: str):
    """Pone un error suelto en su campo, para que el formulario lo muestre ahí."""
    return serializers.ValidationError({clave: error.detail})


def _nombre_libre(valor: str, tipo: TipoDocumento | None = None) -> str:
    """Nombre imprimible que no choque con otro documento (ni con uno de fábrica)."""
    valor = _imprimible(valor.strip())
    otros = TipoDocumento.objects.filter(nombre__iexact=valor)
    if tipo:
        otros = otros.exclude(pk=tipo.pk)
    if otros.exists() or (
        valor in plantillas.NOMBRES_DE_FABRICA
        and (tipo is None or valor != tipo.nombre)
    ):
        raise serializers.ValidationError("Ya existe un documento con ese nombre.")
    return valor


# Estos dos tipos guardan lo mismo (un texto): pasar de uno a otro no altera los
# documentos ya emitidos, así que se permite aunque ya haya.
_MISMO_DATO = {
    CampoTipo.Tipo.TEXTO,
    CampoTipo.Tipo.PERIODO,
    CampoTipo.Tipo.VACACIONES,
}


class CampoGestionSerializer(serializers.ModelSerializer):
    """Campo que se captura al emitir un documento.

    La clave y el tipo de documento no cambian (el texto y los documentos ya emitidos
    dependen de ellas), y el tipo de dato tampoco si ya hay documentos emitidos.
    """

    tipo_documento = serializers.PrimaryKeyRelatedField(
        queryset=TipoDocumento.objects.all()
    )

    class Meta:
        model = CampoTipo
        fields = [
            "id", "tipo_documento", "clave", "etiqueta", "tipo", "opciones",
            "requerido", "valor_inicial", "orden",
        ]  # fmt: skip
        read_only_fields = ["orden"]  # se cambia con «orden-campos»
        validators = []  # la clave única por documento se revisa abajo

    def validate_clave(self, valor: str) -> str:
        """Sin espacios alrededor."""
        return valor.strip()

    def validate_etiqueta(self, valor: str) -> str:
        """Sin espacios alrededor."""
        return valor.strip()

    def validate_opciones(self, valor: str) -> str:
        """Una opción por línea, sin líneas vacías ni espacios sobrantes."""
        opciones = [o.strip() for o in valor.splitlines() if o.strip()]
        return _imprimible("\n".join(opciones))

    def validate(self, attrs):
        """Reglas del modelo, clave única y lo que no cambia si hay documentos."""
        campo = self.instance
        if campo:
            if (
                "tipo_documento" in attrs
                and attrs["tipo_documento"] != campo.tipo_documento
            ):
                raise serializers.ValidationError(
                    {"tipo_documento": "Un campo no cambia de documento."}
                )
            if "clave" in attrs and attrs["clave"] != campo.clave:
                raise serializers.ValidationError(
                    {
                        "clave": "La clave no se puede cambiar: el texto y los "
                        "documentos ya emitidos la usan. Crea un campo nuevo."
                    }
                )
            nuevo = attrs.get("tipo", campo.tipo)
            if (
                nuevo != campo.tipo
                and not {nuevo, campo.tipo} <= _MISMO_DATO
                and campo.tipo_documento.documento_set.exists()
            ):
                raise serializers.ValidationError(
                    {
                        "tipo": "No se puede cambiar el tipo de dato: ya hay "
                        "documentos emitidos con este campo."
                    }
                )
        documento = campo.tipo_documento if campo else attrs["tipo_documento"]

        def valor(nombre, defecto=""):
            return attrs.get(nombre, getattr(campo, nombre) if campo else defecto)

        candidato = CampoTipo(
            tipo_documento=documento,
            clave=valor("clave"),
            etiqueta=valor("etiqueta"),
            tipo=valor("tipo", CampoTipo.Tipo.TEXTO),
            opciones=valor("opciones"),
            requerido=valor("requerido", True),
            valor_inicial=valor("valor_inicial"),
        )
        try:
            candidato.clean()
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                serializers.as_serializer_error(error)
            ) from error
        if campo is None and documento.campos.filter(clave=candidato.clave).exists():
            raise serializers.ValidationError(
                {"clave": "Este documento ya tiene un campo con esa clave."}
            )
        inicial = candidato.valor_inicial
        if inicial:
            try:
                _imprimible(inicial)
            except serializers.ValidationError as error:
                raise _con_clave(error, "valor_inicial") from error
            es_lista = candidato.tipo == CampoTipo.Tipo.ELECCION
            if es_lista and inicial not in candidato.lista_opciones():
                raise serializers.ValidationError(
                    {"valor_inicial": "Debe ser una de las opciones de la lista."}
                )
        return attrs


class CampoViewSet(
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Alta, edición y baja de los campos de un documento."""

    permission_classes = [ConfiguraTramites]
    http_method_names = ["post", "patch", "delete", "head", "options"]
    serializer_class = CampoGestionSerializer
    queryset = CampoTipo.objects.select_related("tipo_documento")

    def perform_create(self, serializer):
        """El campo nuevo va al final."""
        documento = serializer.validated_data["tipo_documento"]
        ultimo = documento.campos.aggregate(m=Max("orden"))["m"]
        serializer.save(orden=0 if ultimo is None else ultimo + 1)

    def destroy(self, request, *args, **kwargs):
        """Quita el campo solo si nada lo usa: ni documentos emitidos ni el texto."""
        campo = self.get_object()
        documento = campo.tipo_documento
        motivo = ""
        if documento.documento_set.exists():
            motivo = (
                "Ya hay documentos emitidos de este tipo y guardan este dato: el "
                "campo no se puede quitar."
            )
        elif campo.clave in plantillas.claves_usadas(documento.cuerpo):
            motivo = (
                f"El texto del documento usa {{{campo.clave}}}: quita primero esa "
                "variable del texto."
            )
        if motivo:
            return Response({"detail": motivo}, status=status.HTTP_409_CONFLICT)
        campo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TipoNuevoSerializer(serializers.Serializer):
    """Alta de un documento: en blanco o copiando el texto y los campos de otro."""

    nombre = serializers.CharField(max_length=120)
    copiar_de = serializers.PrimaryKeyRelatedField(
        queryset=TipoDocumento.objects.all(), required=False, allow_null=True
    )

    def validate_nombre(self, valor: str) -> str:
        """No repetir un nombre."""
        return _nombre_libre(valor)

    @transaction.atomic
    def create(self, validated_data):
        """Crea el tipo apagado (sin avisar a las secretarias) hasta que se active."""
        base = validated_data.get("copiar_de")
        tipo = TipoDocumento(
            nombre=validated_data["nombre"],
            cuerpo=base.cuerpo if base else TEXTO_NUEVO,
            activo=False,
        )
        if base:
            for ajuste in AJUSTES_QUE_SE_COPIAN:
                setattr(tipo, ajuste, getattr(base, ajuste))
        try:
            tipo.save()
        except DjangoValidationError as error:
            raise serializers.ValidationError({"nombre": error.messages}) from error
        if base:
            CampoTipo.objects.bulk_create(
                CampoTipo(
                    tipo_documento=tipo,
                    clave=c.clave,
                    etiqueta=c.etiqueta,
                    tipo=c.tipo,
                    opciones=c.opciones,
                    requerido=c.requerido,
                    valor_inicial=c.valor_inicial,
                    orden=c.orden,
                )
                for c in base.campos.all()
            )
        return tipo


class BorradorSerializer(serializers.Serializer):
    """Lo que se está escribiendo y aún no se guarda, para la vista previa."""

    cuerpo = serializers.CharField(
        required=False, allow_blank=True, trim_whitespace=False
    )
    formato = serializers.ChoiceField(
        choices=TipoDocumento.Formato.choices, required=False
    )


class TipoGestionSerializer(serializers.ModelSerializer):
    """Un tipo de documento: sus reglas, su texto y sus campos."""

    clave = serializers.CharField(read_only=True)
    documentos = serializers.SerializerMethodField()
    campos = CampoGestionSerializer(many=True, read_only=True)
    variables = serializers.SerializerMethodField()
    de_fabrica = serializers.SerializerMethodField()
    firmante = serializers.SerializerMethodField()

    class Meta:
        model = TipoDocumento
        fields = [
            "id", "clave", "nombre", "formato", "cuerpo", "folio_prefijo",
            "puesto_firmante", "firmante", "activo", "lleva_pago",
            "acepta_planes_inactivos", "para_bajas", "sin_adeudos",
            "lleva_validacion", "para_empleados", "en_linea",
            "documentos", "campos", "variables", "de_fabrica",
        ]  # fmt: skip
        extra_kwargs = {"nombre": {"validators": []}}  # se revisa en validate_nombre

    def get_documentos(self, obj) -> int:
        """Cuántos documentos de este tipo se han emitido."""
        if hasattr(obj, "documentos"):
            return obj.documentos
        return obj.documento_set.count()

    def get_variables(self, obj) -> list[dict]:
        """Lo que se puede escribir entre llaves en el texto."""
        return plantillas.variables(obj)

    def get_de_fabrica(self, obj) -> bool:
        """Los de fábrica no cambian de nombre (el arranque los vuelve a buscar)."""
        return obj.nombre in plantillas.NOMBRES_DE_FABRICA

    def validate_nombre(self, valor: str) -> str:
        """El nombre no choca con otro; el de un documento de fábrica no cambia."""
        tipo = self.instance
        if valor.strip() == tipo.nombre:
            return tipo.nombre
        if tipo.nombre in plantillas.NOMBRES_DE_FABRICA:
            raise serializers.ValidationError(
                "El nombre de este documento no se puede cambiar."
            )
        return _nombre_libre(valor, tipo)

    def validate_cuerpo(self, valor: str) -> str:
        """Saltos de línea normales y sin espacios ni líneas vacías en los extremos."""
        return valor.replace("\r\n", "\n").strip()

    def get_firmante(self, obj) -> dict:
        """Quién firma hoy este documento (el Director si no se eligió otro)."""
        nombre, cargo = obj.firmante
        return {"nombre": nombre, "cargo": cargo}

    def validate(self, attrs):
        """Pago sin dejar cobros colgados y texto que sí se imprime."""
        tipo = self.instance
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
        grupos = ("acepta_planes_inactivos", "para_bajas")
        if all(attrs.get(g, getattr(tipo, g)) for g in grupos):
            msg = (
                "Un documento es para egresados o para quien causó baja, no para los "
                "dos: apaga primero el otro."
            )
            raise serializers.ValidationError(
                {next(g for g in grupos if g in attrs): msg}
            )
        revisar = ("cuerpo", "nombre", "formato", "lleva_validacion")
        cambios = {k: attrs[k] for k in revisar if k in attrs}
        if cambios:
            try:
                plantillas.comprobar(tipo, **cambios)
            except plantillas.PlantillaInvalidaError as error:
                campo = "cuerpo" if "cuerpo" in cambios else next(iter(cambios))
                raise serializers.ValidationError({campo: error.errores}) from error
        return attrs


class TipoViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Tipos de documento (también inactivos): reglas, texto, campos, vistas."""

    permission_classes = [ConfiguraTramites]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]
    serializer_class = TipoGestionSerializer
    queryset = (
        TipoDocumento.objects.annotate(documentos=Count("documento"))
        .prefetch_related("campos")
        .order_by("numero")
    )

    def get_serializer_class(self):
        """Para dar de alta se piden solo el nombre y de quién copiar."""
        if self.action == "create":
            return TipoNuevoSerializer
        return super().get_serializer_class()

    def create(self, request, *args, **kwargs):
        """Crea un documento nuevo (apagado) y lo devuelve completo."""
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        tipo = entrada.save()
        logger.info("Documento «%s» creado por %s", tipo.nombre, request.user)
        completo = self.get_queryset().get(pk=tipo.pk)
        return Response(
            TipoGestionSerializer(completo).data, status=status.HTTP_201_CREATED
        )

    def perform_update(self, serializer):
        """Deja constancia de quién cambió qué."""
        tipo = serializer.save()
        logger.info(
            "Documento «%s» modificado por %s (%s)",
            tipo.nombre,
            self.request.user,
            ", ".join(sorted(serializer.validated_data)),
        )

    def _comprobar(self, request):
        """Valida y dibuja el borrador; devuelve (documento, PDF) o lanza el 400."""
        borrador = BorradorSerializer(data=request.data)
        borrador.is_valid(raise_exception=True)
        try:
            return plantillas.comprobar(self.get_object(), **borrador.validated_data)
        except plantillas.PlantillaInvalidaError as error:
            raise serializers.ValidationError({"cuerpo": error.errores}) from error

    @action(detail=True, methods=["post"], url_path="vista-previa")
    def vista_previa(self, request, pk=None):
        """El texto con datos de muestra (y sus errores si no se puede imprimir)."""
        documento, _ = self._comprobar(request)
        nombre, cargo = documento.tipo.firmante
        return Response(
            {
                "titulo": documento.tipo.nombre,
                "texto": plantillas.texto_de_ejemplo(documento),
                "firmante": {"nombre": nombre, "cargo": cargo},
            }
        )

    @action(detail=True, methods=["post"], url_path="vista-previa-pdf")
    def vista_previa_pdf(self, request, pk=None):
        """La hoja real, con datos de muestra, para ver cómo queda impresa."""
        _, pdf = self._comprobar(request)
        respuesta = HttpResponse(pdf, content_type="application/pdf")
        respuesta["Content-Disposition"] = 'inline; filename="vista-previa.pdf"'
        respuesta["Cache-Control"] = "no-store"
        return respuesta

    @action(detail=True, methods=["post"], url_path="orden-campos")
    def orden_campos(self, request, pk=None):
        """Reordena los campos: ``{"ids": [...]}`` con todos, en el orden nuevo."""
        tipo = self.get_object()
        ids = request.data.get("ids")
        actuales = sorted(
            CampoTipo.objects.filter(tipo_documento=tipo).values_list("id", flat=True)
        )
        valido = (
            isinstance(ids, list)
            and all(type(i) is int for i in ids)
            and sorted(ids) == actuales
        )
        if not valido:
            raise serializers.ValidationError(
                {"ids": "Manda todos los campos del documento, cada uno una vez."}
            )
        with transaction.atomic():
            for posicion, campo_id in enumerate(ids):
                CampoTipo.objects.filter(pk=campo_id).update(orden=posicion)
        campos = CampoTipo.objects.filter(tipo_documento=tipo)
        return Response(CampoGestionSerializer(campos, many=True).data)


# --- Alumnos y padrón de estudiantes -----------------------------------------------


class PaginaDeAlumnos(PageNumberPagination):
    """Los alumnos son más de mil: se piden por páginas."""

    page_size = 50
    page_size_query_param = "limite"
    max_page_size = 100


class AlumnoGestionSerializer(serializers.ModelSerializer):
    """Alumno con lo que trae el padrón; lo único que se edita aquí es ``estado``."""

    situacion = serializers.CharField(read_only=True)
    documentos = serializers.SerializerMethodField()

    class Meta:
        model = Alumno
        fields = [
            "id", "matricula", "nombre", "carrera", "plan", "correo", "semestre",
            "estatus", "situacion", "estado", "documentos",
        ]  # fmt: skip
        read_only_fields = [f for f in fields if f != "estado"]

    def get_documentos(self, obj) -> int:
        """Cuántos documentos tiene emitidos (el listado ya lo trae calculado)."""
        if hasattr(obj, "documentos"):
            return obj.documentos
        return obj.documento_set.count()


class CargaPadronSerializer(serializers.ModelSerializer):
    """Una carga del padrón, tal como quedó en la bitácora."""

    usuario = serializers.StringRelatedField()

    class Meta:
        model = CargaPadron
        fields = [
            "id", "fecha", "usuario", "archivo", "ciclo", "fecha_del_padron",
            "nuevos", "actualizados", "sin_cambios", "reactivados", "desactivados",
        ]  # fmt: skip


class ClasificarSerializer(serializers.Serializer):
    """Varios alumnos y el estado inactivo en que se quieren dejar."""

    ids = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=False, max_length=500
    )
    estado = serializers.ChoiceField(
        choices=[
            (e, e.label)
            for e in (
                Alumno.Estado.EGRESADO,
                Alumno.Estado.BAJA,
                Alumno.Estado.POR_CLASIFICAR,
            )
        ]
    )


class CambiarCarreraSerializer(serializers.Serializer):
    """Uno o varios alumnos y el plan en que van; de él sale su carrera."""

    ids = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=False, max_length=500
    )
    plan = serializers.PrimaryKeyRelatedField(
        queryset=PlanEstudios.objects.select_related("carrera")
    )


class PadronArchivoSerializer(serializers.Serializer):
    """Archivo del padrón y, al cargarlo, si se confirman las bajas masivas."""

    archivo = serializers.FileField(max_length=200, allow_empty_file=False)
    confirmar_bajas = serializers.BooleanField(required=False, default=False)
    al_irse = serializers.ChoiceField(
        choices=padron.ESTRATEGIAS, required=False, default="despues"
    )
    # Matrículas de inactivos que reaparecen y que sí se vuelven a activar (por omisión
    # ninguna: el sistema pregunta, no reactiva solo).
    reactivar = serializers.ListField(
        child=serializers.CharField(max_length=20),
        required=False,
        default=list,
        max_length=20000,
    )

    def validate_archivo(self, valor):
        """El padrón es de unos cientos de KB; algo más grande no es el padrón."""
        if valor.size > padron.TAMANO_MAXIMO:
            msg = "El archivo es demasiado grande (máximo 5 MB)."
            raise serializers.ValidationError(msg)
        return valor


_VARIANTES = {
    "A": "[AÁ]",
    "E": "[EÉ]",
    "I": "[IÍ]",
    "O": "[OÓ]",
    "U": "[UÚÜ]",
    "N": "[NÑ]",
}


def busca_nombre(campo: str, texto: str) -> Q:
    """Busca un nombre sin importar acentos, Ñ, mayúsculas ni el orden de las palabras.

    Al normalizar, la Ñ pierde su tilde y queda como N; cada vocal y la N se buscan
    con y sin acento.

    «ana nunez» encuentra «NUÑEZ DÍAZ ANA», y «perez» encuentra «PÉREZ» (y al revés).
    """
    base = unicodedata.normalize("NFD", texto.upper())
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    filtro = Q()
    for palabra in base.split():
        patron = "".join(_VARIANTES.get(c) or re.escape(c) for c in palabra)
        filtro &= Q(**{f"{campo}__iregex": patron})
    return filtro


class AlumnoViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Alumnos del padrón: búsqueda, activar o desactivar y carga del archivo."""

    permission_classes = [EsAdministrador]
    serializer_class = AlumnoGestionSerializer
    pagination_class = PaginaDeAlumnos
    http_method_names = ["get", "post", "patch", "head", "options"]

    ESTADOS = {
        "activos": Alumno.Estado.ACTIVO,
        "egresados": Alumno.Estado.EGRESADO,
        "bajas": Alumno.Estado.BAJA,
        "por_clasificar": Alumno.Estado.POR_CLASIFICAR,
    }

    def get_permissions(self):
        """Carrera y estado, quien lleva a los alumnos; el padrón, el administrador."""
        if self.action in (
            "list",
            "resumen",
            "partial_update",
            "clasificar",
            "cambiar_carrera",
        ):
            return [LlevaAlumnos()]
        return super().get_permissions()

    def get_queryset(self):
        """Filtra por ``estado`` (activos si falta; ``todos`` no filtra) y por ``q``."""
        consulta = Alumno.objects.annotate(documentos=Count("documento"))
        if self.action != "list":
            return consulta  # un alumno se abre y se edita sin importar su estado
        estado = self.request.query_params.get("estado", "activos")
        if estado in self.ESTADOS:
            consulta = consulta.filter(estado=self.ESTADOS[estado])
        elif estado == "sin_carrera":
            consulta = consulta.filter(estado=Alumno.Estado.ACTIVO, carrera="")
        texto = self.request.query_params.get("q", "").strip()[:60]
        if texto:
            consulta = consulta.filter(
                Q(matricula__startswith=texto) | busca_nombre("nombre", texto)
            )
        return consulta.order_by("nombre", "matricula")

    def perform_update(self, serializer):
        """Deja constancia de quién cambió el estado de un alumno."""
        antes = serializer.instance.estado
        alumno = serializer.save()
        if alumno.estado != antes:
            alumno.cambio = timezone.localdate()
            alumno.save(update_fields=["cambio"])
        logger.info(
            "Alumno %s pasó a «%s» por %s",
            alumno.matricula,
            alumno.get_estado_display(),
            self.request.user,
        )

    @action(detail=False, methods=["post"])
    def clasificar(self, request):
        """Marca a varios alumnos inactivos como egresados, bajas o por clasificar."""
        entrada = ClasificarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        ids, estado = entrada.validated_data["ids"], entrada.validated_data["estado"]
        # Solo se reclasifica a quien ya no es activo: para activar a alguien, a mano.
        # El que ya estaba así no cambia de fecha.
        cambiados = Alumno.objects.filter(pk__in=ids).exclude(
            estado__in=[Alumno.Estado.ACTIVO, estado]
        )
        total = cambiados.update(estado=estado, cambio=timezone.localdate())
        logger.info("%s alumnos pasaron a «%s» por %s", total, estado, request.user)
        return Response({"actualizados": total})

    @action(detail=False, methods=["post"], url_path="cambiar-carrera")
    def cambiar_carrera(self, request):
        """Pone a uno o a varios su carrera y su plan; lo ya emitido no cambia."""
        entrada = CambiarCarreraSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        ids, plan = entrada.validated_data["ids"], entrada.validated_data["plan"]
        carrera = plan.carrera.nombre
        cambiados = Alumno.objects.filter(pk__in=ids).exclude(
            carrera=carrera, plan=plan.clave
        )
        # shortcut: la bitácora corta a 500 letras: caben unos diez con carrera antes.
        antes = [
            f"{matricula} ({suya}, plan {clave})"
            for matricula, suya, clave in cambiados.exclude(carrera="")
            .order_by("matricula")
            .values_list("matricula", "carrera", "plan")
        ]
        total = cambiados.update(carrera=carrera, plan=plan.clave)
        if total:
            anotar(
                request.user.get_username(),
                "Cambió la carrera de alumnos",
                f"{carrera}, plan {plan.clave}",
                f"{total} en total. Antes: {'; '.join(antes) or 'sin carrera'}",
                request,
            )
        return Response({"actualizados": total})

    @action(detail=False, methods=["get"])
    def resumen(self, request):
        """Cuántos alumnos hay y de cuándo es el último padrón cargado."""
        por_estado = dict(
            Alumno.objects.values_list("estado").annotate(n=Count("id")).order_by()
        )
        conteos = {
            "total": sum(por_estado.values()),
            **{nombre: por_estado.get(e, 0) for nombre, e in self.ESTADOS.items()},
            "sin_carrera": Alumno.objects.filter(
                estado=Alumno.Estado.ACTIVO, carrera=""
            ).count(),
        }
        carga = CargaPadron.objects.select_related("usuario").first()
        return Response(
            {
                **conteos,
                "ultima_carga": CargaPadronSerializer(carga).data if carga else None,
            }
        )

    def _leer(self, request):
        """Valida lo que llegó y lee el padrón; los problemas salen como 400."""
        entrada = PadronArchivoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        archivo = entrada.validated_data["archivo"]
        try:
            return archivo, padron.leer(archivo.read()), entrada.validated_data
        except padron.PadronInvalidoError as error:
            raise serializers.ValidationError({"archivo": [str(error)]}) from error

    @action(
        detail=False,
        methods=["post"],
        url_path="padron-vista-previa",
        parser_classes=[MultiPartParser],
    )
    def padron_vista_previa(self, request):
        """Qué pasaría al cargar este padrón, sin guardar nada."""
        archivo, leido, _ = self._leer(request)
        comparacion = padron.comparar(leido)
        return Response({"archivo": archivo.name, **padron.resumen(leido, comparacion)})

    @action(
        detail=False,
        methods=["post"],
        url_path="padron-importar",
        parser_classes=[MultiPartParser],
    )
    def padron_importar(self, request):
        """Carga el padrón: crea, actualiza y desactiva a quien ya no aparece."""
        archivo, leido, datos = self._leer(request)
        try:
            carga = padron.cargar(
                leido,
                usuario=request.user,
                archivo=archivo.name,
                confirmar_bajas=datos["confirmar_bajas"],
                al_irse=datos["al_irse"],
                reactivar=datos["reactivar"],
            )
        except padron.BajasMasivasError as error:
            return Response(
                {
                    "detail": f"Se desactivarían {error.bajas} de {error.activos} "
                    "alumnos activos. Si el archivo está completo, confirma que "
                    "quieres hacerlo.",
                    "requiere_confirmar_bajas": True,
                },
                status=status.HTTP_409_CONFLICT,
            )
        logger.info(
            "Padrón %s cargado por %s: %s nuevos, %s actualizados, %s desactivados, "
            "%s reactivados",
            carga.ciclo or archivo.name,
            request.user,
            carga.nuevos,
            carga.actualizados,
            carga.desactivados,
            carga.reactivados,
        )
        return Response(
            CargaPadronSerializer(carga).data, status=status.HTTP_201_CREATED
        )


# --- Periodos vacacionales -------------------------------------------------------


class PeriodoVacacionalSerializer(serializers.ModelSerializer):
    """Vacaciones con su texto tal como sale impreso."""

    texto = serializers.SerializerMethodField()

    class Meta:
        model = PeriodoVacacional
        fields = ["id", "inicio", "fin", "validado", "texto"]

    def get_texto(self, obj) -> str:
        """«del 20 de diciembre de 2026 al 4 de enero de 2027»."""
        return rango_de_fechas(obj.inicio, obj.fin)

    def validate(self, attrs):
        """Las reglas del modelo: fechas en orden y sin encimarse."""
        actual = self.instance
        candidato = PeriodoVacacional(
            pk=actual.pk if actual else None,
            inicio=attrs.get("inicio", actual.inicio if actual else None),
            fin=attrs.get("fin", actual.fin if actual else None),
        )
        try:
            candidato.clean()
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                serializers.as_serializer_error(error)
            ) from error
        return attrs


class PeriodoVacacionalViewSet(viewsets.ModelViewSet):
    """Se puede borrar: los documentos emitidos guardan el texto, no el periodo."""

    permission_classes = [ConfiguraTramites]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    serializer_class = PeriodoVacacionalSerializer
    queryset = PeriodoVacacional.objects.all()

    def perform_update(self, serializer):
        """Deja constancia de quién validó o cambió un periodo."""
        periodo = serializer.save()
        logger.info(
            "Periodo vacacional %s (validado: %s) cambiado por %s",
            periodo,
            periodo.validado,
            self.request.user,
        )


# --- Puestos y firmantes ---------------------------------------------------------


class PuestoSerializer(serializers.ModelSerializer):
    """Puesto y nombre de quien lo ocupa; ambos se imprimen al pie de los documentos."""

    class Meta:
        model = Puesto
        fields = ["id", "cargo", "nombre", "es_director"]

    def validate_cargo(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        return _imprimible(valor.strip())

    def validate_nombre(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        return _imprimible(valor.strip())


class PuestoViewSet(viewsets.ModelViewSet):
    """Los documentos ya emitidos guardan su PDF: cambiar un nombre no los altera."""

    permission_classes = [ConfiguraTramites]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    serializer_class = PuestoSerializer
    queryset = Puesto.objects.all()

    def perform_create(self, serializer):
        """Deja constancia de quién dio de alta un puesto."""
        puesto = serializer.save()
        logger.info("Puesto «%s» creado por %s", puesto, self.request.user)

    def perform_update(self, serializer):
        """Deja constancia de quién cambió un nombre que firma documentos."""
        puesto = serializer.save()
        logger.info("Puesto «%s» cambiado por %s", puesto, self.request.user)

    def perform_destroy(self, instance):
        """El Director se queda, y también quien firma algún documento."""
        if instance.es_director:
            msg = "El puesto del Director no se borra: cambia su nombre."
            raise serializers.ValidationError({"detail": msg})
        if instance.tipos.exists():
            msg = "Firma algún documento: cambia primero quién lo firma."
            raise serializers.ValidationError({"detail": msg})
        logger.info("Puesto «%s» borrado por %s", instance, self.request.user)
        instance.delete()


# --- Empleados -------------------------------------------------------------------


class EmpleadoSerializer(serializers.ModelSerializer):
    """Un empleado tal como se cargó."""

    class Meta:
        model = Empleado
        fields = [
            "id", "expediente", "nombre", "fecha_ingreso", "fecha_relacion_laboral",
            "puesto",
        ]  # fmt: skip


class EmpleadoViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Lista de empleados, el machote para llenarlos y su carga."""

    permission_classes = [EsAdministrador]
    serializer_class = EmpleadoSerializer
    pagination_class = PaginaDeAlumnos

    def get_queryset(self):
        """Busca por expediente o por nombre (sin importar acentos)."""
        consulta = Empleado.objects.order_by("nombre", "expediente")
        texto = self.request.query_params.get("q", "").strip()[:60]
        if texto:
            consulta = consulta.filter(
                Q(expediente__startswith=texto) | busca_nombre("nombre", texto)
            )
        return consulta

    @action(detail=False, methods=["get"])
    def machote(self, request):
        """El Excel vacío para llenar."""
        respuesta = HttpResponse(
            empleados.machote(),
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = (
            'attachment; filename="machote_empleados.xlsx"'
        )
        return respuesta

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def importar(self, request):
        """Carga el machote lleno."""
        subido = request.FILES.get("archivo")
        if subido is None or subido.size > padron.TAMANO_MAXIMO:
            msg = "Elige el machote lleno (máximo 5 MB)."
            raise serializers.ValidationError({"archivo": [msg]})
        try:
            resultado = empleados.cargar(subido.read())
        except empleados.MachoteInvalidoError as error:
            raise serializers.ValidationError({"archivo": error.errores}) from error
        logger.info("Empleados cargados por %s: %s", request.user, resultado)
        return Response(resultado)

    @action(detail=False, methods=["post"], url_path="cuentas-docentes")
    @transaction.atomic
    def cuentas_docentes(self, request):
        """Crea cuentas con el grupo «Docentes» para empleados que aún no tienen."""
        usuario_model = get_user_model()
        grupo, _ = GrupoPermisos.objects.get_or_create(
            nombre="Docentes", defaults={"usa_mantenimiento": True}
        )
        qs = Empleado.objects.order_by("nombre", "expediente")
        pedidos = request.data.get("expedientes")
        if isinstance(pedidos, list) and pedidos:
            qs = qs.filter(expediente__in=[str(e).strip() for e in pedidos])
        existentes = {
            u.lower() for u in usuario_model.objects.values_list("username", flat=True)
        }
        alfabeto = string.ascii_letters + string.digits
        creadas = []
        ya_existian = 0
        for emp in qs:
            if emp.expediente.lower() in existentes:
                ya_existian += 1
                continue
            clave = self._clave_docente(alfabeto, emp.expediente)
            usuario = usuario_model.objects.create_user(
                username=emp.expediente,
                password=clave,
                first_name=emp.nombre[:150],
            )
            permisos = Permisos.objects.create(usuario=usuario)
            permisos.grupos.add(grupo)
            existentes.add(emp.expediente.lower())
            creadas.append(
                {
                    "expediente": emp.expediente,
                    "nombre": emp.nombre,
                    "username": usuario.username,
                    "password": clave,
                }
            )
        return Response({"creadas": creadas, "ya_existian": ya_existian})

    @staticmethod
    def _clave_docente(alfabeto: str, expediente: str) -> str:
        """Genera una contraseña aleatoria de 12+ caracteres que pasa las reglas."""
        while True:
            clave = (
                secrets.choice(string.ascii_uppercase)
                + secrets.choice(string.ascii_lowercase)
                + secrets.choice(string.digits)
                + "-"
                + "".join(secrets.choice(alfabeto) for _ in range(9))
            )
            try:
                validate_password(clave, user=get_user_model()(username=expediente))
            except DjangoValidationError:
                continue
            return clave
