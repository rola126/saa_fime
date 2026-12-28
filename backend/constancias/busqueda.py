"""Buscador universal, expediente único del alumno (360°) y lista de arranque."""

import re
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import F, Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from acceso.modulos import encendidos, modulos_de

from .gestion import busca_nombre
from .models import (
    Alumno,
    CargaPadron,
    Documento,
    Puesto,
    TipoDocumento,
    normalizar_codigo,
    permisos_de,
)
from .permissions import EsAdministrador

_MODULOS_ALUMNO = (
    "tramites",
    "pagos",
    "solicitudes",
    "laboratorios",
    "atencion",
    "extracurriculares",
    "badges",
    "cursos",
)
_MAX_GRUPO = 5


def _numero_de_folio(texto: str, prefijo: str) -> int | None:
    """Extrae el entero de un folio como ``OC-0001`` o ``M-0012``."""
    coincide = re.fullmatch(rf"{prefijo}-?0*(\d+)", texto.upper().strip())
    return int(coincide[1]) if coincide else None


def _buscar_alumnos(q: str) -> list[dict]:
    alumnos = Alumno.objects.filter(
        Q(matricula__icontains=q) | busca_nombre("nombre", q)
    ).order_by("nombre")[:_MAX_GRUPO]
    return [
        {
            "grupo": "Alumnos",
            "titulo": a.nombre,
            "detalle": " · ".join(filter(None, [a.matricula, a.carrera])),
            "ruta": f"/expediente/{a.matricula}",
        }
        for a in alumnos
    ]


def _buscar_documentos(q: str, usuario, permisos) -> list[dict]:
    codigo = normalizar_codigo(q)
    filtro = (
        Q(folio__icontains=q)
        | Q(alumno__matricula__icontains=q)
        | busca_nombre("alumno__nombre", q)
    )
    if len(codigo) >= 4:  # noqa: PLR2004
        filtro |= Q(codigo__icontains=codigo)
    docs = (
        permisos.filtrar(
            Documento.objects.select_related("tipo", "alumno"),
            usuario,
        )
        .filter(filtro)
        .order_by("-fecha")[:_MAX_GRUPO]
    )
    return [
        {
            "grupo": "Documentos",
            "titulo": f"{d.folio or d.codigo_visible} · {d.nombre_de_tipo}",
            "detalle": d.datos.get("nombre", ""),
            "ruta": f"/documento/{d.folio or d.codigo}",
        }
        for d in docs
    ]


def _buscar_fichas(q: str) -> list[dict]:
    from pagos.models import Ficha

    digitos = re.sub(r"\D", "", q)
    filtro = (
        Q(alumno__matricula__icontains=q)
        | busca_nombre("alumno__nombre", q)
        | busca_nombre("tercero__nombre", q)
    )
    if digitos:
        filtro |= Q(referencia__icontains=digitos)
    fichas = (
        Ficha.objects.select_related("alumno", "tercero")
        .prefetch_related("renglones__concepto", "pagos")
        .filter(filtro)
        .order_by("-creada")[:_MAX_GRUPO]
    )
    return [
        {
            "grupo": "Fichas de pago",
            "titulo": f"Ficha {f.referencia} · ${f.monto}",
            "detalle": f"{f.pagador.nombre} · {f.concepto}",
            "ruta": f"/pagos/{f.id}",
        }
        for f in fichas
    ]


def _buscar_compras(q: str) -> list[dict]:
    from compras.models import Orden
    from pagos.models import Tercero

    filtro = busca_nombre("proveedor__nombre", q)
    if (num := _numero_de_folio(q, "OC")) is not None:
        filtro |= Q(pk=num)
    ordenes = (
        Orden.objects.select_related("proveedor")
        .filter(filtro)
        .order_by("-creada")[:_MAX_GRUPO]
    )
    resultados = [
        {
            "grupo": "Compras",
            "titulo": f"{o.folio} · {o.proveedor.nombre}",
            "detalle": f"Total ${o.total}",
            "ruta": f"/compras/{o.id}",
        }
        for o in ordenes
    ]
    proveedores = Tercero.objects.filter(es_proveedor=True).filter(
        busca_nombre("nombre", q) | Q(rfc__icontains=q)
    )[:3]
    resultados.extend(
        {
            "grupo": "Proveedores",
            "titulo": p.nombre,
            "detalle": p.rfc or "Sin RFC",
            "ruta": "/proveedores",
        }
        for p in proveedores
    )
    return resultados


