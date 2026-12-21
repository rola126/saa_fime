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
from django.db.models import Count, Max
from django.http import HttpResponse
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from . import plantillas
from .models import (
    Alumno,
    CampoTipo,
    Carrera,
    Documento,
    PlanEstudios,
    TipoDocumento,
)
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


# --- Tipos de documento y sus campos -----------------------------------------------

TEXTO_NUEVO = (
    "Se hace constar que <b>{nombre}</b>, con matrícula {matricula}, es estudiante "
    "de la carrera de {carrera}, plan de estudios {plan}."
)
AJUSTES_QUE_SE_COPIAN = (
    "formato",
    "folio_prefijo",
    "firmante_cargo",
    "firmante_nombre",
    "lleva_pago",
    "acepta_planes_inactivos",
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
_MISMO_DATO = {CampoTipo.Tipo.TEXTO, CampoTipo.Tipo.PERIODO}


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
                and {nuevo, campo.tipo} != _MISMO_DATO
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

    permission_classes = [EsAdministrador]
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

    class Meta:
        model = TipoDocumento
        fields = [
            "id", "clave", "nombre", "formato", "cuerpo", "folio_prefijo",
            "firmante_cargo", "firmante_nombre", "activo", "lleva_pago",
            "acepta_planes_inactivos", "documentos", "campos", "variables",
            "de_fabrica",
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

    def validate_firmante_cargo(self, valor: str) -> str:
        """El cargo se imprime en la hoja."""
        return _imprimible(valor.strip())

    def validate_firmante_nombre(self, valor: str) -> str:
        """El nombre del firmante se imprime en la hoja."""
        return _imprimible(valor.strip())

    def validate(self, attrs):
        """Firma completa, pago sin dejar cobros colgados y texto que sí se imprime."""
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
        cambios = {k: attrs[k] for k in ("cuerpo", "nombre", "formato") if k in attrs}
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

    permission_classes = [EsAdministrador]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]
    serializer_class = TipoGestionSerializer
    queryset = TipoDocumento.objects.annotate(
        documentos=Count("documento")
    ).prefetch_related("campos")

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
