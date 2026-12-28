"""API de la asistencia: los checadores, los celulares y lo que lleva una persona."""

from datetime import date, timedelta

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from acceso.modulos import encendidos
from acceso.segundo_paso import cuadros_qr
from constancias.models import Empleado, permisos_de
from constancias.padron import TAMANO_MAXIMO
from constancias.pdf import texto_de
from constancias.periodos import es_inhabil
from constancias.throttles import ChecadorThrottle

from . import asistencia, horario, reloj
from .models import Checador, DiasDeClase, Justificacion, Registro
from .serializers import (
    AnotarAsistenciaSerializer,
    ChecadorSerializer,
    ChecarSerializer,
    DiasDeClaseSerializer,
    JustificacionSerializer,
    RangoSerializer,
    ResolverSerializer,
)

HECHO = status.HTTP_204_NO_CONTENT
CELULAR, PANTALLA = "fime_celular", "fime_checador"
DIAS_DE_EXCEL = 62  # un renglón por clase: más días tardan mucho en bajar


class LlevaAsistencia(IsAuthenticated):
    """La de todos: quien tiene el permiso."""

    message = "No tienes permiso para llevar la asistencia."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        return (
            super().has_permission(request, view)
            and permisos_de(request.user).lleva_asistencia
        )


def _de_otra_persona(request, docente: Empleado) -> None:
    """Nadie anota ni justifica lo suyo, salvo el administrador."""
    if not request.user.is_staff and horario.docente_de(request.user) == docente:
        msg = "Lo tuyo lo tiene que revisar otra persona."
        raise PermissionDenied(msg)


# --- Sin cuenta: la pantalla y el celular -------------------------------------
def _recordar(respuesta: Response, cual: str, clave: str) -> Response:
    """La clave se queda en ese navegador, donde nadie la puede leer ni copiar."""
    respuesta.set_cookie(
        cual,
        clave,
        max_age=timedelta(days=400),  # lo más que acepta un navegador; se renueva
        path="/api/docentes/",
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )
    return respuesta


class _SinCuenta(APIView):
    """Se identifican con la clave que guarda el aparato, que no se puede adivinar."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ChecadorThrottle]

    def initial(self, request, *args, **kwargs):
        """Con el módulo apagado no existe."""
        super().initial(request, *args, **kwargs)
        if "docentes" not in encendidos():
            raise NotFound


class CodigoDelChecadorView(_SinCuenta):
    """Lo que muestra la pantalla: un código nuevo cada pocos segundos."""

    def post(self, request):
        """El de este momento; la primera vez, con la clave de su enlace."""
        clave = str(request.data.get("clave") or request.COOKIES.get(PANTALLA, ""))
        hallado = asistencia.codigo_para(clave)
        if not hallado:
            raise NotFound
        checador, codigo = hallado
        # Detrás del # no llega a ningún registro del servidor.
        sitio = request.headers.get("Origin") or request.build_absolute_uri("/")
        datos = {
            "nombre": checador.nombre,
            "qr": cuadros_qr(f"{sitio.rstrip('/')}/checar#{codigo}"),
            "cambia": asistencia.CAMBIA,
            "hora": f"{timezone.localtime():%H:%M}",
        }
        return _recordar(Response(datos), PANTALLA, clave)


class ChecarView(_SinCuenta):
    """El celular de un docente escaneó el código."""

    def post(self, request):
        """Anota su llegada y le dice cómo van sus clases de hoy."""
        entrada = ChecarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        clave = request.COOKIES.get(CELULAR, "")
        celular = asistencia.de_quien(clave)
        if not celular:
            raise NotFound
        registro = asistencia.checar(entrada.validated_data["codigo"], celular)
        hoy = timezone.localdate()
        datos = {
            "nombre": celular.empleado.nombre,
            "hora": f"{timezone.localtime(registro.momento):%H:%M}",
            "clases": asistencia.de_rango(hoy, hoy, celular.empleado),
        }
        return _recordar(Response(datos), CELULAR, clave)


class ChecadorDeRedView(_SinCuenta):
    """Lo que habla el checador físico: el protocolo ADMS (PUSH) de ZKTeco.

    shortcut: se identifica con su número de serie, que es lo único que manda; quien lo
    lea en su etiqueta podría hacerse pasar por él. Si el modelo permite poner una
    clave, pedirla también.
    """

    def perform_content_negotiation(self, request, force=False):
        """Siempre se contesta en texto, diga lo que diga que acepta."""
        return super().perform_content_negotiation(request, force=True)

    def initial(self, request, *args, **kwargs):
        """Solo los que ya se dieron de alta; los demás no existen."""
        super().initial(request, *args, **kwargs)
        serie = request.query_params.get("SN", "").upper()
        self.checador = Checador.objects.filter(serie=serie).first()
        if not self.checador:
            raise NotFound
        Checador.objects.filter(pk=self.checador.pk).update(visto=timezone.now())

    def _texto(self, texto: str) -> HttpResponse:
        return HttpResponse(texto, content_type="text/plain; charset=utf-8")

    def get(self, request, pedido):
        """Al encender pregunta qué manda; después, si hay algo que hacer (nunca)."""
        return self._texto(reloj.opciones(self.checador) if pedido == "cdata" else "OK")

    def post(self, request, pedido):
        """Guarda los registros; de lo demás (huellas, rostros, fotos) no lee nada."""
        if pedido != "cdata" or request.query_params.get("table") != "ATTLOG":
            return self._texto("OK")
        recibidos = reloj.recibir(
            self.checador, request.body.decode("utf-8", errors="replace")
        )
        return self._texto(f"OK: {recibidos}")


# --- El docente ----------------------------------------------------------------
class MiAsistenciaView(APIView):
    """La de quien pregunta."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Sus clases de un periodo, lo que falta y lo que ha justificado."""
        if not (yo := horario.docente_de(request.user)):
            return Response({"id": None})
        hoy = timezone.localdate()
        cursos = list(DiasDeClase.objects.filter(desde__lte=hoy))
        pedido = request.query_params.get("periodo")
        curso = next((c for c in cursos if c.periodo == pedido), None) or next(
            iter(cursos), None
        )
        clases = (
            asistencia.de_rango(curso.desde, min(curso.hasta, hoy), yo) if curso else []
        )
        este = asistencia.de_quien(request.COOKIES.get(CELULAR, ""))
        return Response(
            {
                "id": yo.pk,
                "con_celular": Checador.objects.filter(serie=None).exists(),
                "celular": hasattr(yo, "celular"),
                "es_este": este is not None and este.empleado == yo,
                "periodo": curso.periodo if curso else "",
                "periodos": [
                    {"clave": c.periodo, "texto": texto_de(c.periodo)} for c in cursos
                ],
                "cuenta": asistencia.contar(clases),
                "hoy": [c for c in clases if c["fecha"] == hoy],
                "por_justificar": [
                    c
                    for c in reversed(clases)
                    if c["estado"] in (asistencia.SIN_REGISTRO, asistencia.TARDE)
                ],
                "justificaciones": JustificacionSerializer(
                    yo.justificaciones.all()[:50], many=True
                ).data,
            }
        )