def _buscar_mantenimiento(q: str, usuario, permisos) -> list[dict]:
    from mantenimiento.models import Equipo, Solicitud

    filtro_f = busca_nombre("titulo", q) | busca_nombre("lugar", q)
    if (num := _numero_de_folio(q, "M")) is not None:
        filtro_f |= Q(pk=num)
    fallas = Solicitud.objects.filter(filtro_f)
    if not permisos.mantenimiento:
        fallas = fallas.filter(reportada_por=usuario)
    resultados = [
        {
            "grupo": "Mantenimiento",
            "titulo": f"{s.folio} · {s.titulo}",
            "detalle": s.lugar,
            "ruta": f"/mantenimiento/{s.id}",
        }
        for s in fallas.order_by("-fecha")[:_MAX_GRUPO]
    ]
    equipos = Equipo.objects.filter(
        busca_nombre("nombre", q) | busca_nombre("lugar", q) | Q(numero__icontains=q)
    ).order_by("lugar", "nombre")[:3]
    resultados.extend(
        {
            "grupo": "Equipo",
            "titulo": e.nombre,
            "detalle": " · ".join(filter(None, [e.lugar, e.numero])),
            "ruta": f"/equipos/{e.id}",
        }
        for e in equipos
    )
    return resultados


def _buscar_atencion(q: str) -> list[dict]:
    from atencion.models import Caso

    filtro = (
        busca_nombre("asunto", q)
        | busca_nombre("alumno__nombre", q)
        | Q(alumno__matricula__icontains=q)
    )
    if (num := _numero_de_folio(q, "AT")) is not None:
        filtro |= Q(pk=num)
    casos = (
        Caso.objects.select_related("alumno")
        .filter(filtro)
        .order_by("-creado")[:_MAX_GRUPO]
    )
    return [
        {
            "grupo": "Atención",
            "titulo": f"{c.folio} · {c.asunto}",
            "detalle": f"{c.alumno.nombre} · {c.get_estado_display()}",
            "ruta": f"/atencion?caso={c.id}",
        }
        for c in casos
    ]


def _buscar_extracurriculares(q: str) -> list[dict]:
    from extracurriculares.models import ActividadAE

    filtro = busca_nombre("nombre", q) | busca_nombre("area__nombre", q)
    actividades = (
        ActividadAE.objects.sin_programa()
        .select_related("area")
        .filter(filtro)
        .order_by("-fecha_inicio", "-id")[:_MAX_GRUPO]
    )
    return [
        {
            "grupo": "Extracurriculares",
            "titulo": a.nombre,
            "detalle": f"{a.area.nombre} · {a.periodo}",
            "ruta": f"/extracurriculares?actividad={a.id}",
        }
        for a in actividades
    ]


def _buscar_oficios(q: str, usuario) -> list[dict]:
    from oficios.models import Oficio
    from oficios.services import minutas_de

    oficios = (
        Oficio.objects.sin_acuse()
        .filter(
            Q(folio__icontains=q)
            | Q(folio_externo__icontains=q)
            | busca_nombre("asunto", q)
            | busca_nombre("destinatario", q)
        )
        .order_by("-fecha", "-id")[:_MAX_GRUPO]
    )
    resultados = [
        {
            "grupo": "Oficios",
            "titulo": f"{o.folio or 'Borrador'} · {o.asunto}",
            "detalle": f"{o.destinatario} · {o.get_estado_display()}",
            "ruta": f"/oficios?oficio={o.id}",
        }
        for o in oficios
    ]
    minutas = (
        minutas_de(usuario)
        .filter(Q(folio__icontains=q) | busca_nombre("titulo", q))
        .order_by("-fecha", "-id")[:3]
    )
    resultados.extend(
        {
            "grupo": "Minutas",
            "titulo": f"{m.folio} · {m.titulo}",
            "detalle": f"{m.get_tipo_display()} · {m.get_estado_display()}",
            "ruta": f"/minutas?minuta={m.id}",
        }
        for m in minutas
    )
    return resultados


