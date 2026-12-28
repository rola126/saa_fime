"""La página del alumno (``/api/portal/``) y quien lo atiende (``/api/solicitudes/``).

Son dos entradas distintas: la sesión de un alumno no abre nada del sistema, y la del
personal no abre la página de un alumno.
"""

from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from acceso.bitacora import anotar
from acceso.modulos import encendidos, modulos_de
from constancias.gestion import busca_nombre
from constancias.models import Alumno, Documento, TipoDocumento, permisos_de
from constancias.serializers import DocumentoSerializer, EmitirSerializer
from constancias.services import pdf_de
from constancias.throttles import LoginPorUsuarioThrottle
from horarios import encuestas
from horarios.serializers import ApuntarseSerializer, ContestarSerializer
from pagos import adeudos, estado_de_cuenta
from pagos.models import Adeudo, CuentaRevisada, Ficha, Pago, TipoPersona, perfil_de
from pagos.serializers import CarreraSerializer, ElegidosSerializer
from pagos.services import fin_de
from privacidad import services as privacidad
from privacidad.models import Peticion
from privacidad.serializers import AvisoSerializer, PeticionDeAlumnoSerializer

from . import acceso, services
from .hojas import hojas_de_codigos
from .models import CodigoDeEntrada, Solicitud
from .serializers import (
    AdeudoDeAlumnoSerializer,
    ContrasenaSerializer,
    DarCodigoSerializer,
    EntradaSerializer,
    FichaDeAlumnoSerializer,
    MatriculaSerializer,
    PedirSerializer,
    RechazarSerializer,
    SolicitudDeAlumnoSerializer,
    SolicitudSerializer,
    TipoEnLineaSerializer,
    captura_de,
)

RECIENTES = 20  # shortcut: solo lo último; con páginas si alguien necesita lo anterior


# --- El alumno --------------------------------------------------------------
class PortalThrottle(UserRateThrottle):
    """Por alumno o, si no ha entrado, por IP; en la Facultad la comparten todos."""

    scope = "portal"


class PorMatriculaThrottle(LoginPorUsuarioThrottle):
    """Intentos de entrar contra la misma matrícula, vengan de donde vengan."""

    scope = "portal_matricula"
    campo = "matricula"


class CodigoThrottle(PorMatriculaThrottle):
    """Correos que se le pueden mandar a un alumno."""

    scope = "portal_codigo"


