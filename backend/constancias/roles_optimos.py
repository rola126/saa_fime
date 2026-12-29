"""Catálogo de grupos de permisos recomendados (puestos óptimos FIME).

Cada plantilla agrupa los permisos que corresponden a un puesto real de la
Facultad cuidando el principio de menor privilegio y la segregación de
funciones: quien cobra no concilia el banco ni fija precios; quien compra o
registra gastos no se los autoriza; cada área académica ve únicamente lo suyo.
"""

from dataclasses import dataclass

from .models import INTERRUPTORES


@dataclass(frozen=True)
class PlantillaGrupo:
    """Puesto óptimo FIME con descripción humana y sus permisos exactos."""

    clave: str
    nombre: str
    quien: str
    resumen: str
    segregacion: str
    permisos: tuple[str, ...]


PLANTILLAS_GRUPOS: tuple[PlantillaGrupo, ...] = (
    PlantillaGrupo(
        clave="direccion",
        nombre="Dirección",
        quien="Director y subdirectores.",
        resumen=(
            "Tablero ejecutivo, reportes de la Facultad, consulta financiera, "
            "autorización de compras y gastos, oficios y avisos oficiales."
        ),
        segregacion=(
            "No valida pagos en caja, no concilia el banco ni captura sus propias "
            "órdenes o gastos."
        ),
        permisos=(
            "usa_tablero",
            "usa_tramites",
            "ve_todo",
            "ve_reportes",
            "usa_pagos",
            "ve_cuentas",
            "usa_contabilidad",
            "autoriza_contabilidad",
            "usa_compras",
            "autoriza_compras",
            "usa_oficios",
            "maneja_oficios",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_docentes",
            "ve_docentes",
            "usa_horarios",
            "usa_atencion",
            "usa_mantenimiento",
            "usa_reservas",
            "usa_extracurriculares",
            "usa_cursos",
            "usa_badges",
        ),
    ),
    PlantillaGrupo(
        clave="secretaria_academica",
        nombre="Secretaría Académica",
        quien="Secretario Académico y su asistente.",
        resumen=(
            "Trámites y configuración, carrera y estado de alumnos, horarios, "
            "docentes, planeaciones, asistencia, extracurriculares, cursos/LMS, "
            "badges, capacitación, oficios, avisos, reservas y atención."
        ),
        segregacion=(
            "No toca dinero: no valida pagos en caja, no concilia el banco ni "
            "autoriza compras o gastos."
        ),
        permisos=(
            "usa_tramites",
            "todos_los_documentos",
            "puede_cancelar",
            "ve_todo",
            "ve_reportes",
            "configura_tramites",
            "lleva_alumnos",
            "usa_solicitudes",
            "usa_horarios",
            "arma_horarios",
            "usa_docentes",
            "ve_docentes",
            "coordina_docentes",
            "lleva_asistencia",
            "usa_extracurriculares",
            "coordina_extracurriculares",
            "libera_extracurriculares",
            "usa_oficios",
            "maneja_oficios",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_cursos",
            "maneja_cursos",
            "usa_badges",
            "maneja_badges",
            "usa_capacitacion",
            "maneja_capacitacion",
            "usa_atencion",
            "atiende_atencion",
            "usa_reservas",
            "maneja_reservas",
            "usa_mantenimiento",
            "usa_compras",
        ),
    ),
    PlantillaGrupo(
        clave="secretario_administrativo",
        nombre="Secretario Administrativo",
        quien="Secretario Administrativo.",
        resumen=(
            "Precios y plazos de cuotas, supervisión de entradas y salidas, "
            "autorización de compras y gastos directos, reapertura de cierres, "
            "constancias de empleados, oficios, reservas y tablero."
        ),
        segregacion=(
            "No valida caja, no concilia el banco ni captura sus propias órdenes "
            "o gastos."
        ),
        permisos=(
            "usa_pagos",
            "pone_plazo",
            "pone_precios",
            "ve_cuentas",
            "usa_compras",
            "autoriza_compras",
            "usa_contabilidad",
            "autoriza_contabilidad",
            "usa_oficios",
            "maneja_oficios",
            "usa_tablero",
            "usa_reservas",
            "maneja_reservas",
            "usa_capacitacion",
            "usa_mantenimiento",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_tramites",
            "ve_todo",
            "ve_reportes",
            "empleados",
        ),
    ),
    PlantillaGrupo(
        clave="control_escolar",
        nombre="Control Escolar",
        quien="Jefatura y personal de Control Escolar.",
        resumen=(
            "Emisión y cancelación de constancias, solicitudes en línea, cambio "
            "de carrera y estado de alumnos, carga de adeudos escolares, "
            "liberación AE1–AE6 y atención a alumnos."
        ),
        segregacion=(
            "No valida pagos en caja, no concilia el banco ni cambia precios."
        ),
        permisos=(
            "usa_tramites",
            "todos_los_documentos",
            "puede_cancelar",
            "ve_todo",
            "ve_reportes",
            "lleva_alumnos",
            "usa_solicitudes",
            "usa_pagos",
            "carga_adeudos",
            "usa_extracurriculares",
            "libera_extracurriculares",
            "usa_horarios",
            "usa_atencion",
            "atiende_atencion",
            "usa_mantenimiento",
            "usa_comunicacion",
            "usa_reservas",
        ),
    ),
    PlantillaGrupo(
        clave="secretarias",
        nombre="Secretarias",
        quien="Secretarias de ventanilla y apoyo administrativo.",
        resumen=(
            "Emisión y cancelación de documentos, fichas de pago, solicitudes en "
            "línea, atención a alumnos, consulta de oficios, apartados y reportes "
            "de fallas."
        ),
        segregacion=(
            "No valida pagos en caja, no concilia el banco ni modifica precios o "
            "alumnos."
        ),
        permisos=(
            "usa_tramites",
            "todos_los_documentos",
            "puede_cancelar",
            "ve_todo",
            "ve_reportes",
            "usa_pagos",
            "usa_solicitudes",
            "usa_mantenimiento",
            "usa_comunicacion",
            "usa_reservas",
            "usa_atencion",
            "atiende_atencion",
            "usa_oficios",
        ),
    ),
    PlantillaGrupo(
        clave="caja",
        nombre="Caja",
        quien="Encargado(a) de caja y ventanilla de cobro.",
        resumen=(
            "Valida pagos de fichas, registra pagos de documentos, guarda recibos "
            "oficiales, anula pagos no conciliados y saca corte de caja."
        ),
        segregacion=(
            "No concilia con el banco, no fija precios ni autoriza compras o gastos."
        ),
        permisos=(
            "usa_pagos",
            "confirma_pagos",
            "usa_tramites",
            "registra_pagos",
            "usa_mantenimiento",
            "usa_comunicacion",
        ),
    ),
    PlantillaGrupo(
        clave="contabilidad_compras",
        nombre="Contabilidad y Compras",
        quien="Contadora y auxiliar contable / compras.",
        resumen=(
            "Conciliación bancaria (archivo o manual), órdenes de compra, "
            "facturas y pagos a proveedores, clasificación por rubros, gastos, "
            "comisiones y cierre mensual."
        ),
        segregacion=(
            "No valida caja ni autoriza sus propias órdenes de compra o gastos "
            "directos."
        ),
        permisos=(
            "usa_pagos",
            "concilia_pagos",
            "usa_compras",
            "maneja_compras",
            "usa_contabilidad",
            "maneja_contabilidad",
            "usa_mantenimiento",
            "usa_comunicacion",
            "usa_oficios",
        ),
    ),
    PlantillaGrupo(
        clave="coordinacion_carrera",
        nombre="Coordinación de Carrera",
        quien="Coordinadores de carrera y jefes de departamento académico.",
        resumen=(
            "Armado de materias, grupos y horarios, coordinación y asistencia de "
            "docentes, aprobación de actividades extracurriculares, avisos, "
            "atención, reservas y solicitudes de compra."
        ),
        segregacion=("No toca finanzas, pagos ni emisión general de constancias."),
        permisos=(
            "usa_horarios",
            "arma_horarios",
            "usa_docentes",
            "ve_docentes",
            "coordina_docentes",
            "lleva_asistencia",
            "usa_extracurriculares",
            "coordina_extracurriculares",
            "usa_reservas",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_mantenimiento",
            "usa_compras",
            "usa_oficios",
            "usa_atencion",
            "atiende_atencion",
        ),
    ),
    PlantillaGrupo(
        clave="docentes",
        nombre="Docentes",
        quien="Profesores de asignatura y de tiempo completo (PTC).",
        resumen=(
            "Autoservicio docente: su horario, planeaciones, academias, "
            "asistencia, evidencias PTC, actividades extracurriculares propias, "
            "apartados, fallas, requisiciones y avisos."
        ),
        segregacion=(
            "Solo ve y edita lo propio; nunca ve datos de otros docentes ni finanzas."
        ),
        permisos=(
            "usa_docentes",
            "usa_mantenimiento",
            "usa_evidencias",
            "usa_extracurriculares",
            "usa_reservas",
            "usa_comunicacion",
            "usa_compras",
            "usa_oficios",
            "usa_cursos",
            "usa_capacitacion",
        ),
    ),
    PlantillaGrupo(
        clave="vinculacion_cursos",
        nombre="Vinculación y Cursos",
        quien="Vinculación, educación continua y seguimiento PTC.",
        resumen=(
            "Cursos y diplomados (LMS), insignias Open Badges 3.0, evidencias de "
            "todos los PTC, capacitación del personal, fichas de pago y avisos."
        ),
        segregacion="No valida pagos en caja ni concilia el banco.",
        permisos=(
            "usa_evidencias",
            "ve_evidencias",
            "usa_cursos",
            "maneja_cursos",
            "usa_badges",
            "maneja_badges",
            "usa_capacitacion",
            "maneja_capacitacion",
            "usa_pagos",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_reservas",
            "usa_mantenimiento",
            "usa_oficios",
        ),
    ),
    PlantillaGrupo(
        clave="talleres_laboratorios",
        nombre="Talleres y Laboratorios",
        quien="Encargados de laboratorios y talleres.",
        resumen=(
            "Préstamos y devoluciones de herramienta/equipo, catálogo de "
            "material, resolución de adeudos de laboratorio, fallas, "
            "requisiciones y reservas."
        ),
        segregacion=("No toca finanzas, constancias ni administración de usuarios."),
        permisos=(
            "usa_laboratorios",
            "maneja_laboratorios",
            "usa_mantenimiento",
            "usa_compras",
            "usa_reservas",
            "usa_comunicacion",
        ),
    ),
    PlantillaGrupo(
        clave="mantenimiento",
        nombre="Mantenimiento",
        quien="Personal de mantenimiento e intendencia.",
        resumen=(
            "Atiende fallas y limpieza de toda la Facultad, rutinas TPM, equipo "
            "de talleres e insumos, y levanta solicitudes de compra."
        ),
        segregacion="No accede a información académica ni financiera.",
        permisos=(
            "usa_mantenimiento",
            "mantenimiento",
            "usa_compras",
            "usa_reservas",
            "usa_comunicacion",
        ),
    ),
    PlantillaGrupo(
        clave="proteccion_datos",
        nombre="Protección de Datos",
        quien="Enlace de privacidad y derechos ARCO.",
        resumen=(
            "Aviso de privacidad y atención de solicitudes de datos personales "
            "(ARCO), más consulta de oficios y avisos."
        ),
        segregacion=(
            "Acceso mínimo limitado a solicitudes ARCO; sin acceso a finanzas ni "
            "trámites escolares."
        ),
        permisos=(
            "usa_privacidad",
            "usa_mantenimiento",
            "usa_comunicacion",
            "usa_oficios",
        ),
    ),
)

PLANTILLAS_POR_CLAVE: dict[str, PlantillaGrupo] = {
    p.clave: p for p in PLANTILLAS_GRUPOS
}


def permisos_de_plantilla(plantilla: PlantillaGrupo) -> dict[str, bool]:
    """Todos los interruptores en ``False`` salvo los de la plantilla en ``True``."""
    activos = set(plantilla.permisos)
    return {campo: campo in activos for campo in INTERRUPTORES}