def _buscar_reservas(q: str) -> list[dict]:
    from reservas.models import Reserva

    filtro = (
        busca_nombre("motivo", q)
        | busca_nombre("recurso__nombre", q)
        | busca_nombre("solicitante_nombre", q)
        | busca_nombre("area", q)
    )
    if (num := _numero_de_folio(q, "RES")) is not None:
        filtro |= Q(pk=num)
    reservas = (
        Reserva.objects.select_related("recurso", "solicitante")
        .filter(filtro)
        .order_by("-fecha", "-hora_inicio", "-id")[:_MAX_GRUPO]
    )
    return [
        {
            "grupo": "Reservas",
            "titulo": f"{r.folio} · {r.recurso.nombre}",
            "detalle": f"{r.fecha} · {r.motivo} · {r.get_estado_display()}",
            "ruta": f"/reservas?reserva={r.id}",
        }
        for r in reservas
    ]


def _buscar_contabilidad(q: str) -> list[dict]:
    from contabilidad.models import GastoDirecto

    filtro = (
        busca_nombre("descripcion", q)
        | busca_nombre("beneficiario", q)
        | Q(folio_fiscal__icontains=q)
        | Q(folio_factura__icontains=q)
        | busca_nombre("rubro__nombre", q)
    )
    if (num := _numero_de_folio(q, "GD")) is not None:
        filtro |= Q(pk=num)
    gastos = (
        GastoDirecto.objects.sin_comprobante()
        .select_related("rubro")
        .filter(filtro)
        .order_by("-fecha", "-id")[:_MAX_GRUPO]
    )
    return [
        {
            "grupo": "Contabilidad",
            "titulo": f"{g.folio} · {g.descripcion}",
            "detalle": (
                f"${g.monto:.2f} · {g.beneficiario} · {g.get_estado_display()}"
            ),
            "ruta": f"/gastos-contables?gasto={g.id}",
        }
        for g in gastos
    ]


def _buscar_badges(q: str) -> list[dict]:
    from badges.models import Credencial

    limpio = normalizar_codigo(q)
    filtro = (
        busca_nombre("receptor_nombre", q)
        | busca_nombre("insignia__nombre", q)
        | Q(alumno__matricula__icontains=q)
        | Q(empleado__expediente__icontains=q)
        | Q(codigo__icontains=limpio if limpio else q)
    )
    if (num := _numero_de_folio(q, "BG")) is not None:
        filtro |= Q(pk=num)
    creds = (
        Credencial.objects.select_related("insignia")
        .defer("insignia__imagen_png", "credencial_json", "jwt_firmado")
        .filter(filtro)
        .order_by("-emitida_en", "-id")[:_MAX_GRUPO]
    )
    return [
        {
            "grupo": "Badges",
            "titulo": f"{c.folio} · {c.insignia.nombre}",
            "detalle": f"{c.receptor_nombre} · {c.estado.capitalize()}",
            "ruta": f"/badges?credencial={c.id}",
        }
        for c in creds
    ]