class PortalView(APIView):
    """Lo común: su sesión, su límite y que el módulo esté encendido."""

    authentication_classes = [acceso.SesionDeAlumno]
    throttle_classes = [PortalThrottle]

    def initial(self, request, *args, **kwargs):
        """Apagado el módulo, la página se cierra para todos."""
        if "solicitudes" not in encendidos():
            msg = "La página de alumnos está cerrada por ahora."
            raise NotFound(msg)
        super().initial(request, *args, **kwargs)

    @staticmethod
    def _privacidad(alumno) -> dict | None:
        """El aviso que no ha leído, sus datos y lo que ha pedido sobre ellos."""
        if "privacidad" not in encendidos():
            return None
        aviso = privacidad.por_leer(alumno)
        peticiones = Peticion.objects.filter(alumno=alumno).order_by("-id")[:RECIENTES]
        return {
            "aviso": aviso and AvisoSerializer(aviso).data,
            "correo": alumno.correo,
            "carrera": alumno.carrera,
            "peticiones": PeticionDeAlumnoSerializer(peticiones, many=True).data,
        }

    @staticmethod
    def datos(cuenta) -> Response:
        """Todo lo de su página: qué puede pedir, qué pidió y qué le cobran."""
        alumno = cuenta.alumno
        con_pagos = "pagos" in encendidos()
        duracion = services.duracion_de(alumno)
        solicitudes = alumno.solicitudes.select_related(
            "tipo", "documento__ficha__documento"
        ).prefetch_related(
            "documento__ficha__renglones__concepto", "documento__ficha__pagos"
        )
        debe = Adeudo.objects.por_cobrar().filter(alumno=alumno)
        fichas = Ficha.objects.filter(alumno=alumno, documento__solicitud=None)
        # La vencida de algo que todavía debe estorba: arriba se hace otra.
        vencidas = Ficha.objects.filter(
            vence__lte=timezone.now(), avisada=None, renglones__adeudo__in=debe
        ).exclude(pagos__in=Pago.objects.filter(anulado=None))
        fichas = fichas.exclude(pk__in=vencidas)
        debe = debe.select_related("concepto").prefetch_related(
            "renglones__ficha__pagos"
        )
        fichas = fichas.select_related("documento").prefetch_related(
            "renglones__concepto", "pagos"
        )
        return Response(
            {
                "alumno": {
                    "matricula": alumno.matricula,
                    "nombre": alumno.nombre,
                    "estado": alumno.estado,
                },
                "privacidad": PortalView._privacidad(alumno),
                "duracion": duracion,
                "servicios": services.servicios_para(perfil_de(alumno)),
                "tipos": TipoEnLineaSerializer(
                    services.que_puede_pedir(alumno),
                    many=True,
                    context={"alumno": alumno, "duracion": duracion},
                ).data,
                "solicitudes": SolicitudDeAlumnoSerializer(
                    solicitudes[:RECIENTES],
                    many=True,
                    context={"con_pagos": con_pagos},
                ).data,
                "debe": AdeudoDeAlumnoSerializer(
                    [a for a in debe if con_pagos and a.situacion == "por_cobrar"],
                    many=True,
                ).data,
                "estado_de_cuenta": con_pagos,
                # Si no pagó alguna a tiempo, no puede pedir nada.
                "cuotas": adeudos.cuotas_vencidas(alumno),
                "al_corriente": con_pagos
                and not debe
                and CuentaRevisada.objects.filter(alumno=alumno).exists(),
                "fichas": FichaDeAlumnoSerializer(
                    fichas[:RECIENTES] if con_pagos else [], many=True
                ).data,
                "prestamos": PortalView._prestamos(alumno),
                **PortalView._comunicacion(alumno),
                **PortalView._mantenimiento(alumno),
                "atencion": PortalView._atencion(alumno),
                "encuestas": encuestas.para(alumno),
                "extracurriculares": PortalView._extracurriculares(alumno),
                "badges": PortalView._badges(alumno),
                "cursos": PortalView._cursos(alumno),
            }
        )

    @staticmethod
    def _prestamos(alumno) -> list[dict]:
        if "laboratorios" not in encendidos():
            return []
        from laboratorios.models import Prestamo

        qs = (
            Prestamo.objects.filter(alumno=alumno)
            .select_related("material")
            # Primero lo que falta devolver.
            .order_by(F("fecha_devolucion").desc(nulls_first=True))[:RECIENTES]
        )
        return [
            {
                "id": p.id,
                "material": p.material.nombre,
                "taller": p.material.taller,
                "cantidad": p.cantidad,
                "fecha_limite": p.fecha_limite,
                "estado": p.estado,
            }
            for p in qs
        ]

    @staticmethod
    def _extracurriculares(alumno) -> dict | None:
        if "extracurriculares" not in encendidos():
            return None
        from extracurriculares.services import para_portal

        return para_portal(alumno)

    @staticmethod
    def _badges(alumno) -> list[dict] | None:
        if "badges" not in encendidos():
            return None
        from badges.crypto import base_url_publica
        from badges.services import para_portal

        return para_portal(alumno, base_url_publica())

    @staticmethod
    def _cursos(alumno) -> dict | None:
        if "cursos" not in encendidos():
            return None
        from cursos.services import para_portal

        return para_portal(alumno)

    @staticmethod
    def _comunicacion(alumno) -> dict:
        if "comunicacion" not in encendidos():
            return {"avisos": [], "eventos": []}
        from datetime import timedelta

        from comunicacion.models import AvisoOficial, EventoCalendario, Publico

        hoy = timezone.localdate()
        en_30 = hoy + timedelta(days=30)
        avisos = (
            AvisoOficial.objects.filter(
                activo=True,
                desde__lte=hoy,
                hasta__gte=hoy,
                publico__in=(Publico.TODOS, Publico.ALUMNOS),
            )
            .filter(Q(carrera=None) | Q(carrera__nombre=alumno.carrera))
            .filter(Q(semestre=None) | Q(semestre=alumno.semestre))
            .order_by("prioridad", "-desde", "-id")[:10]
        )
        eventos = EventoCalendario.objects.filter(
            fin__gte=hoy,
            inicio__lte=en_30,
            publico__in=(Publico.TODOS, Publico.ALUMNOS),
        ).order_by("inicio", "id")[:10]
        return {
            "avisos": [
                {
                    "id": a.id,
                    "titulo": a.titulo,
                    "cuerpo": a.cuerpo,
                    "prioridad": a.prioridad,
                    "hasta": a.hasta,
                }
                for a in avisos
            ],
            "eventos": [
                {
                    "id": e.id,
                    "titulo": e.titulo,
                    "categoria": e.categoria,
                    "inicio": e.inicio,
                    "fin": e.fin,
                }
                for e in eventos
            ],
        }

    @staticmethod
    def _mantenimiento(alumno) -> dict:
        if "mantenimiento" not in encendidos():
            return {"mantenimiento_activo": False, "reportes": []}
        from mantenimiento.models import Solicitud as Falla

        qs = (
            Falla.objects.filter(reportada_por_alumno=alumno)
            .select_related("equipo")
            .prefetch_related("avances")
            .order_by("-fecha", "-id")[:RECIENTES]
        )
        reportes = []
        for f in qs:
            ultimo = list(f.avances.all())[-1] if f.avances.all() else None
            reportes.append(
                {
                    "id": f.id,
                    "folio": f.folio,
                    "titulo": f.titulo,
                    "lugar": f.lugar,
                    "equipo_nombre": f.equipo.nombre if f.equipo_id else "",
                    "estado": f.estado,
                    "fecha": f.fecha,
                    "ultimo_avance": ultimo.nota if ultimo else "",
                }
            )
        return {"mantenimiento_activo": True, "reportes": reportes}

    @staticmethod
    def _atencion(alumno) -> dict | None:
        if "atencion" not in encendidos():
            return None
        from atencion.models import Caso

        qs = (
            Caso.objects.filter(alumno=alumno)
            .prefetch_related("respuestas__autor_personal")
            .order_by("-creado", "-id")[:RECIENTES]
        )
        return {
            "casos": [
                {
                    "id": c.id,
                    "folio": c.folio,
                    "tipo": c.tipo,
                    "categoria": c.categoria,
                    "asunto": c.asunto,
                    "mensaje": c.mensaje,
                    "estado": c.estado,
                    "limite": c.limite,
                    "creado": c.creado,
                    "respuestas": [
                        {
                            "id": r.id,
                            "de_alumno": r.de_alumno,
                            "autor": (
                                "Tú"
                                if r.de_alumno
                                else (
                                    r.autor_personal.get_full_name()
                                    or r.autor_personal.get_username()
                                    if r.autor_personal_id
                                    else "Facultad"
                                )
                            ),
                            "mensaje": r.mensaje,
                            "creado": r.creado,
                        }
                        for r in c.respuestas.all()
                    ],
                }
                for c in qs
            ]
        }


