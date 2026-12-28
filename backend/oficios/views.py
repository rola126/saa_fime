"""API de oficios y minutas (``/api/oficios/``)."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from constancias.gestion import busca_nombre
from constancias.models import Empleado, Puesto, permisos_de

from . import docx_export, excel, pdf, services
from .models import (
    Acuerdo,
    AsistenteMinuta,
    FirmaPuesto,
    Minuta,
    Oficio,
    OficioFirmante,
    PlantillaOficio,
    PuntoMinuta,
    SerieOficio,
)
from .serializers import (
    AcuerdoSerializer,
    AcusePdfSerializer,
    AvanceAcuerdoSerializer,
    CancelarOficioSerializer,
    ContestarMinutaSerializer,
    FirmaPuestoArchivoSerializer,
    MinutaDetalleSerializer,
    MinutaSerializer,
    OficioSerializer,
    PersonaOpcionSerializer,
    PlantillaOficioSerializer,
    PuestoOpcionSerializer,
    SerieOficioSerializer,
    VistaPreviaOficioSerializer,
)

User = get_user_model()
DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


class ManejaOficios(IsAuthenticated):
    """Administrador o quien gestiona oficios, minutas y acuerdos."""

    message = "No tienes permiso para modificar oficios ni minutas."

    def has_permission(self, request, view) -> bool:
        """Verifica el permiso ``maneja_oficios``."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).maneja_oficios
        )


class SerieOficioViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Series institucionales de numeración de oficios."""

    serializer_class = SerieOficioSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Consultar va con entrar; crear y editar requiere gestionar."""
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [ManejaOficios()]

    def get_queryset(self):
        """Todas las series ordenadas."""
        return SerieOficio.objects.all().order_by("orden", "prefijo")