def _buscar_cursos(q: str) -> list[dict]:
    from cursos.models import Curso, InscripcionCurso

    limpio = normalizar_codigo(q)
    filtro_ins = (
        busca_nombre("curso__titulo", q)
        | busca_nombre("alumno__nombre", q)
        | busca_nombre("cuenta_externa__nombre", q)
        | Q(alumno__matricula__icontains=q)
        | Q(codigo__icontains=limpio if limpio else q)
    )
    if (num := _numero_de_folio(q, "CUR")) is not None:
        filtro_ins |= Q(pk=num)
    inscripciones = (
        InscripcionCurso.objects.select_related("curso", "alumno", "cuenta_externa")
        .filter(filtro_ins)
        .order_by("-inscrita_en", "-id")[:_MAX_GRUPO]
    )
    resultados = [
        {
            "grupo": "Cursos",
            "titulo": f"{i.folio} · {i.curso.titulo}",
            "detalle": f"{i.participante_nombre} · {i.get_estado_display()}",
            "ruta": f"/inscripciones-cursos?inscripcion={i.id}",
        }
        for i in inscripciones
    ]
    cursos = Curso.objects.filter(
        busca_nombre("titulo", q) | Q(clave__icontains=q)
    ).order_by("-publicado", "titulo")[:3]
    resultados.extend(
        {
            "grupo": "Cursos",
            "titulo": c.titulo,
            "detalle": f"{c.get_tipo_display()} · {c.get_modalidad_display()}",
            "ruta": f"/gestion-cursos?curso={c.id}",
        }
        for c in cursos
    )
    return resultados


class BuscarView(APIView):
    """Buscador universal: solo consulta módulos encendidos y permitidos."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Devuelve coincidencias agrupadas por tipo para ``q`` (>= 2 caracteres)."""
        q = request.query_params.get("q", "").strip()[:80]
        if len(q) < 2:  # noqa: PLR2004
            return Response({"resultados": []})
        permisos = permisos_de(request.user)
        activos = set(modulos_de(permisos))
        if not activos and not request.user.is_staff:
            return Response({"resultados": []})

        resultados: list[dict] = []
        if request.user.is_staff or activos.intersection(_MODULOS_ALUMNO):
            resultados.extend(_buscar_alumnos(q))
        if "tramites" in activos:
            resultados.extend(_buscar_documentos(q, request.user, permisos))
        if "pagos" in activos:
            resultados.extend(_buscar_fichas(q))
        if "compras" in activos and (
            request.user.is_staff
            or permisos.maneja_compras
            or permisos.autoriza_compras
        ):
            resultados.extend(_buscar_compras(q))
        if "mantenimiento" in activos:
            resultados.extend(_buscar_mantenimiento(q, request.user, permisos))
        if "atencion" in activos:
            resultados.extend(_buscar_atencion(q))
        if "extracurriculares" in activos:
            resultados.extend(_buscar_extracurriculares(q))
        if "oficios" in activos:
            resultados.extend(_buscar_oficios(q, request.user))
        if "reservas" in activos:
            resultados.extend(_buscar_reservas(q))
        if "contabilidad" in activos:
            resultados.extend(_buscar_contabilidad(q))
        if "badges" in activos:
            resultados.extend(_buscar_badges(q))
        if "cursos" in activos:
            resultados.extend(_buscar_cursos(q))
        return Response({"resultados": resultados})


