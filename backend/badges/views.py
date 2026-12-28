"""Vistas de personal y endpoints públicos Open Badges 3.0 / did:web."""

import json
import re
from datetime import UTC, datetime

from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from acceso.modulos import encendidos
from constancias.gestion import busca_nombre
from constancias.models import normalizar_codigo
from constancias.seguridad import ObjetoJSONParser

from .crypto import (
    CONTEXTO_OBV3_SOLO,
    base_url_publica,
    did_web,
    documento_did,
    logro_json,
    perfil_emisor,
    url_linkedin,
    verificar_credencial_json,
    verificar_jwt,
)
from .excel import exportar_credenciales_excel
from .imagen import (
    MAX_VERIFICAR_BYTES,
    extraer_de_png,
    hornear_png,
    imagen_base_insignia,
    validar_y_normalizar_png,
)
from .models import Credencial, Insignia
from .pdf import credencial_en_pdf
from .permissions import PuedeManejarBadges
from .serializers import (
    CredencialDetalleSerializer,
    CredencialSerializer,
    EmisionMasivaSerializer,
    EmitirCredencialSerializer,
    InsigniaSerializer,
    RevocarSerializer,
)
from .services import (
    emitir_credencial,
    emitir_masivo,
    resumen_modulo,
    revocar_credencial,
)

_CODIGO_EN_URL_RE = re.compile(r"/credenciales/([A-Za-z0-9]+)/")


def _publico_activo() -> None:
    """Expone los endpoints públicos si el módulo está encendido o ya hay emitidas."""
    if "badges" not in encendidos() and not Credencial.objects.exists():
        raise NotFound("El módulo Badges está apagado.")


def _nombre_archivo_seguro(texto: str, sufijo: str) -> str:
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "-", texto or "insignia").strip("-")
    return f"{limpio[:60] or 'insignia'}{sufijo}"


def _datos_verificacion(cred: Credencial, base_url: str) -> dict:
    json_ok = verificar_credencial_json(cred.credencial_json)
    jwt_datos = verificar_jwt(cred.jwt_firmado)
    jwt_ok = jwt_datos is not None
    firmas_ok = json_ok and jwt_ok

    if not firmas_ok:
        estado = "alterada"
        valido = False
    elif cred.revocada_en is not None:
        estado = "revocada"
        valido = False
    elif cred.vence_en is not None and cred.vence_en < timezone.now():
        estado = "vencida"
        valido = False
    else:
        estado = "vigente"
        valido = True

    insignia = cred.insignia
    return {
        "valido": valido,
        "estado": estado,
        "verificacion_criptografica": {
            "json_ld_valida": json_ok,
            "vc_jwt_valida": jwt_ok,
            "algoritmo": "Ed25519 (EdDSA / eddsa-jcs-2022)",
            "did": did_web(base_url),
        },
        "credencial": {
            "folio": cred.folio,
            "codigo": cred.codigo,
            "codigo_formateado": cred.codigo_formateado,
            "insignia_nombre": insignia.nombre,
            "insignia_clave": insignia.clave,
            "insignia_tipo": insignia.tipo,
            "insignia_tipo_texto": insignia.get_tipo_display(),
            "descripcion": insignia.descripcion,
            "criterios": insignia.criterios,
            "etiquetas": insignia.lista_etiquetas,
            "receptor_nombre": cred.receptor_nombre,
            "emitida_en": cred.emitida_en,
            "vence_en": cred.vence_en,
            "revocada_en": cred.revocada_en,
            "motivo_revocacion": cred.motivo_revocacion,
            "evidencia_url": cred.evidencia_url,
            "evidencia_nota": cred.evidencia_nota,
            "emisor": perfil_emisor(base_url)["name"],
            "url_verificacion": f"{base_url}/insignia/{cred.codigo}",
            "url_linkedin": url_linkedin(cred, base_url),
            "url_imagen": (
                f"/api/badges/publico/credenciales/{cred.codigo}/imagen.png"
            ),
            "url_pdf": f"/api/badges/publico/credenciales/{cred.codigo}/pdf/",
            "url_json": f"/api/badges/publico/credenciales/{cred.codigo}/",
            "url_jwt": f"/api/badges/publico/credenciales/{cred.codigo}/jwt/",
        },
    }