class MiCelularView(APIView):
    """El celular con que checa quien pregunta."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """Enlaza el navegador con que se pide."""
        if not (yo := horario.docente_de(request.user)):
            raise NotFound
        return _recordar(Response(status=HECHO), CELULAR, asistencia.enlazar(yo))


class MisJustificacionesView(APIView):
    """Las que pide quien pregunta."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """Queda por revisar."""
        if not (yo := horario.docente_de(request.user)):
            raise NotFound
        entrada = JustificacionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        entrada.save(docente=yo)
        return Response(entrada.data, status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        """La retira, si nadie la ha revisado."""
        suyas = Justificacion.objects.filter(
            docente=horario.docente_de(request.user),
            estado=Justificacion.Estado.PENDIENTE,
        )
        get_object_or_404(suyas, pk=pk).delete()
        return Response(status=HECHO)


# --- Quien lleva la asistencia ---------------------------------------------------
class AsistenciaView(APIView):
    """La de un día, de todos."""

    permission_classes = [LlevaAsistencia]

    def get(self, request):
        """Cada clase de ese día y lo que hay por revisar."""
        try:
            fecha = date.fromisoformat(request.query_params.get("fecha", ""))
        except ValueError:
            fecha = timezone.localdate()
        curso = DiasDeClase.objects.filter(desde__lte=fecha, hasta__gte=fecha).first()
        return Response(
            {
                "fecha": fecha,
                "hay_curso": curso is not None,
                "inhabil": es_inhabil(fecha),
                "callados": [
                    {"nombre": c.nombre, "visto": c.visto}
                    for c in Checador.objects.exclude(serie=None).exclude(visto=None)
                    if not reloj.conectado(c)
                ],
                "clases": asistencia.de_rango(fecha, fecha),
                "por_revisar": JustificacionSerializer(
                    Justificacion.objects.filter(
                        estado=Justificacion.Estado.PENDIENTE
                    ).select_related("docente"),
                    many=True,
                ).data,
            }
        )

    def post(self, request):
        """Anota que sí dio una clase."""
        entrada = AnotarAsistenciaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        _de_otra_persona(request, entrada.validated_data["docente"])
        asistencia.anotar(**entrada.validated_data, usuario=request.user)
        return Response(status=HECHO)


class PendientesView(APIView):
    """Lo que hay que ver hoy, para Inicio."""

    permission_classes = [LlevaAsistencia]

    def get(self, request):
        """Cuántas clases van sin registro y cuántas justificaciones por revisar."""
        hoy = timezone.localdate()
        pendientes = Justificacion.objects.filter(estado=Justificacion.Estado.PENDIENTE)
        return Response(
            {
                "sin_registro": asistencia.contar(asistencia.de_rango(hoy, hoy))[
                    asistencia.SIN_REGISTRO
                ],
                "por_revisar": pendientes.count(),
            }
        )


class RegistroView(APIView):
    """Un registro que se anotó por error."""

    permission_classes = [LlevaAsistencia]

    def delete(self, request, pk):
        """Solo lo que anotó una persona; lo del checador y el reloj se queda."""
        registro = get_object_or_404(Registro, pk=pk, origen=Registro.Origen.MANO)
        _de_otra_persona(request, registro.empleado)
        registro.delete()
        return Response(status=HECHO)


class PorDocenteView(APIView):
    """Cómo va cada quien en unos días."""

    permission_classes = [LlevaAsistencia]

    def get(self, request):
        """Cuántas dio, cuántas tarde y cuántas sin registro; o el Excel."""
        entrada = RangoSerializer(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        desde, hasta = entrada.validated_data["desde"], entrada.validated_data["hasta"]
        if "excel" not in request.query_params:
            return Response(asistencia.por_docente(desde, hasta))
        if hasta - desde > timedelta(days=DIAS_DE_EXCEL):
            msg = "Baja hasta dos meses a la vez."
            raise serializers.ValidationError({"hasta": msg})
        respuesta = HttpResponse(
            asistencia.en_excel(desde, hasta),
            content_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
        )
        respuesta["Content-Disposition"] = (
            f'attachment; filename="asistencia-{desde}-a-{hasta}.xlsx"'
        )
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta


class JustificacionViewSet(viewsets.GenericViewSet):
    """Las que revisa o pone quien lleva la asistencia."""

    permission_classes = [LlevaAsistencia]
    queryset = Justificacion.objects.select_related("docente")
    lookup_value_regex = r"\d+"

    def create(self, request):
        """Se la pone a un docente, ya aceptada."""
        docente = get_object_or_404(
            Empleado, pk=request.data.get("docente") if request.data else None
        )
        _de_otra_persona(request, docente)
        entrada = JustificacionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        entrada.save(
            docente=docente,
            estado=Justificacion.Estado.ACEPTADA,
            resolvio=request.user,
        )
        return Response(entrada.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def resolver(self, request, pk=None):
        """La acepta o no."""
        justificacion = self.get_object()
        _de_otra_persona(request, justificacion.docente)
        entrada = ResolverSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        asistencia.resolver(justificacion, request.user, **entrada.validated_data)
        return Response(status=HECHO)


class DiasDeClaseView(APIView):
    """Desde cuándo y hasta cuándo se lleva la asistencia."""

    permission_classes = [LlevaAsistencia]

    def get(self, request):
        """Los de cada periodo, y los periodos con horario que todavía no tienen."""
        cursos = DiasDeClase.objects.all()
        ya = {c.periodo for c in cursos}
        periodos = sorted(
            horario.con_horario() | ya, key=lambda p: (p[:6], len(p)), reverse=True
        )
        return Response(
            {
                "cursos": DiasDeClaseSerializer(cursos, many=True).data,
                "periodos": [{"clave": p, "texto": texto_de(p)} for p in periodos],
            }
        )

    def post(self, request):
        """Los pone o los cambia."""
        entrada = DiasDeClaseSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        asistencia.poner_dias(entrada.validated_data)
        return Response(status=HECHO)


class ChecadorViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Los aparatos de red y las pantallas que muestran el código."""

    permission_classes = [LlevaAsistencia]
    serializer_class = ChecadorSerializer
    queryset = Checador.objects.all()
    pagination_class = None
    lookup_value_regex = r"\d+"

    def perform_create(self, serializer):
        """La clave de una pantalla se dice una sola vez: va en su enlace."""
        if serializer.validated_data["serie"]:
            serializer.save()
            return
        clave, huella = asistencia.nueva_clave()
        serializer.save(clave=huella)
        serializer.instance.enlace = clave

    @action(detail=True, methods=["post"])
    def enlace(self, request, pk=None):
        """Otro enlace; el anterior deja de servir."""
        checador = get_object_or_404(self.get_queryset(), pk=pk, serie=None)
        checador.enlace, checador.clave = asistencia.nueva_clave()
        checador.save(update_fields=["clave"])
        return Response(self.get_serializer(checador).data)


class RelojView(APIView):
    """El archivo del reloj checador."""

    permission_classes = [LlevaAsistencia]
    parser_classes = [MultiPartParser]

    def post(self, request):
        """Agrega los registros que faltaban."""
        subido = request.FILES.get("archivo")
        if not subido or subido.size > TAMANO_MAXIMO:
            msg = "Elige el archivo del reloj, de hasta 5 MB."
            raise serializers.ValidationError({"archivo": [msg]})
        try:
            return Response(reloj.cargar(subido.read()))
        except reloj.RelojInvalidoError as error:
            raise serializers.ValidationError({"archivo": [str(error)]}) from error