class ExpedienteAlumnoView(APIView):
    """Vista 360° de un alumno con información solo de módulos permitidos."""

    permission_classes = [IsAuthenticated]

    def get(self, request, matricula: str):
        """Reúne datos del padrón, adeudos, pagos, documentos y solicitudes."""
        permisos = permisos_de(request.user)
        activos = set(modulos_de(permisos))
        if not request.user.is_staff and not activos.intersection(_MODULOS_ALUMNO):
            raise PermissionDenied(
                "No tienes permiso para ver el expediente de alumnos."
            )
        alumno = get_object_or_404(Alumno, matricula=matricula.strip())
        respuesta: dict = {
            "alumno": {
                "matricula": alumno.matricula,
                "nombre": alumno.nombre,
                "carrera": alumno.carrera,
                "plan": alumno.plan,
                "semestre": alumno.semestre,
                "estado": alumno.estado,
                "situacion": alumno.situacion,
                "correo": alumno.correo,
            }
        }
        if "pagos" in activos:
            respuesta["pagos"] = self._pagos(alumno)
        if "tramites" in activos:
            respuesta["documentos"] = self._documentos(alumno, request.user, permisos)
        if "solicitudes" in activos:
            respuesta["solicitudes"] = self._solicitudes(alumno)
        if "laboratorios" in activos:
            respuesta["prestamos"] = self._prestamos(alumno)
        if "atencion" in activos:
            respuesta["atencion"] = self._atencion(alumno)
        if "extracurriculares" in activos:
            respuesta["extracurriculares"] = self._extracurriculares(alumno)
        if "badges" in activos:
            respuesta["badges"] = self._badges(alumno)
        if "cursos" in activos:
            respuesta["cursos"] = self._cursos(alumno)
        return Response(respuesta)

    @staticmethod
    def _pagos(alumno: Alumno) -> dict:
        from pagos.models import Adeudo, Ficha, Pago

        por_cobrar = list(
            Adeudo.objects.por_cobrar()
            .filter(alumno=alumno)
            .select_related("concepto")
            .prefetch_related("renglones__ficha__pagos")
        )
        total_debe = sum((a.saldo for a in por_cobrar), Decimal(0))
        pagos_qs = Pago.objects.filter(ficha__alumno=alumno, anulado=None)
        totales = pagos_qs.aggregate(
            validado=Sum("monto", default=Decimal(0)),
            conciliado=Sum(
                "monto", filter=Q(deposito__isnull=False), default=Decimal(0)
            ),
        )
        ultimos = (
            pagos_qs.select_related("ficha", "recibo", "deposito")
            .prefetch_related("ficha__renglones__concepto")
            .defer("recibo__pdf")
            .order_by("-fecha", "-id")[:20]
        )
        fichas = (
            Ficha.objects.filter(alumno=alumno)
            .prefetch_related("renglones__concepto", "pagos")
            .order_by("-creada")[:20]
        )
        activas = [f for f in fichas if f.situacion in ("por_pagar", "por_rastrear")]
        return {
            "total_debe": f"{total_debe:.2f}",
            "revisado": hasattr(alumno, "cuenta_revisada"),
            "pendientes": [
                {
                    "id": a.id,
                    "concepto": a.concepto.nombre,
                    "de": a.de,
                    "saldo": f"{a.saldo:.2f}",
                    "limite": a.limite,
                    "situacion": a.situacion,
                }
                for a in por_cobrar
            ],
            "total_pagado": f"{totales['validado']:.2f}",
            "conciliado": f"{totales['conciliado']:.2f}",
            "ultimos_pagos": [
                {
                    "ficha": p.ficha_id,
                    "referencia": p.ficha.referencia,
                    "concepto": p.ficha.concepto,
                    "fecha": p.fecha,
                    "monto": f"{p.monto:.2f}",
                    "conciliado": hasattr(p, "deposito"),
                    "recibo": p.recibo.folio if hasattr(p, "recibo") else "",
                }
                for p in ultimos
            ],
            "fichas_activas": [
                {
                    "id": f.id,
                    "referencia": f.referencia,
                    "concepto": f.concepto,
                    "monto": f"{f.monto:.2f}",
                    "situacion": f.situacion,
                    "vence": f.vence,
                }
                for f in activas
            ],
        }

    @staticmethod
    def _documentos(alumno: Alumno, usuario, permisos) -> list[dict]:
        docs = permisos.filtrar(
            Documento.objects.filter(alumno=alumno).select_related("tipo"),
            usuario,
        ).order_by("-fecha")[:30]
        return [
            {
                "folio": d.folio,
                "codigo": d.codigo,
                "tipo": d.nombre_de_tipo,
                "fecha": d.fecha,
                "estado_pago": d.estado_pago,
                "cancelado": d.cancelado,
            }
            for d in docs
        ]

    @staticmethod
    def _solicitudes(alumno: Alumno) -> list[dict]:
        from solicitudes.models import Solicitud

        qs = (
            Solicitud.objects.filter(alumno=alumno)
            .select_related("tipo", "documento__ficha")
            .order_by("-creada")[:20]
        )
        return [
            {
                "id": s.id,
                "tipo": s.tipo.nombre,
                "creada": s.creada,
                "situacion": s.situacion,
                "rechazo": s.rechazo,
            }
            for s in qs
        ]

    @staticmethod
    def _prestamos(alumno: Alumno) -> list[dict]:
        from laboratorios.models import Prestamo

        qs = (
            Prestamo.objects.filter(alumno=alumno)
            .select_related("material")
            # Primero lo que falta devolver.
            .order_by(F("fecha_devolucion").desc(nulls_first=True))[:20]
        )
        return [
            {
                "id": p.id,
                "material": p.material.nombre,
                "taller": p.material.taller,
                "cantidad": p.cantidad,
                "fecha_prestamo": p.fecha_prestamo,
                "fecha_limite": p.fecha_limite,
                "estado": p.estado,
            }
            for p in qs
        ]

    @staticmethod
    def _atencion(alumno: Alumno) -> list[dict]:
        from atencion.models import Caso

        qs = Caso.objects.filter(alumno=alumno).order_by("-creado")[:20]
        return [
            {
                "id": c.id,
                "folio": c.folio,
                "tipo": c.tipo,
                "categoria": c.categoria,
                "asunto": c.asunto,
                "estado": c.estado,
                "creado": c.creado,
            }
            for c in qs
        ]

    @staticmethod
    def _extracurriculares(alumno: Alumno) -> dict:
        from extracurriculares.models import InscripcionAE
        from extracurriculares.services import progreso_alumno

        progreso = progreso_alumno(alumno)
        inscripciones = (
            InscripcionAE.objects.filter(alumno=alumno)
            .select_related("actividad", "actividad__area")
            .prefetch_related("asistencias")
            .order_by("-inscrita_en", "-id")[:20]
        )
        return {
            "progreso": progreso,
            "inscripciones": [
                {
                    "id": i.id,
                    "actividad_id": i.actividad_id,
                    "actividad_nombre": i.actividad.nombre,
                    "area_nombre": i.actividad.area.nombre,
                    "periodo": i.actividad.periodo,
                    "estado": i.estado,
                    "horas_acreditadas": round(
                        sum(
                            (
                                float(a.horas_acreditadas)
                                for a in i.asistencias.all()
                                if a.asistio
                            ),
                            0.0,
                        ),
                        2,
                    ),
                }
                for i in inscripciones
            ],
        }

    @staticmethod
    def _badges(alumno: Alumno) -> list[dict]:
        from badges.models import Credencial

        qs = (
            Credencial.objects.filter(alumno=alumno)
            .select_related("insignia")
            .defer("insignia__imagen_png", "credencial_json", "jwt_firmado")
            .order_by("-emitida_en", "-id")[:20]
        )
        return [
            {
                "id": c.id,
                "folio": c.folio,
                "codigo": c.codigo,
                "codigo_formateado": c.codigo_formateado,
                "insignia_nombre": c.insignia.nombre,
                "insignia_tipo_texto": c.insignia.get_tipo_display(),
                "estado": c.estado,
                "emitida_en": c.emitida_en,
                "vence_en": c.vence_en,
            }
            for c in qs
        ]

    @staticmethod
    def _cursos(alumno: Alumno) -> list[dict]:
        from cursos.models import InscripcionCurso
        from cursos.services import calcular_progreso, sincronizar_pago

        qs = (
            InscripcionCurso.objects.filter(alumno=alumno)
            .select_related("curso", "curso__concepto", "ficha", "credencial_badge")
            .prefetch_related("ficha__pagos")
            .order_by("-inscrita_en", "-id")[:20]
        )
        salida = []
        for ins in qs:
            sincronizar_pago(ins)
            prog = calcular_progreso(ins)
            salida.append(
                {
                    "id": ins.id,
                    "folio": ins.folio,
                    "curso_titulo": ins.curso.titulo,
                    "curso_tipo_texto": ins.curso.get_tipo_display(),
                    "estado": ins.estado,
                    "estado_texto": ins.get_estado_display(),
                    "porcentaje": prog["porcentaje_lecciones"],
                    "calificacion_final": (
                        float(ins.calificacion_final)
                        if ins.calificacion_final is not None
                        else None
                    ),
                    "codigo_constancia": (
                        ins.codigo
                        if ins.estado == InscripcionCurso.EstadoInscripcion.COMPLETADA
                        else None
                    ),
                    "badge_codigo": (
                        ins.credencial_badge.codigo if ins.credencial_badge_id else None
                    ),
                }
            )
        return salida