class EquipoPortalView(PortalView):
    """Datos mínimos de un equipo activo al escanear su QR desde /alumnos."""

    def get(self, request, pk: int):
        """404 si Mantenimiento está apagado o el equipo ya está de baja."""
        if "mantenimiento" not in encendidos():
            raise NotFound
        from mantenimiento.models import Equipo

        equipo = get_object_or_404(Equipo, pk=pk, baja=None)
        return Response(
            {
                "id": equipo.id,
                "nombre": equipo.nombre,
                "lugar": equipo.lugar,
                "numero": equipo.numero,
            }
        )


class ReportarFallaPortalView(PortalView):
    """Permite al alumno reportar una falla con foto opcional desde su página."""

    MAX_ABIERTOS = 5

    def post(self, request):
        """Crea la falla (máximo 5 abiertas por alumno) y devuelve su página al día."""
        if "mantenimiento" not in encendidos():
            raise NotFound
        from constancias import foto as fotografia
        from mantenimiento.models import Equipo, FotoFalla
        from mantenimiento.models import Solicitud as Falla

        alumno = request.user.alumno
        abiertas = Falla.objects.filter(
            reportada_por_alumno=alumno, estado__in=Falla.ABIERTAS
        ).count()
        if abiertas >= self.MAX_ABIERTOS:
            msg = (
                f"Ya tienes {self.MAX_ABIERTOS} reportes abiertos. "
                "Espera a que se atienda alguno para enviar otro."
            )
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)
        titulo = " ".join(str(request.data.get("titulo", "")).split())[:120]
        lugar = " ".join(str(request.data.get("lugar", "")).split())[:120]
        detalle = str(request.data.get("detalle", "")).strip()[:2000]
        categoria = str(request.data.get("categoria", Falla.Categoria.OTRO)).strip()
        if categoria not in dict(Falla.Categoria.choices):
            categoria = Falla.Categoria.OTRO
        equipo_id = request.data.get("equipo")
        equipo = None
        if equipo_id not in (None, ""):
            if not str(equipo_id).isdecimal():
                return Response(
                    {"equipo": ["Equipo inválido."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            equipo = get_object_or_404(Equipo, pk=int(equipo_id), baja=None)
            lugar = lugar or equipo.lugar
        if not titulo or not lugar:
            return Response(
                {"detail": "Escribe qué falla y en qué salón o taller está."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        foto_bytes = None
        if foto_cruda := request.data.get("foto"):
            try:
                foto_bytes = fotografia.ticket(str(foto_cruda))
            except fotografia.FotoInvalidaError as error:
                return Response(
                    {"foto": [str(error)]}, status=status.HTTP_400_BAD_REQUEST
                )
        falla = Falla.objects.create(
            titulo=titulo,
            lugar=lugar,
            equipo=equipo,
            categoria=categoria,
            detalle=detalle,
            reportada_por_alumno=alumno,
            alumno_nombre=f"{alumno.nombre} ({alumno.matricula})"[:200],
        )
        if foto_bytes:
            FotoFalla.objects.create(solicitud=falla, imagen=foto_bytes)
        return self.datos(request.user)


class PortalInicioView(PortalView):
    """Su página; sin sesión, solo dice cómo puede entrar."""

    permission_classes = [AllowAny]

    def get(self, request):
        """Deja además la cookie que se exige al mandar algo."""
        get_token(request)
        if request.user.is_authenticated:
            return self.datos(request.user)
        return Response({"alumno": None, "correo": settings.CORREO_ACTIVO})


class PortalServiciosView(PortalView):
    """Lo que se le ofrece a quien no es alumno; se ve sin cuenta."""

    permission_classes = [AllowAny]

    def get(self, request):
        """Los de cada perfil, y a dónde ir por ellos."""
        perfiles = (TipoPersona.EXTERNO, TipoPersona.EXALUMNO)
        return Response(
            {
                "servicios": {p: services.servicios_para(p) for p in perfiles},
                "direccion": settings.PIE_DIRECCION.split("|"),
            }
        )


class PortalCodigoView(PortalView):
    """Pide su código por correo."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle, CodigoThrottle]
    throttle_scope = "portal_entrar"

    def post(self, request):
        """Contesta siempre lo mismo: no dice qué matrículas existen."""
        entrada = MatriculaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        acceso.mandar_codigo(entrada.validated_data["matricula"])
        return Response({})


class PortalEntrarView(PortalView):
    """Entra con su contraseña."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle, PorMatriculaThrottle]
    throttle_scope = "portal_entrar"
    serializer_class = EntradaSerializer
    accion = "Entró a su página"
    error = "La matrícula o la contraseña no es correcta."

    def quien(self, datos):
        """Su cuenta, o ``None``."""
        return acceso.cuenta_de(**datos)

    def post(self, request):
        """Con lo que la página necesita, para no pedirlo otra vez."""
        entrada = self.serializer_class(data=request.data)
        entrada.is_valid(raise_exception=True)
        cuenta = self.quien(entrada.validated_data)
        if cuenta is None:
            raise ValidationError({"detail": self.error})
        acceso.iniciar_sesion(request, cuenta)
        get_token(request)
        anotar(cuenta.get_username(), self.accion, request=request)
        return self.datos(cuenta)


class PortalContrasenaView(PortalEntrarView):
    """Con su código, crea su contraseña y entra."""

    serializer_class = ContrasenaSerializer
    accion = "Creó la contraseña de su página"
    error = "El código no es correcto o ya venció. Pide otro."

    def quien(self, datos):
        """Gasta el código."""
        alumno = acceso.usar_codigo(datos["matricula"], datos["codigo"])
        return alumno and acceso.guardar_contrasena(alumno, datos["contrasena"])


class PortalSalirView(PortalView):
    """Cierra su sesión."""

    permission_classes = [AllowAny]

    def post(self, request):
        """Aunque ya hubiera terminado."""
        request.session.flush()
        return Response({})


class PortalPedirView(PortalView):
    """Pide un documento."""

    def post(self, request):
        """Queda para la secretaria: aquí no se emite nada."""
        alumno = request.user.alumno
        entrada = PedirSerializer(data=request.data, context={"alumno": alumno})
        entrada.is_valid(raise_exception=True)
        services.pedir(alumno, **entrada.validated_data)
        return self.datos(request.user)


class PortalFichaView(PortalView):
    """Hace su ficha para pagar lo que debe."""

    def post(self, request):
        """De lo suyo, lo que elija."""
        if "pagos" not in encendidos():
            raise NotFound
        entrada = ElegidosSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        adeudos.hacer_ficha(request.user.alumno, **entrada.validated_data)
        return self.datos(request.user)


class PortalEncuestaView(PortalView):
    """Dice qué materias intrasemestrales o intersemestrales llevaría."""

    def post(self, request):
        """Las de ahora reemplazan a las que hubiera marcado."""
        entrada = ContestarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        encuestas.contestar(request.user.alumno, **entrada.validated_data)
        return self.datos(request.user)


class PortalApuntarseView(PortalView):
    """Se apunta a una de esas materias, o se quita."""

    def post(self, request):
        """Le queda en «Lo que debes», y ahí hace su ficha."""
        entrada = ApuntarseSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        hacer = encuestas.apuntarse if datos.pop("va") else encuestas.ya_no_va
        hacer(request.user.alumno, **datos)
        return self.datos(request.user)


class PortalCuentaView(PortalView):
    """Su estado de cuenta."""

    def get(self, request):
        """En PDF, con lo de hoy."""
        if "pagos" not in encendidos():
            raise NotFound
        return estado_de_cuenta.en_pdf(request.user.alumno)


class PortalDocumentoView(PortalView):
    """Descarga un documento suyo, ya liberado."""

    def get(self, request, codigo):
        """El PDF que se emitió, siempre el mismo."""
        suyos = Documento.objects.filter(alumno=request.user.alumno)
        documento = get_object_or_404(suyos, codigo=codigo)
        if not documento.pdf_disponible:
            msg = "Tu documento todavía no está listo."
            return Response({"detail": msg}, status=status.HTTP_409_CONFLICT)
        quien = request.user.get_username()
        anotar(quien, "Descargó su documento", documento, request=request)
        respuesta = HttpResponse(pdf_de(documento), content_type="application/pdf")
        nombre = documento.archivo_pdf
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta


# --- La secretaria ----------------------------------------------------------
class SolicitudViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Lo que piden los alumnos, de los documentos que cada quien puede emitir."""

    lookup_value_regex = r"\d+"
    serializer_class = SolicitudSerializer

    def get_queryset(self):
        """Lo más antiguo primero, para atenderlo en orden."""
        permisos = permisos_de(self.request.user)
        en_linea = TipoDocumento.objects.filter(para_empleados=False)
        suyos = [t.pk for t in en_linea if permisos.puede_emitir(t)]
        qs = Solicitud.objects.filter(tipo__in=suyos).order_by("creada", "id")
        qs = qs.select_related("alumno", "tipo", "documento", "atendida_por")
        qs = qs.prefetch_related("tipo__campos")
        if self.action != "list":
            return qs
        params = self.request.query_params
        if texto := params.get("q", "").strip()[:60]:
            qs = qs.filter(
                Q(alumno__matricula__icontains=texto)
                | busca_nombre("alumno__nombre", texto)
            )
        por_atender = Q(rechazo="") & (Q(documento=None) | Q(documento__cancelado=True))
        if params.get("estado") == "atendidas":
            return qs.exclude(por_atender).order_by("-atendida")
        return qs.filter(por_atender)

    @action(detail=True, methods=["get"])
    def captura(self, request, pk=None):
        """Para abrir «Nuevo documento» ya lleno."""
        return Response(captura_de(self.get_object()))

    @action(detail=True, methods=["post"])
    def emitir(self, request, pk=None):
        """Hace el documento, igual que en Trámites, y se lo deja al alumno."""
        # Se emite desde aquí, pero sigue siendo de Trámites.
        if "tramites" not in modulos_de(permisos_de(request.user)):
            msg = "Para hacer el documento necesitas entrar a Trámites."
            raise PermissionDenied(msg)
        entrada = EmitirSerializer(data=request.data, context={"request": request})
        entrada.is_valid(raise_exception=True)
        documento = services.emitir(self.get_object(), request.user, entrada.save)
        datos = DocumentoSerializer(documento).data
        return Response(datos, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def rechazar(self, request, pk=None):
        """No se puede hacer, y por qué."""
        entrada = RechazarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        services.rechazar(self.get_object(), request.user, **entrada.validated_data)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=False, methods=["post"])
    def codigos(self, request):
        """En ventanilla, con su credencial en la mano: su código para entrar."""
        entrada = DarCodigoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        alumno = entrada.validated_data["matricula"]
        # «clave» y no «codigo»: ese lo anotaría la bitácora.
        return Response({"nombre": alumno.nombre, "clave": acceso.nuevo_codigo(alumno)})

    @action(detail=False, methods=["get", "post"], url_path="codigos/hojas")
    def hojas(self, request):
        """Los códigos de una carrera, para repartirlos; antes, cuántos faltan.

        Solo de los activos que no han creado su contraseña: a quien ya entra no se le
        da un papel con el que otro se la pueda cambiar.
        """
        activos = Alumno.objects.filter(estado=Alumno.Estado.ACTIVO)
        faltan = Q(cuenta=None)
        if request.method == "GET":
            vigentes = CodigoDeEntrada.objects.filter(vence__gt=timezone.now())
            tiene = Q(pk__in=vigentes.values("alumno"))
            return Response(
                activos.values("carrera")
                .annotate(
                    alumnos=Count("pk"),
                    faltan=Count("pk", filter=faltan),
                    con_codigo=Count("pk", filter=faltan & tiene),
                )
                .order_by("carrera")
            )
        entrada = CarreraSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        carrera = entrada.validated_data["carrera"]
        alumnos = activos.filter(faltan, carrera=carrera)
        alumnos = list(alumnos.order_by("semestre", "nombre"))
        if not alumnos:
            msg = "En esa carrera ya no falta nadie por crear su contraseña."
            raise ValidationError({"carrera": msg})
        hasta = timezone.localdate() + acceso.EN_PAPEL
        pagina = f"{settings.DIRECCION_ALUMNOS}/alumnos"
        # Si la hoja no se puede hacer, siguen sirviendo los códigos de antes.
        with transaction.atomic():
            codigos = acceso.nuevos_codigos(alumnos, fin_de(hasta))
            hoja = hojas_de_codigos(
                carrera,
                list(zip(alumnos, codigos, strict=True)),
                hasta,
                request.build_absolute_uri(pagina),
            )
        quien = request.user.get_username()
        detalle = f"alumnos: {len(alumnos)}"
        anotar(quien, "Sacó las hojas de códigos", carrera, detalle, request)
        respuesta = HttpResponse(hoja, content_type="application/pdf")
        respuesta["Content-Disposition"] = 'inline; filename="codigos.pdf"'
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta
