"""El PDF de la carta descriptiva y la planeación, como el syllabus de PRODEP."""

from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from constancias.pdf import AZUL, LINEA, escape, texto_de
from pagos.ficha import DATO, ETIQUETA, SUBTITULO, TEXTO, TITULO, hoja_membretada

from .models import HoraPlaneada, Planeacion

CHICO = ParagraphStyle("chico", TEXTO, fontSize=8.5, leading=11)
NOMBRE = ParagraphStyle("nombre", CHICO, fontName="Helvetica-Bold", textColor=AZUL)
AL_CENTRO = ParagraphStyle("al_centro", TEXTO, alignment=1)
# Con los nombres que les da PRODEP.
PARTES = (
    ("objetivo", "Definición de los objetivos de aprendizaje"),
    ("tema", "Organización de los temas"),
    ("metodologia", "Metodología de enseñanza"),
    ("evaluacion", "Criterios de evaluación"),
    ("recursos", "Recursos de apoyo, materiales bibliográficos y/o didácticos"),
)


def _parrafo(texto: str) -> Paragraph:
    return Paragraph(escape(texto).replace("\n", "<br/>"), CHICO)


def _tabla(filas: list[tuple[str, str]], titulo: str = "") -> Table:
    contenido = [[Paragraph(escape(n), NOMBRE), _parrafo(t)] for n, t in filas]
    if titulo:
        contenido.insert(0, [Paragraph(escape(titulo), DATO), ""])
    # Lo que no cabe en una hoja sigue en la otra.
    tabla = Table(contenido, colWidths=[4.6 * cm, None], splitInRow=1)
    estilo = [
        ("GRID", (0, 0), (-1, -1), 0.5, LINEA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    if titulo:
        estilo += [("SPAN", (0, 0), (-1, 0)), ("LINEBELOW", (0, 0), (-1, 0), 1.5, AZUL)]
    tabla.setStyle(TableStyle(estilo))
    return tabla


def generar(
    p: Planeacion, horas: list[HoraPlaneada], programas: list[str], *, terminada: bool
) -> bytes:
    """Primero la carta descriptiva y luego cada hora, con el renglón para su firma."""
    m = p.materia
    generales = [
        ("Nombre de la asignatura", f"{m.nombre} ({m.clave})"),
        ("Programa académico", ", ".join(programas)),
        ("Nivel", f"Superior ({m.semestre}.º semestre)"),
        ("Ciclo escolar", texto_de(p.periodo)),
        ("Docente", p.docente.nombre),
        (
            "Horas",
            f"{m.horas} a la semana: {m.horas_teoria} de teoría y "
            f"{m.horas_practica} de práctica",
        ),
    ]
    curso = [
        (PARTES[0][1], p.objetivo),
        (PARTES[2][1], p.metodologia),
        (
            PARTES[3][1],
            "\n".join(f"{c['que']}: {c['porciento']} %" for c in p.evaluacion),
        ),
        (PARTES[4][1], p.recursos),
    ]
    contenido = [
        Paragraph(
            "Carta descriptiva" + ("" if terminada else " (sin terminar)"), TITULO
        ),
        Paragraph("Datos generales del curso", SUBTITULO),
        _tabla(generales),
        Paragraph("El curso", SUBTITULO),
        _tabla(curso),
        PageBreak(),
        Paragraph("Planeación de clase, hora por hora", TITULO),
        Paragraph(f"{escape(m.nombre)}, {texto_de(p.periodo)}", ETIQUETA),
    ]
    for h in horas:
        semana = (h.numero - 1) // m.horas + 1
        contenido += [
            Spacer(1, 0.4 * cm),
            _tabla(
                [(nombre, getattr(h, campo)) for campo, nombre in PARTES],
                f"Hora {h.numero}, semana {semana}",
            ),
        ]
    contenido.append(
        KeepTogether(
            [
                Spacer(1, 2 * cm),
                HRFlowable(width=8 * cm, color=AZUL, thickness=1),
                Paragraph(escape(p.docente.nombre), AL_CENTRO),
                Paragraph("Docente responsable de su elaboración", AL_CENTRO),
            ]
        )
    )
    return hoja_membretada(f"Planeación de {m.nombre}", contenido)