class ArranqueView(APIView):
    """Lista de verificación interactiva para dejar listo un ciclo escolar."""

    permission_classes = [EsAdministrador]

    def get(self, request):
        """Evalúa los pasos iniciales de puesta en marcha."""
        from pagos.ficha import cuenta_de_banco
        from pagos.models import Concepto
        from privacidad.models import Aviso

        activos = encendidos()
        pasos = [
            {
                "clave": "modulos",
                "texto": "Enciende Pagos y Solicitudes en línea.",
                "donde": "Módulos",
                "ruta": "/administracion/modulos",
                "hecho": "pagos" in activos and "solicitudes" in activos,
            },
            {
                "clave": "usuarios",
                "texto": (
                    "Crea las cuentas de tu personal y dale a cada quien su grupo."
                ),
                "donde": "Usuarios",
                "ruta": "/administracion/usuarios",
                "hecho": get_user_model()
                .objects.filter(is_staff=False, is_active=True)
                .exists(),
            },
            {
                "clave": "padron",
                "texto": "Sube el padrón más reciente.",
                "donde": "Alumnos",
                "ruta": "/administracion/alumnos",
                "hecho": CargaPadron.objects.exists(),
            },
            {
                "clave": "cuenta",
                "texto": "Escribe la cuenta de banco donde pagan los alumnos.",
                "donde": "Cuenta de banco",
                "ruta": "/administracion/cuenta-de-banco",
                "hecho": cuenta_de_banco() is not None,
            },
            {
                "clave": "cuota",
                "texto": (
                    "Pon los precios y marca la cuota interna como "
                    "«Todos la pagan cada ciclo»."
                ),
                "donde": "Conceptos y precios",
                "ruta": "/administracion/conceptos",
                "hecho": Concepto.objects.filter(
                    cada_ciclo=True, activo=True, precio__gt=0
                ).exists(),
            },
            {
                "clave": "plazo",
                "texto": (
                    "Pon los días para pagar la cuota y carga lo que deben de antes."
                ),
                "donde": "Adeudos",
                "ruta": "/adeudos",
                "hecho": Concepto.objects.filter(
                    cada_ciclo=True, activo=True, dias_para_pagar__isnull=False
                ).exists(),
            },
            {
                "clave": "tipos",
                "texto": (
                    "Revisa los textos, enciende los documentos y los que se piden "
                    "en línea."
                ),
                "donde": "Tipos de documento",
                "ruta": "/administracion/tipos",
                "hecho": TipoDocumento.objects.filter(
                    activo=True, en_linea=True
                ).exists(),
            },
            {
                "clave": "privacidad",
                "texto": "Publica el aviso de privacidad, ya revisado.",
                "donde": "Datos personales",
                "ruta": "/datos-personales",
                "hecho": Aviso.objects.exists(),
            },
            {
                "clave": "puestos",
                "texto": "Escribe quién firma.",
                "donde": "Puestos y firmas",
                "ruta": "/administracion/puestos",
                "hecho": Puesto.objects.filter(es_director=True)
                .exclude(nombre="")
                .exists(),
            },
        ]
        return Response(
            {
                "completados": sum(1 for p in pasos if p["hecho"]),
                "total": len(pasos),
                "pasos": pasos,
            }
        )