def _extraer_codigo(payload: dict) -> str:
    cred_id = str(payload.get("id") or "")
    coincide = _CODIGO_EN_URL_RE.search(cred_id)
    if coincide:
        return coincide[1]
    estado = payload.get("credentialStatus")
    if isinstance(estado, dict):
        status_id = str(estado.get("id") or "")
        if "#" in status_id:
            return status_id.rsplit("#", 1)[1].strip()
    return ""


# --- Vistas de personal (/api/badges/...) -----------------------------------


class InsigniaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Catálogo de insignias (Achievement)."""

    serializer_class = InsigniaSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        """Lectura para quien entra al módulo; cambios solo con maneja_badges."""
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsAuthenticated(), PuedeManejarBadges()]

    def get_queryset(self):
        """Catálogo anotado con conteos de emisiones sin cargar el binario PNG."""
        ahora = timezone.now()
        qs = (
            Insignia.objects.sin_imagen()
            .select_related("actividad_ae")
            .annotate(
                total_emitidas=Count("credenciales"),
                vigentes=Count(
                    "credenciales",
                    filter=Q(credenciales__revocada_en__isnull=True)
                    & (
                        Q(credenciales__vence_en__isnull=True)
                        | Q(credenciales__vence_en__gte=ahora)
                    ),
                ),
            )
        )
        activa = self.request.query_params.get("activa", "")
        if activa in ("true", "1"):
            qs = qs.filter(activa=True)
        elif activa in ("false", "0"):
            qs = qs.filter(activa=False)
        tipo = self.request.query_params.get("tipo", "").strip()
        if tipo:
            qs = qs.filter(tipo=tipo)
        q = self.request.query_params.get("q", "").strip()
        if q:
            qs = qs.filter(
                busca_nombre("nombre", q)
                | Q(clave__icontains=q)
                | busca_nombre("etiquetas", q)
            )
        return qs.order_by("-activa", "nombre", "id")

    def perform_create(self, serializer):
        """Guarda quién dio de alta la insignia."""
        serializer.save(creada_por=self.request.user)

    @action(
        detail=True,
        methods=["post", "delete"],
        parser_classes=[MultiPartParser],
        url_path="imagen",
    )
    def imagen(self, request, pk=None):
        """Sube o elimina el PNG personalizado de la insignia."""
        insignia = self.get_object()
        if request.method == "DELETE":
            insignia.imagen_png = None
            insignia.imagen_nombre = ""
            insignia.save(update_fields=["imagen_png", "imagen_nombre", "actualizada"])
            return Response(status=status.HTTP_204_NO_CONTENT)

        archivo = request.FILES.get("imagen")
        if not archivo:
            return Response(
                {"imagen": ["Selecciona un archivo de imagen."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            png_limpio = validar_y_normalizar_png(archivo)
        except ValueError as error:
            return Response(
                {"imagen": [str(error)]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        nombre_limpio = _nombre_archivo_seguro(archivo.name.rsplit(".", 1)[0], ".png")
        insignia.imagen_png = png_limpio
        insignia.imagen_nombre = nombre_limpio
        insignia.save(update_fields=["imagen_png", "imagen_nombre", "actualizada"])
        return Response(self.get_serializer(insignia).data)


class CredencialViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Gestión de credenciales Open Badges 3.0 emitidas."""

    http_method_names = ["get", "post", "head", "options"]

    def get_permissions(self):
        """Consulta y descargas para quien entra; emitir/revocar/Excel para gestor."""
        if self.action in ("list", "retrieve", "pdf", "imagen"):
            return [IsAuthenticated()]
        return [IsAuthenticated(), PuedeManejarBadges()]

    def get_serializer_class(self):
        """Detalle incluye JSON-LD y VC-JWT; lista los omite por ligereza."""
        if self.action == "retrieve":
            return CredencialDetalleSerializer
        if self.action == "create":
            return EmitirCredencialSerializer
        return CredencialSerializer

    def get_queryset(self):
        """Filtra credenciales emitidas por insignia, estado, receptor o texto."""
        qs = Credencial.objects.select_related(
            "insignia", "alumno", "empleado", "emitida_por", "revocada_por"
        ).defer("insignia__imagen_png")
        if self.action != "retrieve":
            qs = qs.defer("credencial_json", "jwt_firmado")
        insignia_id = self.request.query_params.get("insignia", "").strip()
        if insignia_id.isdigit():
            qs = qs.filter(insignia_id=int(insignia_id))
        estado = self.request.query_params.get("estado", "").strip()
        ahora = timezone.now()
        if estado == "vigente":
            qs = qs.filter(revocada_en__isnull=True).filter(
                Q(vence_en__isnull=True) | Q(vence_en__gte=ahora)
            )
        elif estado == "vencida":
            qs = qs.filter(revocada_en__isnull=True, vence_en__lt=ahora)
        elif estado == "revocada":
            qs = qs.filter(revocada_en__isnull=False)
        tipo = self.request.query_params.get("tipo_receptor", "").strip()
        if tipo == "alumno":
            qs = qs.filter(alumno__isnull=False)
        elif tipo == "empleado":
            qs = qs.filter(empleado__isnull=False)
        elif tipo == "externo":
            qs = qs.filter(alumno__isnull=True, empleado__isnull=True)
        q = self.request.query_params.get("q", "").strip()
        if q:
            limpio = normalizar_codigo(q)
            filtro = (
                busca_nombre("receptor_nombre", q)
                | busca_nombre("insignia__nombre", q)
                | Q(alumno__matricula__icontains=q)
                | Q(empleado__expediente__icontains=q)
                | Q(codigo__icontains=limpio if limpio else q)
            )
            coincide = re.fullmatch(r"BG-?0*(\d+)", q.upper())
            if coincide:
                filtro |= Q(pk=int(coincide[1]))
            qs = qs.filter(filtro)
        return qs

    def create(self, request, *args, **kwargs):
        """Emite y firma una credencial individual Open Badges 3.0."""
        serializer = EmitirCredencialSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        cred = emitir_credencial(
            insignia=datos["insignia"],
            usuario=request.user,
            base_url=base_url_publica(request),
            alumno=datos.get("alumno"),
            empleado=datos.get("empleado"),
            receptor_nombre=datos.get("receptor_nombre", ""),
            receptor_correo=datos.get("receptor_correo", ""),
            evidencia_url=datos.get("evidencia_url", ""),
            evidencia_nota=datos.get("evidencia_nota", ""),
            vence_en=datos.get("vence_en"),
        )
        salida = CredencialDetalleSerializer(cred, context={"request": request})
        return Response(salida.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="masivo")
    def masivo(self, request):
        """Emite una insignia en lote a matrículas, expedientes o externos."""
        serializer = EmisionMasivaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        resultado = emitir_masivo(
            insignia=datos["insignia"],
            usuario=request.user,
            base_url=base_url_publica(request),
            matriculas=datos["matriculas"],
            expedientes=datos["expedientes"],
            externos=datos["externos"],
            evidencia_url=datos["evidencia_url"],
            evidencia_nota=datos["evidencia_nota"],
            vence_en=datos["vence_en"],
        )
        return Response(
            {
                "emitidas_count": len(resultado["emitidas"]),
                "emitidas": CredencialSerializer(
                    resultado["emitidas"],
                    many=True,
                    context={"request": request},
                ).data,
                "omitidas": resultado["omitidas"],
                "errores": resultado["errores"],
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="revocar")
    def revocar(self, request, pk=None):
        """Revoca una credencial emitida registrando motivo y responsable."""
        cred = self.get_object()
        serializer = RevocarSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        revocar_credencial(cred, request.user, serializer.validated_data["motivo"])
        salida = CredencialDetalleSerializer(cred, context={"request": request})
        return Response(salida.data)

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        """Descarga el certificado PDF con emblema y código QR."""
        cred = self.get_object()
        base = base_url_publica(request)
        url_verif = f"{base}/insignia/{cred.codigo}"
        contenido = credencial_en_pdf(cred, url_verif)
        nombre = _nombre_archivo_seguro(cred.folio, ".pdf")
        resp = HttpResponse(contenido, content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{nombre}"'
        resp["Cache-Control"] = "private, no-store"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp

    @action(detail=True, methods=["get"], url_path="imagen")
    def imagen(self, request, pk=None):
        """Descarga el PNG horneado (Open Badges 3.0)."""
        cred = get_object_or_404(Credencial.objects.select_related("insignia"), pk=pk)
        json_str = json.dumps(cred.credencial_json, ensure_ascii=False)
        baked = hornear_png(imagen_base_insignia(cred.insignia), json_str)
        nombre = _nombre_archivo_seguro(cred.folio, "-ob3.png")
        resp = HttpResponse(baked, content_type="image/png")
        resp["Content-Disposition"] = f'attachment; filename="{nombre}"'
        resp["Cache-Control"] = "private, no-store"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp

    @action(detail=False, methods=["get"], url_path="excel")
    def excel(self, request):
        """Exporta el listado filtrado a Excel."""
        return exportar_credenciales_excel(self.get_queryset())


class ResumenBadgesView(APIView):
    """Resumen de cifras e identidad did:web del módulo Badges."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve conteos, estado de la llave y endpoints públicos OBv3."""
        return Response(resumen_modulo(base_url_publica(request)))


class OpcionesBadgesView(APIView):
    """Catálogos auxiliares para formularios (tipos OBv3 y actividades AE)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Lista tipos de logro y, si está encendido, actividades AE aprobadas."""
        actividades = []
        if "extracurriculares" in encendidos():
            from extracurriculares.models import ActividadAE

            actividades = list(
                ActividadAE.objects.filter(estado=ActividadAE.Estado.APROBADA)
                .order_by("-fecha_inicio", "nombre")
                .values("id", "nombre", "periodo")[:100]
            )
        return Response(
            {
                "tipos": [
                    {"valor": valor, "etiqueta": etiqueta}
                    for valor, etiqueta in Insignia.Tipo.choices
                ],
                "actividades_ae": actividades,
            }
        )


# --- Endpoints públicos Open Badges 3.0 / did:web ---------------------------


class DidDocumentView(APIView):
    """Documento W3C DID expuesto en ``/.well-known/did.json``."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Publica la llave pública Ed25519 en formato JsonWebKey2020."""
        _publico_activo()
        resp = Response(documento_did(base_url_publica(request)))
        resp["Cache-Control"] = "public, max-age=300"
        return resp


class EmisorPublicoView(APIView):
    """Perfil de emisor Open Badges 3.0."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Devuelve el perfil público Profile OBv3."""
        _publico_activo()
        return Response(perfil_emisor(base_url_publica(request)))


class RevocacionesPublicasView(APIView):
    """Lista pública de revocaciones conforme a ``1EdTechRevocationList``."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Devuelve las credenciales revocadas con su motivo."""
        _publico_activo()
        base = base_url_publica(request)
        revocadas = Credencial.objects.filter(revocada_en__isnull=False).order_by(
            "revocada_en", "id"
        )
        return Response(
            {
                "@context": CONTEXTO_OBV3_SOLO,
                "id": f"{base}/api/badges/publico/revocaciones/",
                "type": "1EdTechRevocationList",
                "issuer": did_web(base),
                "revokedAssertions": [
                    {
                        "id": (f"{base}/api/badges/publico/credenciales/{c.codigo}/"),
                        "revocationReason": c.motivo_revocacion,
                    }
                    for c in revocadas
                ],
            }
        )


class InsigniaPublicaView(APIView):
    """Definición pública Achievement JSON-LD de una insignia."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, clave: str):
        """Devuelve el objeto Achievement JSON-LD."""
        _publico_activo()
        insignia = get_object_or_404(Insignia.objects.sin_imagen(), clave=clave)
        return Response(logro_json(insignia, base_url_publica(request)))


class InsigniaImagenPublicaView(APIView):
    """Imagen PNG pública (personalizada o emblema FIME generado)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, clave: str):
        """Sirve el PNG base de la insignia."""
        _publico_activo()
        insignia = get_object_or_404(Insignia, clave=clave)
        resp = HttpResponse(imagen_base_insignia(insignia), content_type="image/png")
        resp["Cache-Control"] = "public, max-age=300"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class CredencialJsonPublicaView(APIView):
    """Credencial OpenBadgeCredential en formato JSON-LD con prueba Ed25519."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, codigo: str):
        """Sirve la credencial JSON-LD firmada."""
        _publico_activo()
        cred = get_object_or_404(Credencial, codigo=normalizar_codigo(codigo))
        return Response(cred.credencial_json)


class CredencialJwtPublicaView(APIView):
    """Credencial verificable en formato compacto VC-JWT (EdDSA)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, codigo: str):
        """Sirve la credencial en formato compacto VC-JWT."""
        _publico_activo()
        cred = get_object_or_404(Credencial, codigo=normalizar_codigo(codigo))
        resp = HttpResponse(
            cred.jwt_firmado,
            content_type="application/vc+jwt; charset=utf-8",
        )
        nombre = _nombre_archivo_seguro(cred.folio, ".jwt")
        resp["Content-Disposition"] = f'inline; filename="{nombre}"'
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class CredencialImagenPublicaView(APIView):
    """PNG horneado Open Badges 3.0 (``iTXt: openbadgecredential``)."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, codigo: str):
        """Sirve el PNG con el JSON-LD incrustado."""
        _publico_activo()
        cred = get_object_or_404(
            Credencial.objects.select_related("insignia"),
            codigo=normalizar_codigo(codigo),
        )
        json_str = json.dumps(cred.credencial_json, ensure_ascii=False)
        baked = hornear_png(imagen_base_insignia(cred.insignia), json_str)
        resp = HttpResponse(baked, content_type="image/png")
        if request.query_params.get("descargar") == "1":
            nombre = _nombre_archivo_seguro(cred.folio, "-ob3.png")
            resp["Content-Disposition"] = f'attachment; filename="{nombre}"'
        resp["Cache-Control"] = "public, max-age=300"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class CredencialPdfPublicaView(APIView):
    """Certificado PDF público con QR de verificación."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, codigo: str):
        """Sirve el PDF membretado de verificación."""
        _publico_activo()
        cred = get_object_or_404(
            Credencial.objects.select_related("insignia"),
            codigo=normalizar_codigo(codigo),
        )
        base = base_url_publica(request)
        contenido = credencial_en_pdf(cred, f"{base}/insignia/{cred.codigo}")
        nombre = _nombre_archivo_seguro(cred.folio, ".pdf")
        resp = HttpResponse(contenido, content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{nombre}"'
        resp["Cache-Control"] = "private, no-store"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class VerificarCredencialPublicaView(APIView):
    """Verifica en vivo una credencial por su código público."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, codigo: str):
        """Valida las firmas Ed25519 y el estado actual por código."""
        _publico_activo()
        limpio = normalizar_codigo(codigo)
        cred = (
            Credencial.objects.select_related("insignia")
            .defer("insignia__imagen_png")
            .filter(codigo=limpio)
            .first()
        )
        if not cred:
            return Response(
                {
                    "valido": False,
                    "estado": "no_encontrado",
                    "verificacion_criptografica": None,
                    "credencial": None,
                }
            )
        return Response(_datos_verificacion(cred, base_url_publica(request)))


class VerificarArchivoPublicoView(APIView):
    """Verifica un PNG horneado, un JSON-LD o un VC-JWT subido por un tercero."""

    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, ObjetoJSONParser]

    def post(self, request):
        """Extrae y comprueba la firma Ed25519 de un PNG, JSON-LD o VC-JWT."""
        _publico_activo()
        payload: dict | None = None
        origen = ""
        firma_valida = False

        if archivo := request.FILES.get("archivo"):
            if archivo.size > MAX_VERIFICAR_BYTES:
                return Response(
                    {"detail": "El archivo no debe pesar más de 4 MB."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            crudo = archivo.read()
            texto = extraer_de_png(crudo)
            if not texto:
                return Response(
                    {
                        "valido": False,
                        "estado": "sin_credencial",
                        "origen": "png",
                        "detalle": (
                            "El PNG no contiene metadatos Open Badges 3.0 "
                            "(openbadgecredential)."
                        ),
                    }
                )
            origen = "png"
            try:
                payload = json.loads(texto)
            except json.JSONDecodeError:
                return Response(
                    {
                        "valido": False,
                        "estado": "alterada",
                        "origen": origen,
                        "detalle": "El contenido incrustado en el PNG está dañado.",
                    }
                )
            firma_valida = verificar_credencial_json(payload)
        elif token := request.data.get("jwt"):
            origen = "jwt"
            payload = verificar_jwt(str(token))
            firma_valida = payload is not None
        elif isinstance(request.data.get("credencial"), dict):
            origen = "json"
            payload = request.data["credencial"]
            firma_valida = verificar_credencial_json(payload)
        else:
            return Response(
                {
                    "detail": (
                        "Sube un archivo PNG horneado, o envía un token «jwt» o un "
                        "objeto «credencial»."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not firma_valida or not isinstance(payload, dict):
            return Response(
                {
                    "valido": False,
                    "estado": "alterada",
                    "origen": origen,
                    "detalle": (
                        "La firma criptográfica Ed25519 no coincide con la llave "
                        "pública oficial de la FIME."
                    ),
                }
            )

        codigo = _extraer_codigo(payload)
        cred = (
            Credencial.objects.select_related("insignia")
            .defer("insignia__imagen_png")
            .filter(codigo=normalizar_codigo(codigo))
            .first()
            if codigo
            else None
        )
        motivo_revocacion = ""
        if cred and cred.revocada_en is not None:
            estado = "revocada"
            valido = False
            motivo_revocacion = cred.motivo_revocacion
            detalle = f"Credencial revocada. Motivo: {motivo_revocacion}"
        elif cred and cred.vence_en and cred.vence_en < timezone.now():
            estado = "vencida"
            valido = False
            detalle = "La credencial ha vencido."
        else:
            vencimiento = payload.get("validUntil")
            vencida_en_payload = False
            if isinstance(vencimiento, str):
                try:
                    dt_vence = datetime.fromisoformat(
                        vencimiento.replace("Z", "+00:00")
                    )
                    vencida_en_payload = dt_vence < datetime.now(UTC)
                except ValueError:
                    pass
            if vencida_en_payload:
                estado = "vencida"
                valido = False
                detalle = "La credencial ha vencido."
            else:
                estado = "vigente"
                valido = True
                detalle = "Firma Ed25519 auténtica de la FIME y credencial vigente."

        sujeto = payload.get("credentialSubject") or {}
        logro = sujeto.get("achievement") if isinstance(sujeto, dict) else {}
        return Response(
            {
                "valido": valido,
                "estado": estado,
                "origen": origen,
                "detalle": detalle,
                "motivo_revocacion": motivo_revocacion,
                "codigo": cred.codigo if cred else codigo,
                "insignia_nombre": (
                    logro.get("name", "") if isinstance(logro, dict) else ""
                ),
                "receptor_nombre": (
                    sujeto.get("name", "") if isinstance(sujeto, dict) else ""
                ),
                "emitida_en": payload.get("validFrom"),
                "vence_en": payload.get("validUntil"),
            }
        )
