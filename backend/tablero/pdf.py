"""Informe ejecutivo en PDF para Dirección."""

from datetime import date

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer

from constancias.pdf import escape, rango_de_fechas
from pagos.ficha import (
    DERECHA,
    ETIQUETA,
    ETIQUETA_DERECHA,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)


def _tabla(filas_datos: list[tuple[str, str, str]]) -> list:
    filas = [
        [
            Paragraph("Indicador", ETIQUETA),
            Paragraph("Periodo", ETIQUETA_DERECHA),
            Paragraph("Referencia / previo", ETIQUETA_DERECHA),
        ]
    ]
    for nombre, actual, ref in filas_datos:
        filas.append(
            [
                Paragraph(escape(nombre), TEXTO),
                Paragraph(escape(actual), DERECHA),
                Paragraph(escape(ref), DERECHA),
            ]
        )
    return [tabla_de_renglones(filas, [None, 3.8 * cm, 4.4 * cm]), Spacer(1, 8)]


def _periodo(desde: str, hasta: str) -> str:
    return rango_de_fechas(date.fromisoformat(desde), date.fromisoformat(hasta))


def _dias(valor) -> str:
    return f"{valor} días" if valor is not None else "—"


def generar_informe(datos: dict) -> bytes:
    """Construye el PDF ejecutivo con tablas comparativas de módulos encendidos."""
    contenido = [
        Paragraph("Informe ejecutivo — Sistema FIME", TITULO),
        Paragraph(
            f"Periodo: <b>{_periodo(datos['desde'], datos['hasta'])}</b>. Se compara "
            f"con: {_periodo(datos['anterior_desde'], datos['anterior_hasta'])}.",
            ETIQUETA,
        ),
        Spacer(1, 10),
    ]
    sec = datos["secciones"]
    if t := sec.get("tramites"):
        contenido.append(Paragraph("Trámites y constancias", SUBTITULO))
        contenido += _tabla(
            [
                (
                    "Documentos emitidos",
                    str(t["emitidos"]),
                    str(t["emitidos_anterior"]),
                ),
                ("Pendientes de pago (hoy)", str(t["pendientes_pago"]), "—"),
                (
                    "Solicitudes en línea atendidas",
                    str(t["solicitudes_atendidas"]),
                    "—",
                ),
                (
                    "Tiempo promedio de atención",
                    _dias(t["dias_promedio_solicitud"]),
                    "—",
                ),
            ]
        )
    if p := sec.get("pagos"):
        contenido.append(Paragraph("Pagos y adeudos", SUBTITULO))
        contenido += _tabla(
            [
                (
                    "Cobrado (validado)",
                    f"${p['cobrado_validado']}",
                    f"${p['cobrado_anterior']}",
                ),
                ("Conciliado con el banco", f"${p['conciliado']}", "—"),
                (
                    "Adeudos pendientes (hoy)",
                    f"${p['adeudos_pendientes_monto']}",
                    f"{p['alumnos_con_adeudo']} alumno(s)",
                ),
            ]
        )
    if m := sec.get("mantenimiento"):
        contenido.append(Paragraph("Mantenimiento y talleres", SUBTITULO))
        tpm = (
            f"{m['cumplimiento_tpm_pct']}%"
            if m["cumplimiento_tpm_pct"] is not None
            else "—"
        )
        contenido += _tabla(
            [
                (
                    "Fallas / limpiezas reportadas",
                    str(m["reportadas"]),
                    str(m["reportadas_anterior"]),
                ),
                ("Terminadas en el periodo", str(m["terminadas"]), "—"),
                (
                    "Tiempo promedio de solución",
                    _dias(m["dias_promedio_resolucion"]),
                    "—",
                ),
                ("Inversión registrada en fallas", f"${m['gastado_periodo']}", "—"),
                ("Cumplimiento rutinas TPM (30 días)", tpm, "—"),
            ]
        )
        if m["por_taller"]:
            filas = [
                [
                    Paragraph("Taller / lugar", ETIQUETA),
                    Paragraph("Reportes", ETIQUETA_DERECHA),
                    Paragraph("Inversión", ETIQUETA_DERECHA),
                ]
            ]
            for item in m["por_taller"]:
                filas.append(
                    [
                        Paragraph(escape(item["lugar"]), TEXTO),
                        Paragraph(str(item["fallas"]), DERECHA),
                        Paragraph(f"${item['gastado']}", DERECHA),
                    ]
                )
            contenido += [
                tabla_de_renglones(filas, [None, 2.8 * cm, 3.6 * cm]),
                Spacer(1, 8),
            ]
    if c := sec.get("compras"):
        contenido.append(Paragraph("Compras", SUBTITULO))
        contenido += _tabla(
            [
                ("Órdenes autorizadas", str(c["ordenes_autorizadas"]), "—"),
                ("Ejercido (pagos)", f"${c['ejercido']}", f"${c['ejercido_anterior']}"),
            ]
        )
    if lab := sec.get("laboratorios"):
        contenido.append(Paragraph("Laboratorios y talleres", SUBTITULO))
        contenido += _tabla(
            [
                ("Préstamos del periodo", str(lab["prestamos_periodo"]), "—"),
                (
                    "En préstamo / vencidos (hoy)",
                    str(lab["en_prestamo"]),
                    f"{lab['vencidos']} vencido(s)",
                ),
                ("Incidencias abiertas", str(lab["incidencias"]), "—"),
            ]
        )
    if at := sec.get("atencion"):
        contenido.append(Paragraph("Atención a alumnos", SUBTITULO))
        contenido += _tabla(
            [
                ("Casos recibidos", str(at["recibidos"]), "—"),
                ("Atendidos / cerrados", str(at["atendidos"]), "—"),
                ("Abiertos (hoy)", str(at["abiertos"]), "—"),
                (
                    "Tiempo promedio de primera respuesta",
                    _dias(at["dias_promedio_respuesta"]),
                    "—",
                ),
            ]
        )
    if cap := sec.get("capacitacion"):
        contenido.append(Paragraph("Capacitación docente y personal", SUBTITULO))
        contenido += _tabla(
            [
                ("Registros en el periodo", str(cap["registros_periodo"]), "—"),
                ("Horas registradas", str(cap["horas_periodo"]), "—"),
                (
                    "Constancias vencidas / por vencer",
                    str(cap["vencidas"]),
                    f"{cap['por_vencer']} por vencer",
                ),
            ]
        )
    if ae := sec.get("extracurriculares"):
        contenido.append(Paragraph("Actividades extracurriculares", SUBTITULO))
        contenido += _tabla(
            [
                (
                    "Actividades aprobadas / pendientes",
                    str(ae["actividades_aprobadas"]),
                    f"{ae['actividades_pendientes']} pendiente(s)",
                ),
                ("Inscripciones en el periodo", str(ae["inscripciones_periodo"]), "—"),
                ("Horas acreditadas", f"{ae['horas_periodo']} h", "—"),
                (
                    "Liberaciones AE",
                    str(ae["liberaciones_periodo"]),
                    str(ae["liberaciones_anterior"]),
                ),
            ]
        )
    if of := sec.get("oficios"):
        contenido.append(Paragraph("Oficios y minutas", SUBTITULO))
        contenido += _tabla(
            [
                ("Oficios en el periodo", str(of["oficios_periodo"]), "—"),
                ("Minutas levantadas", str(of["minutas_periodo"]), "—"),
                (
                    "Acuerdos abiertos / vencidos",
                    str(of["acuerdos_abiertos"]),
                    f"{of['acuerdos_vencidos']} vencido(s)",
                ),
            ]
        )
    if res := sec.get("reservas"):
        contenido.append(Paragraph("Reservas de espacios y recursos", SUBTITULO))
        contenido += _tabla(
            [
                ("Reservas en el periodo", str(res["reservas_periodo"]), "—"),
                ("Pendientes de autorizar (hoy)", str(res["pendientes"]), "—"),
                (
                    "En uso / retrasadas (hoy)",
                    str(res["en_uso"]),
                    f"{res['retrasadas']} retrasada(s)",
                ),
            ]
        )
    if ct := sec.get("contabilidad"):
        contenido.append(Paragraph("Contabilidad de la FIME", SUBTITULO))
        contenido += _tabla(
            [
                ("Ingresos del periodo", f"${ct['ingresos_periodo']}", "—"),
                ("Egresos del periodo", f"${ct['egresos_periodo']}", "—"),
                ("Resultado neto", f"${ct['resultado_neto']}", "—"),
                (
                    "Gastos por autorizar / sin clasificar",
                    str(ct["gastos_por_autorizar"]),
                    f"{ct['sin_clasificar']} sin clasificar",
                ),
            ]
        )
    if bg := sec.get("badges"):
        contenido.append(Paragraph("Badges (Open Badges 3.0)", SUBTITULO))
        contenido += _tabla(
            [
                ("Insignias activas en catálogo", str(bg["insignias_activas"]), "—"),
                (
                    "Emitidas en el periodo",
                    str(bg["emitidas_periodo"]),
                    str(bg["emitidas_anterior"]),
                ),
                ("Vigentes totales (hoy)", str(bg["vigentes_total"]), "—"),
                ("Revocadas en el periodo", str(bg["revocadas_periodo"]), "—"),
            ]
        )
    if cur := sec.get("cursos"):
        contenido.append(Paragraph("Cursos y diplomados (LMS)", SUBTITULO))
        contenido += _tabla(
            [
                ("Cursos publicados", str(cur["cursos_publicados"]), "—"),
                (
                    "Inscripciones en el periodo",
                    str(cur["inscripciones_periodo"]),
                    str(cur["inscripciones_anterior"]),
                ),
                ("Completados en el periodo", str(cur["completadas_periodo"]), "—"),
                (
                    "Entregas por revisar (hoy)",
                    str(cur["entregas_por_revisar"]),
                    "—",
                ),
            ]
        )
    if not sec:
        contenido.append(
            Paragraph("No hay módulos operativos encendidos en este momento.", TEXTO)
        )
    return hoja_membretada("Informe ejecutivo FIME", contenido)