class PlantillaOficioViewSet(viewsets.ModelViewSet):
    """Machotes reutilizables para redactar oficios."""

    serializer_class = PlantillaOficioSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Consultar va con entrar; crear, editar y borrar requiere gestionar."""
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [ManejaOficios()]

    def get_queryset(self):
        """Plantillas ordenadas; permite filtrar solo activas con ``?activas=1``."""
        qs = PlantillaOficio.objects.select_related("serie").order_by("orden", "nombre")
        if self.action == "list" and self.request.query_params.get("activas") == "1":
            qs = qs.filter(activa=True)
        return qs

    def perform_create(self, serializer):
        """Registra quién creó el machote."""
        serializer.save(creado_por=self.request.user)


class FirmaPuestoView(APIView):
    """Consulta, carga o elimina la firma digital PNG de un puesto."""

    parser_classes = [MultiPartParser]

    def get_permissions(self):
        """Ver la firma va con entrar; subir o borrar requiere gestionar."""
        if self.request.method == "GET":
            return [IsAuthenticated()]
        return [ManejaOficios()]

    def get(self, request, puesto_id: int):
        """Entrega el PNG transparente de la firma del puesto."""
        firma = get_object_or_404(FirmaPuesto, puesto_id=puesto_id)
        resp = HttpResponse(bytes(firma.imagen), content_type="image/png")
        resp["Cache-Control"] = "private, no-store"
        return resp

    def post(self, request, puesto_id: int):
        """Guarda o reemplaza la firma digital del puesto (PNG o JPG saneado)."""
        puesto = get_object_or_404(Puesto, pk=puesto_id)
        entrada = FirmaPuestoArchivoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        firma, _ = FirmaPuesto.objects.update_or_create(
            puesto=puesto,
            defaults={
                "imagen": entrada.validated_data["png"],
                "actualizado_por": request.user,
            },
        )
        return Response(
            {
                "puesto": puesto.pk,
                "con_firma": True,
                "actualizado": firma.actualizado.isoformat(),
            }
        )

    def delete(self, request, puesto_id: int):
        """Quita la firma digital del puesto."""
        get_object_or_404(Puesto, pk=puesto_id)
        FirmaPuesto.objects.filter(puesto_id=puesto_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OficioViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Registro, redactor, foliación anual, PDF/DOCX, QR y seguimiento."""

    serializer_class = OficioSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Lectura, PDF y DOCX van con entrar; cambios requieren gestionar."""
        solo_ver = self.action in ("list", "retrieve", "pdf", "docx") or (
            self.action == "acuse" and self.request.method == "GET"
        )
        return [IsAuthenticated() if solo_ver else ManejaOficios()]

    def get_queryset(self):
        """Filtra sin cargar bytes de acuse ni firmas digitales en listados."""
        firmantes_qs = OficioFirmante.objects.select_related(
            "puesto", "puesto__firma_digital"
        ).defer("firma_imagen")
        qs = (
            services.oficios_de(self.request.user)
            .sin_acuse()
            .select_related("serie", "firmante", "turnado_a", "creado_por")
            .prefetch_related(Prefetch("firmantes", queryset=firmantes_qs))
        )
        if self.action not in ("list", "excel"):
            return qs
        params = self.request.query_params
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if estado := params.get("estado", "").strip():
            qs = qs.filter(estado=estado)
        if (serie := params.get("serie", "").strip()) and serie.isdigit():
            qs = qs.filter(serie_id=serie)
        if (anio := params.get("anio", "").strip()) and anio.isdigit():
            qs = qs.filter(anio=anio)
        if q := params.get("q", "").strip()[:80]:
            qs = qs.filter(
                Q(folio__icontains=q)
                | Q(folio_externo__icontains=q)
                | busca_nombre("asunto", q)
                | busca_nombre("destinatario", q)
                | busca_nombre("dependencia", q)
            )
        return qs

    def create(self, request, *args, **kwargs):
        """Crea un borrador sin folio o emite el oficio con folio anual atómico."""
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = dict(entrada.validated_data)
        firmantes_data = datos.pop("firmantes", None)
        oficio = services.crear_oficio(datos, request.user, firmantes_data)
        cargado = self.get_queryset().get(pk=oficio.pk)
        return Response(
            self.get_serializer(cargado).data, status=status.HTTP_201_CREATED
        )

    def partial_update(self, request, *args, **kwargs):
        """Edita un borrador o un oficio emitido aún no sellado ni enviado."""
        oficio = self.get_object()
        entrada = self.get_serializer(oficio, data=request.data, partial=True)
        entrada.is_valid(raise_exception=True)
        datos = dict(entrada.validated_data)
        firmantes_presentes = "firmantes" in datos
        firmantes_data = datos.pop("firmantes", None)
        for campo, valor in datos.items():
            setattr(oficio, campo, valor)
        if oficio.estado == Oficio.Estado.BORRADOR and oficio.fecha:
            oficio.anio = oficio.fecha.year
        oficio.save()
        if firmantes_presentes:
            services.sincronizar_firmantes(
                oficio,
                firmantes_data,
                congelar_firmas=(oficio.estado != Oficio.Estado.BORRADOR),
            )
        cargado = self.get_queryset().get(pk=oficio.pk)
        return Response(self.get_serializer(cargado).data)

    def destroy(self, request, *args, **kwargs):
        """Solo permite eliminar borradores; los emitidos se cancelan."""
        oficio = self.get_object()
        if oficio.estado != Oficio.Estado.BORRADOR:
            return Response(
                {
                    "detail": (
                        "Solo se pueden eliminar borradores. Para un oficio con "
                        "folio usa «Cancelar oficio»."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        oficio.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def emitir(self, request, pk=None):
        """Emite un borrador asignándole folio consecutivo y sello QR opcional."""
        oficio = self.get_object()
        try:
            emitido = services.emitir_borrador(oficio)
        except ValueError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        cargado = self.get_queryset().get(pk=emitido.pk)
        return Response(self.get_serializer(cargado).data)

    @action(detail=True, methods=["post"])
    def duplicar(self, request, pk=None):
        """Copia el oficio como un nuevo borrador sin consumir folio."""
        origen = self.get_object()
        copia = services.duplicar_oficio(origen, request.user)
        cargado = self.get_queryset().get(pk=copia.pk)
        return Response(
            self.get_serializer(cargado).data, status=status.HTTP_201_CREATED
        )

    @action(detail=False, methods=["post"], url_path="vista-previa")
    def vista_previa(self, request):
        """Genera un PDF temporal con marca de agua sin guardar ni gastar folio."""
        entrada = VistaPreviaOficioSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        d = entrada.validated_data
        serie = d.get("serie") or SerieOficio.objects.first()
        fecha = d.get("fecha") or timezone.localdate()
        temporal = Oficio(
            serie=serie,
            anio=fecha.year,
            folio=d.get("folio") or None,
            fecha=fecha,
            lugar=d.get("lugar", ""),
            destinatario=d.get("destinatario", ""),
            cargo_destinatario=d.get("cargo_destinatario", ""),
            dependencia=d.get("dependencia", ""),
            asunto=d.get("asunto", "") or "Vista previa",
            cuerpo=d.get("cuerpo", ""),
            con_copia=d.get("con_copia", ""),
            incluir_lema=d.get("incluir_lema", True),
            con_validacion=d.get("con_validacion", False),
            estado=Oficio.Estado.BORRADOR,
        )
        firmantes = []
        for item in d.get("firmantes", []):
            puesto = item.get("puesto")
            firmantes.append(
                {
                    "encabezado": item.get("encabezado", ""),
                    "puesto": puesto,
                    "nombre": (item.get("nombre") or "").strip()
                    or (puesto.nombre if puesto else ""),
                    "cargo": (item.get("cargo") or "").strip()
                    or (puesto.cargo if puesto else ""),
                    "usar_firma_digital": bool(item.get("usar_firma_digital", False)),
                    "firma_imagen": None,
                }
            )
        contenido = pdf.oficio_en_pdf(
            temporal, muestra=True, firmantes_override=firmantes
        )
        resp = HttpResponse(contenido, content_type="application/pdf")
        resp["Content-Disposition"] = 'inline; filename="vista-previa-oficio.pdf"'
        resp["Cache-Control"] = "private, no-store"
        return resp

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """Entrega el PDF oficial membretado del oficio."""
        oficio = self.get_object()
        resp = HttpResponse(services.pdf_oficio(oficio), content_type="application/pdf")
        limpio = (oficio.folio or f"borrador-{oficio.pk}").replace("/", "-")
        resp["Content-Disposition"] = f'inline; filename="oficio-{limpio}.pdf"'
        resp["Cache-Control"] = "private, no-store"
        return resp

    @action(detail=True, methods=["get"])
    def docx(self, request, pk=None):
        """Entrega el oficio editable en formato Word ``.docx``."""
        oficio = self.get_object()
        resp = HttpResponse(
            docx_export.oficio_en_docx(oficio), content_type=DOCX_CONTENT_TYPE
        )
        limpio = (oficio.folio or f"borrador-{oficio.pk}").replace("/", "-")
        resp["Content-Disposition"] = f'attachment; filename="oficio-{limpio}.docx"'
        resp["Cache-Control"] = "private, no-store"
        return resp

    @action(
        detail=True,
        methods=["get", "post", "delete"],
        parser_classes=[MultiPartParser],
    )
    def acuse(self, request, pk=None):
        """Descarga, sube o quita el PDF escaneado del acuse o copia firmada."""
        oficio = Oficio.objects.get(pk=self.get_object().pk)
        limpio = (oficio.folio or f"borrador-{oficio.pk}").replace("/", "-")
        if request.method == "GET":
            if not oficio.acuse_pdf:
                return Response(
                    {"detail": "Este oficio no tiene acuse PDF."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            resp = HttpResponse(bytes(oficio.acuse_pdf), content_type="application/pdf")
            resp["Content-Disposition"] = f'inline; filename="acuse-{limpio}.pdf"'
            resp["Cache-Control"] = "private, no-store"
            return resp
        if request.method == "DELETE":
            oficio.acuse_pdf = None
            oficio.acuse_nombre = ""
            oficio.save(update_fields=["acuse_pdf", "acuse_nombre"])
            return Response(status=status.HTTP_204_NO_CONTENT)
        entrada = AcusePdfSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nombre, contenido = entrada.validated_data["archivo"]
        oficio.acuse_pdf = contenido
        oficio.acuse_nombre = nombre
        oficio.save(update_fields=["acuse_pdf", "acuse_nombre"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=True, methods=["post"], url_path="marcar-enviado")
    def marcar_enviado(self, request, pk=None):
        """Marca el oficio como enviado y registra la fecha."""
        oficio = self.get_object()
        if oficio.estado == Oficio.Estado.BORRADOR:
            return Response(
                {"detail": "Primero emite el borrador para asignarle folio."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if oficio.estado == Oficio.Estado.CANCELADO:
            return Response(
                {"detail": "No se puede enviar un oficio cancelado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        oficio.estado = Oficio.Estado.ENVIADO
        oficio.fecha_envio = oficio.fecha_envio or timezone.localdate()
        oficio.save(update_fields=["estado", "fecha_envio"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=True, methods=["post"], url_path="marcar-respondido")
    def marcar_respondido(self, request, pk=None):
        """Marca el oficio como respondido."""
        oficio = self.get_object()
        if oficio.estado == Oficio.Estado.BORRADOR:
            return Response(
                {"detail": "Primero emite el borrador para asignarle folio."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if oficio.estado == Oficio.Estado.CANCELADO:
            return Response(
                {"detail": "No se puede responder un oficio cancelado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        oficio.estado = Oficio.Estado.RESPONDIDO
        oficio.save(update_fields=["estado"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """Cancela el oficio conservando su folio y exigiendo motivo."""
        oficio = self.get_object()
        if oficio.estado == Oficio.Estado.BORRADOR:
            return Response(
                {"detail": "Un borrador sin folio se elimina directamente."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if oficio.estado == Oficio.Estado.CANCELADO:
            return Response(
                {"detail": "Este oficio ya está cancelado."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        entrada = CancelarOficioSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        oficio.estado = Oficio.Estado.CANCELADO
        oficio.motivo_cancelacion = entrada.validated_data["motivo"]
        oficio.save(update_fields=["estado", "motivo_cancelacion"])
        return Response(self.get_serializer(self.get_queryset().get(pk=oficio.pk)).data)

    @action(detail=False, methods=["get"])
    def excel(self, request):
        """Exporta los oficios filtrados en Excel."""
        return excel.oficios_en_excel(self.get_queryset())


class MinutaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Minutas de juntas con folio anual, acuerdos y PDF."""

    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        """Leer y contestar va con entrar; gestionar requiere ``maneja_oficios``."""
        if self.action in ("list", "retrieve", "pdf", "contestar", "proximas"):
            return [IsAuthenticated()]
        return [ManejaOficios()]

    def get_serializer_class(self):
        """En la lista no va lo que se escribió, para que cargue rápido."""
        return MinutaSerializer if self.action == "list" else MinutaDetalleSerializer

    def get_serializer_context(self):
        """Lo pendiente de otras juntas solo sale a quien las ve todas."""
        gestiona = permisos_de(self.request.user).maneja_oficios
        return {**super().get_serializer_context(), "gestiona": gestiona}

    def get_queryset(self):
        """Las que puede ver, con conteo de acuerdos y filtros."""
        qs = (
            services.minutas_de(self.request.user)
            .select_related("creada_por", "aprobada_por")
            .annotate(
                acuerdos_total=Count("acuerdos"),
                acuerdos_pendientes=Count(
                    "acuerdos", filter=Q(acuerdos__estado__in=Acuerdo.ABIERTOS)
                ),
            )
            .order_by("-fecha", "-anio", "-consecutivo", "-id")
        )
        if self.action != "list":
            return qs.select_related("reunion", "continua_de").prefetch_related(
                "asistentes", "puntos", "acuerdos__responsable", "acuerdos__minuta"
            )
        params = self.request.query_params
        if tipo := params.get("tipo", "").strip():
            qs = qs.filter(tipo=tipo)
        if estado := params.get("estado", "").strip():
            qs = qs.filter(estado=estado)
        if (anio := params.get("anio", "").strip()) and anio.isdigit():
            qs = qs.filter(anio=anio)
        if q := params.get("q", "").strip()[:80]:
            suya = OuterRef("pk")
            qs = qs.filter(
                Q(folio__icontains=q)
                | busca_nombre("titulo", q)
                | busca_nombre("lugar", q)
                | Exists(
                    AsistenteMinuta.objects.filter(
                        busca_nombre("nombre", q), minuta=suya
                    )
                )
                | Exists(
                    PuntoMinuta.objects.filter(busca_nombre("titulo", q), minuta=suya)
                )
            )
        return qs

    def _completa(self, pk, estado=status.HTTP_200_OK) -> Response:
        minuta = self.get_queryset().get(pk=pk)
        return Response(self.get_serializer(minuta).data, status=estado)

    def create(self, request, *args, **kwargs):
        """Crea la minuta con folio anual, o convoca la junta (``convocar``)."""
        entrada = self.get_serializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        minuta = services.crear_minuta(entrada.validated_data, request.user)
        return self._completa(minuta.pk, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        """La corrige mientras no esté aprobada."""
        minuta = self.get_object()
        entrada = self.get_serializer(minuta, data=request.data, partial=True)
        entrada.is_valid(raise_exception=True)
        services.cambiar_minuta(minuta, entrada.validated_data)
        return self._completa(minuta.pk)

    @action(detail=False, methods=["get"])
    def proximas(self, request):
        """Las juntas a las que está convocado quien pregunta."""
        return Response(services.proximas_juntas(request.user))

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """Entrega el PDF membretado de la minuta."""
        minuta = self.get_object()
        resp = HttpResponse(pdf.minuta_en_pdf(minuta), content_type="application/pdf")
        limpio = minuta.folio.replace("/", "-")
        resp["Content-Disposition"] = f'inline; filename="minuta-{limpio}.pdf"'
        resp["Cache-Control"] = "private, no-store"
        return resp

    @action(detail=True, methods=["post"])
    def contestar(self, request, pk=None):
        """Dice si va a la junta."""
        entrada = ContestarMinutaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        va = entrada.validated_data["va"]
        services.contestar_minuta(self.get_object(), request.user, va)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def levantar(self, request, pk=None):
        """Empieza la minuta de una junta que se convocó."""
        services.levantar_minuta(self.get_object())
        return self._completa(pk)

    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        """Marca la minuta como aprobada."""
        services.aprobar_minuta(self.get_object(), request.user)
        return self._completa(pk)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """Cancela una minuta."""
        services.cancelar_minuta(self.get_object(), request.user)
        return self._completa(pk)


class AcuerdoViewSet(viewsets.ModelViewSet):
    """Seguimiento de acuerdos derivados de minutas."""

    serializer_class = AcuerdoSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Crear, borrar y Excel requieren gestionar; PATCH valida responsable."""
        if self.action in ("create", "destroy", "excel"):
            return [ManejaOficios()]
        return [IsAuthenticated()]

    def get_queryset(self):
        """Filtra por estado, minuta, propios o búsqueda."""
        qs = services.acuerdos_de(self.request.user).select_related(
            "minuta", "responsable"
        )
        if self.action not in ("list", "excel"):
            return qs
        params = self.request.query_params
        estado = params.get("estado", "abiertos").strip()
        hoy = timezone.localdate()
        if estado == "abiertos":
            qs = qs.filter(estado__in=Acuerdo.ABIERTOS)
        elif estado == "vencidos":
            qs = qs.filter(estado__in=Acuerdo.ABIERTOS, fecha_limite__lt=hoy)
        elif estado in (Acuerdo.Estado.CUMPLIDO, Acuerdo.Estado.CANCELADO):
            qs = qs.filter(estado=estado)
        if params.get("mios") == "1":
            qs = qs.filter(responsable=self.request.user)
        if (minuta := params.get("minuta", "").strip()) and minuta.isdigit():
            qs = qs.filter(minuta_id=minuta)
        if q := params.get("q", "").strip()[:80]:
            qs = qs.filter(
                busca_nombre("descripcion", q)
                | busca_nombre("responsable_nombre", q)
                | Q(minuta__folio__icontains=q)
                | busca_nombre("minuta__titulo", q)
            )
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        """Solo mientras se escribe la minuta."""
        minuta = serializer.validated_data["minuta"]
        services.minuta_en(minuta.pk, Minuta.Estado.BORRADOR)
        serializer.save()

    @transaction.atomic
    def perform_destroy(self, instance):
        """Aprobada la minuta, ya no se quita."""
        services.minuta_en(instance.minuta_id, Minuta.Estado.BORRADOR)
        instance.delete()

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        """Gestión edita todo hasta aprobarla; después, y el responsable, el avance."""
        acuerdo = self.get_object()
        minuta = services.minuta_en(
            acuerdo.minuta_id, Minuta.Estado.BORRADOR, Minuta.Estado.APROBADA
        )
        maneja = permisos_de(request.user).maneja_oficios
        if not maneja and acuerdo.responsable_id != request.user.id:
            raise PermissionDenied("Solo el responsable o gestión actualiza esto.")
        todo = maneja and minuta.estado == Minuta.Estado.BORRADOR
        cls = AcuerdoSerializer if todo else AvanceAcuerdoSerializer
        entrada = cls(acuerdo, data=request.data, partial=True)
        entrada.is_valid(raise_exception=True)
        estado_nuevo = entrada.validated_data.get("estado", acuerdo.estado)
        extra = {"actualizado_por": request.user}
        if estado_nuevo == Acuerdo.Estado.CUMPLIDO and not acuerdo.cumplido_en:
            extra["cumplido_en"] = timezone.now()
        elif estado_nuevo in Acuerdo.ABIERTOS:
            extra["cumplido_en"] = None
        entrada.save(**extra)
        cargado = self.get_queryset().get(pk=acuerdo.pk)
        return Response(AcuerdoSerializer(cargado).data)

    @action(detail=False, methods=["get"])
    def excel(self, request):
        """Exporta los acuerdos filtrados en Excel."""
        return excel.acuerdos_en_excel(self.get_queryset())


class ResumenOficiosView(APIView):
    """Totales de oficios, minutas y acuerdos para Inicio y las listas."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Incluye totales globales y acuerdos propios del usuario."""
        return Response(services.resumen_modulo(request.user))


class OpcionesOficiosView(APIView):
    """Catálogos ligeros, destinatarios recientes y membrete para el redactor."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Incluye series, puestos con ``con_firma``, personas y datos de hoja."""
        puestos = Puesto.objects.annotate(
            con_firma=Exists(FirmaPuesto.objects.filter(puesto_id=OuterRef("pk")))
        ).order_by("id")
        gestiona = permisos_de(request.user).maneja_oficios
        # shortcut: las últimas 50; un buscador si continúan juntas más viejas.
        juntas = Minuta.objects.filter(
            estado__in=(Minuta.Estado.BORRADOR, Minuta.Estado.APROBADA)
        ).order_by("-fecha", "-id")[:50]
        return Response(
            {
                "series": SerieOficioSerializer(
                    SerieOficio.objects.filter(activa=True).order_by(
                        "orden", "prefijo"
                    ),
                    many=True,
                ).data,
                "puestos": PuestoOpcionSerializer(puestos, many=True).data,
                "personas": PersonaOpcionSerializer(
                    User.objects.filter(is_active=True).order_by(
                        "first_name", "username"
                    ),
                    many=True,
                ).data,
                "empleados": list(Empleado.objects.values("id", "nombre"))
                if gestiona
                else [],
                "juntas": [{"id": m.pk, "nombre": str(m)} for m in juntas]
                if gestiona
                else [],
                "destinatarios_recientes": services.destinatarios_recientes()
                if gestiona
                else [],
                "config_hoja": {
                    "institucion": settings.INSTITUCION,
                    "dependencia": settings.DEPENDENCIA,
                    "unidad": settings.UNIDAD,
                    "ciudad": settings.CIUDAD,
                    "lema": settings.LEMA,
                    "pie_direccion": settings.PIE_DIRECCION,
                },
            }
        )
