"""El estado de cuenta de un alumno en PDF: lo que debe y lo que ha pagado."""

from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer

from constancias.models import Alumno
from constancias.pdf import escape, fecha_larga

from .ficha import (
    DERECHA,
    ETIQUETA,
    ETIQUETA_DERECHA,
    GRANDE,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)
from .models import Adeudo, CuentaRevisada, Pago


def _dinero(monto) -> Paragraph:
    return Paragraph(f"${monto:,.2f}", DERECHA)


def _que_debe(adeudo: Adeudo) -> Paragraph:
    """Qué es y, si ya avisó que lo pagó, que falta revisarlo."""
    ficha = adeudo.ficha
    revision = ficha and ficha.situacion == "por_rastrear"
    nota = "<br/>Su pago está en revisión." if revision else ""
    return Paragraph(escape(str(adeudo)) + nota, TEXTO)


def _lo_que_debe(debe: list[Adeudo]):
    titulos = [
        Paragraph("Concepto", ETIQUETA),
        *(Paragraph(t, ETIQUETA_DERECHA) for t in ("Monto", "Ya pagó", "Falta")),
    ]
    filas = [
        [_que_debe(a), *map(_dinero, (a.monto, a.monto - a.saldo, a.saldo))]
        for a in debe
    ]
    return tabla_de_renglones([titulos, *filas], [None, *[2.7 * cm] * 3])


def _lo_que_ha_pagado(pagos: list[Pago]):
    titulos = [
        *(Paragraph(t, ETIQUETA) for t in ("Fecha", "Concepto", "Folio o clave")),
        Paragraph("Monto", ETIQUETA_DERECHA),
    ]
    filas = [
        [
            Paragraph(f"{p.fecha:%d/%m/%Y}", TEXTO),
            Paragraph(escape(p.ficha.concepto), TEXTO),
            Paragraph(escape(p.clave), TEXTO),
            _dinero(p.monto),
        ]
        for p in pagos
    ]
    return tabla_de_renglones([titulos, *filas], [2.4 * cm, None, 4.4 * cm, 2.7 * cm])


def generar_estado(alumno: Alumno) -> bytes:
    """Con lo cargado y lo validado hasta hoy."""
    debe = list(
        Adeudo.objects.por_cobrar()
        .filter(alumno=alumno)
        .select_related("concepto")
        .prefetch_related("renglones__ficha__pagos")
    )
    pagos = list(
        Pago.objects.filter(ficha__alumno=alumno, anulado=None)
        .select_related("ficha")
        .prefetch_related("ficha__renglones__concepto")
        .order_by("-fecha", "-id")
    )
    if debe:
        resumen = f"Debe ${sum(a.saldo for a in debe):,.2f}"
    elif CuentaRevisada.objects.filter(alumno=alumno).exists():
        resumen = "No debe nada"
    else:
        resumen = "Sin adeudos cargados; falta revisar los ciclos anteriores"
    pagado = sum(p.monto for p in pagos)
    return hoja_membretada(
        f"Estado de cuenta {alumno.matricula}",
        [
            Paragraph("Estado de cuenta", TITULO),
            Paragraph(fecha_larga(timezone.localdate()), ETIQUETA),
            Paragraph(escape(alumno.nombre), SUBTITULO),
            Paragraph(
                escape(". ".join(filter(None, [alumno.matricula, alumno.carrera]))),
                TEXTO,
            ),
            Spacer(1, 12),
            Paragraph(resumen, GRANDE),
            *([Spacer(1, 6), _lo_que_debe(debe)] if debe else []),
            Paragraph("Lo que ha pagado", SUBTITULO),
            *(
                [
                    _lo_que_ha_pagado(pagos),
                    Spacer(1, 6),
                    Paragraph(f"<b>Total: ${pagado:,.2f}</b>", DERECHA),
                ]
                if pagos
                else [Paragraph("Todavía no tiene pagos validados.", TEXTO)]
            ),
            Spacer(1, 18),
            Paragraph(
                "Es informativo: no es el recibo oficial ni una constancia de no "
                "adeudo.",
                ETIQUETA,
            ),
        ],
    )


def en_pdf(alumno: Alumno) -> HttpResponse:
    """Para abrirlo o descargarlo; no se guarda, sale con lo de hoy."""
    respuesta = HttpResponse(generar_estado(alumno), content_type="application/pdf")
    nombre = f"estado-de-cuenta-{alumno.matricula}.pdf"
    respuesta["Content-Disposition"] = f'inline; filename="{nombre}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta
