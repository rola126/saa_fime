"""Plantillas de documento: variables, validación del texto y vistas previas.

El texto de un documento se escribe con ``{variable}`` y bloques ``[si:campo]…[/si]``.
Una plantilla mal escrita no truena al guardarla sino al emitir (llaves sin pareja,
marcas ``<b>`` sin cerrar, texto que no cabe en la hoja), así que aquí se comprueba
con el mismo código que dibuja el PDF antes de aceptar un cambio.
"""

import copy
import re
from string import Formatter

from django.utils import timezone

from .management.commands.cargar_inicial import TIPOS as TIPOS_DE_FABRICA
from .models import DATOS_DE_EMPLEADO, CampoTipo, Carrera, Documento
from .pdf import (
    _BLOQUE_OPCIONAL,
    TextoMuyLargoError,
    caracteres_no_imprimibles,
    generar_pdf,
    render_cuerpo,
)
from .periodos import periodo_escolar, semestre_de, texto_vacaciones

NOMBRES_DE_FABRICA = frozenset(tipo[0] for tipo in TIPOS_DE_FABRICA)

DATOS_DEL_SISTEMA = {
    "nombre": "Nombre del interesado",
    "matricula": "Matrícula",
    "carrera": "Carrera",
    "plan": "Clave del plan de estudios",
    "duracion": "Semestres que dura el plan",
    "folio": "Folio del documento",
    "fecha": "Fecha de expedición, con letra",
    "institucion": "Nombre de la universidad",
    "dependencia": "Nombre de la facultad",
    "unidad": "Unidad (Norte, Laguna…)",
}
RANGO_DE_FECHAS = (
    "Periodo con letra, p. ej. «del 7 al 11 de diciembre de 2026» "
    "(si el documento tiene el campo fecha_inicio)"
)

_NOMBRE_VALIDO = re.compile(r"[a-z][a-z0-9_]*")
_APERTURA_DE_BLOQUE = re.compile(r"\[si:([^\]]*)\]")


class PlantillaInvalidaError(ValueError):
    """El texto de la plantilla no se puede usar; ``errores`` dice por qué."""

    def __init__(self, errores: list[str]):
        super().__init__(" ".join(errores))
        self.errores = errores


def variables(tipo) -> list[dict]:
    """Variables que se pueden escribir en el texto (campos y datos del sistema)."""
    campos = list(tipo.campos.all())
    filas = [
        {"clave": c.clave, "descripcion": c.etiqueta, "campo": True} for c in campos
    ]
    if any(c.clave == "fecha_inicio" for c in campos):
        filas.append(
            {"clave": "rango_fechas", "descripcion": RANGO_DE_FECHAS, "campo": False}
        )
    sistema = DATOS_DEL_SISTEMA
    if tipo.para_empleados:
        de_alumnos = {"matricula", "carrera", "plan", "duracion"}
        sistema = {k: v for k, v in sistema.items() if k not in de_alumnos}
        sistema |= dict(DATOS_DE_EMPLEADO)
    filas += [
        {"clave": clave, "descripcion": texto, "campo": False}
        for clave, texto in sistema.items()
    ]
    return filas


def claves_usadas(cuerpo: str) -> set[str]:
    """Variables y campos de bloque ``[si:…]`` que el texto menciona."""
    try:
        usadas = {n for _, n, _, _ in Formatter().parse(cuerpo) if n}
    except ValueError:
        usadas = set()
    return usadas | set(_APERTURA_DE_BLOQUE.findall(cuerpo))


def validar_cuerpo(cuerpo: str, validas: set[str]) -> list[str]:
    """Errores de forma del texto, en español y uno por problema (vacío = está bien)."""
    if not cuerpo.strip():
        return ["Escribe el texto del documento."]
    errores = []
    raros = caracteres_no_imprimibles(cuerpo)
    if raros:
        errores.append(f"Caracteres que no se pueden imprimir en el PDF: {raros}")
    piezas = []
    try:
        for pieza in Formatter().parse(cuerpo):  # lo anterior a la falla sí se revisa
            piezas.append(pieza)
    except ValueError:
        errores.append(
            "Hay una llave { o } sin pareja. Para escribir una llave usa {{ o }}."
        )
    vistas: set[str] = set()
    for _, nombre, formato, conversion in piezas:
        if nombre is None or nombre in vistas:
            continue
        vistas.add(nombre)
        if formato or conversion:
            errores.append(f"«{nombre}»: escribe solo {{variable}}, sin formato extra.")
        elif not _NOMBRE_VALIDO.fullmatch(nombre):
            errores.append(f"«{{{nombre}}}» no es una variable válida.")
        elif nombre not in validas:
            errores.append(f"La variable {{{nombre}}} no existe en este documento.")
    for clave in dict.fromkeys(_APERTURA_DE_BLOQUE.findall(cuerpo)):
        if clave not in validas:
            errores.append(f"El bloque [si:{clave}] usa un campo que no existe.")
    resto = _BLOQUE_OPCIONAL.sub("", cuerpo)
    if "[si:" in resto or "[/si]" in resto:
        errores.append(
            "Los bloques [si:campo] … [/si] están mal cerrados o uno dentro de otro."
        )
    return errores


def _ejemplo_de(campo: CampoTipo, duracion: int) -> str:
    """Un valor de muestra para el campo, según su tipo de dato."""
    tipo, hoy = CampoTipo.Tipo, timezone.localdate()
    if campo.tipo in (tipo.TEXTO, tipo.PARRAFO, tipo.ELECCION) and campo.valor_inicial:
        return campo.valor_inicial
    ejemplos = {
        tipo.TEXTO: "Texto de ejemplo",
        tipo.PARRAFO: "Texto de ejemplo, más largo, para ver cómo se acomoda",
        tipo.FECHA: hoy.isoformat(),
        tipo.MES_ANIO: f"{hoy:%Y-%m}",
        tipo.CICLO: semestre_de(hoy),
        tipo.NUMERO: "10",
        tipo.PROMEDIO: "90.5",
        tipo.ANIO: str(hoy.year),
        tipo.ELECCION: (campo.lista_opciones() or ["opción"])[0],
        tipo.SEMESTRE: str(min(5, duracion)),
        tipo.PERIODO: periodo_escolar(hoy),
        tipo.VACACIONES: texto_vacaciones(hoy)
        or f"del 20 de diciembre de {hoy.year} al 4 de enero de {hoy.year + 1}",
    }
    return ejemplos[campo.tipo]


def documento_de_ejemplo(tipo, **borrador) -> Documento:
    """Documento ficticio (sin guardar) para dibujar la plantilla con datos de muestra.

    ``borrador`` reemplaza atributos del tipo solo en esta copia: el texto que se está
    escribiendo, el formato, el nombre… Los campos son los ya guardados.
    """
    tipo = copy.copy(tipo)
    for atributo, valor in borrador.items():
        if valor is not None:
            setattr(tipo, atributo, valor)
    duracion = 10
    carrera = Carrera.objects.filter(activa=True).first()
    datos = {
        "nombre": "JUAN CARLOS PÉREZ HERNÁNDEZ",
        "matricula": "1234567",
        "carrera": carrera.nombre if carrera else "Ingeniería Mecánica Electricista",
        "plan": "966",
        "duracion": str(duracion),
    }
    if tipo.para_empleados:
        datos = {
            "nombre": datos["nombre"],
            "expediente": "00123",
            "puesto": "Docente de tiempo completo",
            "fecha_ingreso": "16 de agosto de 2010",
            "fecha_relacion_laboral": "1 de septiembre de 2011",
            "antiguedad": "15 años y 3 meses",
        }
    for campo in tipo.campos.all():
        datos[campo.clave] = _ejemplo_de(campo, duracion)
    return Documento(
        folio="VISTA-PREVIA" if tipo.folio_prefijo else None,
        codigo="VISTAPREVIAX",
        tipo=tipo,
        datos=datos,
        fecha=timezone.now(),
        con_validacion=tipo.lleva_validacion,
    )


def comprobar(tipo, **borrador) -> tuple[Documento, bytes]:
    """Valida el texto y lo dibuja con datos de muestra; devuelve (documento, PDF).

    Lanza ``PlantillaInvalidaError`` con el motivo si el texto está mal o no cabe.
    """
    cuerpo = borrador.get("cuerpo")
    if cuerpo is None:
        cuerpo = tipo.cuerpo
    errores = validar_cuerpo(cuerpo, {v["clave"] for v in variables(tipo)})
    if errores:
        raise PlantillaInvalidaError(errores)
    documento = documento_de_ejemplo(tipo, **borrador)
    try:
        return documento, generar_pdf(documento)
    except TextoMuyLargoError as error:
        raise PlantillaInvalidaError([str(error)]) from error
    except ValueError as error:
        raise PlantillaInvalidaError(
            [
                "Hay una marca mal escrita o sin cerrar (p. ej. <b> sin </b>). "
                f"Detalle: {str(error).splitlines()[0][:120]}"
            ]
        ) from error


def texto_de_ejemplo(documento: Documento) -> str:
    """El texto de la plantilla ya con los datos de muestra (con sus marcas)."""
    return render_cuerpo(documento)
