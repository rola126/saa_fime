"""Las hojas con el código de cada alumno, para recortarlas y repartirlas."""

from datetime import date

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph

from constancias.models import Alumno
from constancias.pdf import escape, fecha_larga
from pagos.ficha import DATO, ETIQUETA, GRANDE, qr_de
from pagos.papelitos import CHICO, hojas, papelito


def hojas_de_codigos(
    carrera: str, dados: list[tuple[Alumno, str]], hasta: date, pagina: str
) -> bytes:
    """El PDF, con cada semestre en su propia hoja; ``dados`` ya viene en ese orden."""
    qr = qr_de(pagina, 2.6 * cm)
    instrucciones = (
        f"Escanea el cuadro o entra a <b>{escape(pagina.split('://')[-1])}</b> y elige "
        "«Es mi primera vez, o la olvidé». El código sirve una sola vez, hasta el "
        f"{fecha_larga(hasta)}. No lo prestes: con él se entra a tu cuenta."
    )
    dados = [
        (
            alumno,
            papelito(
                [
                    Paragraph(escape(alumno.nombre), DATO),
                    Paragraph(
                        f"Matrícula {escape(alumno.matricula)}. Tu código:", ETIQUETA
                    ),
                    Paragraph(f"{codigo[:4]} {codigo[4:]}", GRANDE),
                    Paragraph(instrucciones, CHICO),
                ],
                qr,
            ),
        )
        for alumno, codigo in dados
    ]
    return hojas("Códigos", carrera, dados)
