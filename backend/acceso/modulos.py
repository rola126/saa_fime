"""El catálogo de módulos: lo que el administrador enciende, apaga y reparte.

Para instalar uno: su app en ``INSTALLED_APPS``, su renglón en ``MODULOS``, un campo
por permiso en ``constancias.models.PermisosBase`` (el primero, ``usa_<clave>``) y su
área en ``frontend/src/modulos.ts``. Llega apagado: lo enciende el administrador.
"""

from dataclasses import dataclass

from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

from constancias.models import Permisos, permisos_de

from .models import EstadoModulo


@dataclass(frozen=True)
class Modulo:
    """Un módulo del sistema."""

    clave: str
    nombre: str
    descripcion: str
    # Comienzos de ruta. Sin diagonal final: la API también atiende «/api/tipos.json».
    rutas: tuple[str, ...]
    # (campo de PermisosBase, lo que lee el administrador). El primero es entrar.
    permisos: tuple[tuple[str, str], ...]
    de_fabrica: bool = False  # encendido sin que nadie lo pida


MODULOS = (
    Modulo(
        clave="tramites",
        nombre="Trámites",
        descripcion="Constancias y otros documentos, su pago y sus reportes.",
        rutas=(
            "/api/documentos",
            "/api/tipos",
            "/api/alumnos",
            "/api/empleados",
            "/api/padron",
            "/api/vacaciones",
            "/api/reportes",
            "/api/gestion/tipos",
            "/api/gestion/campos",
            "/api/gestion/puestos",
            "/api/gestion/vacaciones",
        ),
        permisos=(
            ("usa_tramites", "Entrar: ver sus documentos y registrar su pago"),
            (
                "todos_los_documentos",
                "Emitir todos los documentos (también los nuevos)",
            ),
            ("puede_cancelar", "Cancelar documentos"),
            ("ve_todo", "Ver los documentos de todos (si no, solo los que emite)"),
            (
                "registra_pagos",
                "Caja: ver los documentos de todos y registrar su pago",
            ),
            ("ve_reportes", "Ver reportes y descargar Excel"),
            ("empleados", "Emitir y ver documentos de empleados"),
            (
                "configura_tramites",
                "Configurar: tipos de documento, vacaciones, y puestos y firmas",
            ),
            (
                "lleva_alumnos",
                "Control Escolar y Secretaría Académica: ver la lista de alumnos y "
                "cambiar su carrera y su estado",
            ),
        ),
        de_fabrica=True,
    ),
    Modulo(
        clave="mantenimiento",
        nombre="Mantenimiento",
        descripcion="Fallas, limpieza, rutinas (TPM), equipo de talleres e insumos.",
        rutas=("/api/mantenimiento",),
        permisos=(
            (
                "usa_mantenimiento",
                "Entrar: reportar fallas, pedir limpieza y seguir lo suyo",
            ),
            (
                "mantenimiento",
                "Atender: lo que piden todos, las rutinas, el equipo y los insumos",
            ),
        ),
        de_fabrica=True,
    ),
    Modulo(
        clave="pagos",
        nombre="Pagos",
        descripcion="Lo que deben los alumnos, fichas, validar pagos y conciliar.",
        rutas=("/api/pagos",),
        permisos=(
            ("usa_pagos", "Entrar: hacer fichas de pago y ver si ya se pagaron"),
            (
                "confirma_pagos",
                "Caja: validar pagos, anularlos y ver el corte",
            ),
            (
                "concilia_pagos",
                "Contabilidad: conciliar los pagos con el banco y ver el corte",
            ),
            (
                "carga_adeudos",
                "Adeudos: cargar cuotas, exámenes, reingresos y bajas, y quitarlos",
            ),
            (
                "pone_plazo",
                "Secretario administrativo: poner los días para pagar la cuota",
            ),
            (
                "pone_precios",
                "Secretario administrativo: agregar conceptos y cambiar sus precios",
            ),
            (
                "ve_cuentas",
                "Secretario administrativo: ver qué entró y salió de la cuenta y qué "
                "no cuadra",
            ),
        ),
    ),
    Modulo(
        clave="solicitudes",
        nombre="Solicitudes en línea",
        descripcion="La página de los alumnos: su cuenta y los documentos que piden.",
        rutas=("/api/solicitudes", "/api/portal"),
        permisos=(
            (
                "usa_solicitudes",
                "Entrar: atender lo que piden los alumnos y darles su código",
            ),
        ),
    ),
    Modulo(
        clave="compras",
        nombre="Productos y compras",
        descripcion="Pedir lo que hace falta, órdenes de compra y pagos a proveedores.",
        rutas=("/api/compras",),
        permisos=(
            ("usa_compras", "Entrar: pedir lo que necesita y confirmar que le llegó"),
            (
                "maneja_compras",
                "Comprar y pagar: hacer las órdenes, mandarlas al proveedor, guardar "
                "su factura y registrar el pago",
            ),
            (
                "autoriza_compras",
                "Autorizar órdenes de otros, para pedirlas y pagarlas; cancelar las ya "
                "autorizadas y corregir recepciones",
            ),
        ),
    ),
    Modulo(
        clave="horarios",
        nombre="Materias y horarios",
        descripcion=(
            "Las materias, los grupos, quién da cada una, los salones y el horario."
        ),
        rutas=("/api/horarios",),
        permisos=(
            ("usa_horarios", "Entrar: ver las materias, los grupos y los horarios"),
            ("arma_horarios", "Armar: materias, grupos, horarios, y publicarlos"),
        ),
    ),
    Modulo(
        clave="docentes",
        nombre="Docentes",
        descripcion=(
            "Su horario, qué materias dan, sus planeaciones, las academias y la "
            "asistencia."
        ),
        rutas=("/api/docentes",),
        permisos=(
            (
                "usa_docentes",
                "Entrar: cada docente ve su horario, sus planeaciones, sus academias "
                "y su asistencia",
            ),
            ("ve_docentes", "Ver a todos: qué dan, sus planeaciones y academias"),
            (
                "coordina_docentes",
                "Coordinar: anotar qué da cada quien y cuándo puede, pedir "
                "planeaciones y armar academias",
            ),
            (
                "lleva_asistencia",
                "Asistencia de los docentes: ver la de todos, anotarla y justificarla",
            ),
        ),
    ),
    Modulo(
        clave="privacidad",
        nombre="Protección de datos",
        descripcion="El aviso de privacidad y lo que pide cada quien sobre sus datos.",
        rutas=("/api/privacidad",),
        permisos=(
            (
                "usa_privacidad",
                "Entrar: atender lo que piden las personas sobre sus datos",
            ),
        ),
    ),
    Modulo(
        clave="laboratorios",
        nombre="Laboratorios",
        descripcion=(
            "Préstamos de herramienta y equipo de talleres, con control de devolución."
        ),
        rutas=("/api/laboratorios",),
        permisos=(
            (
                "usa_laboratorios",
                "Entrar: prestar y recibir herramienta y equipo de talleres",
            ),
            (
                "maneja_laboratorios",
                "Administrar: catálogo de material y resolver adeudos de material",
            ),
        ),
    ),
    Modulo(
        clave="comunicacion",
        nombre="Calendario y avisos",
        descripcion=(
            "Calendario interno de la Facultad y avisos oficiales por carrera o área."
        ),
        rutas=("/api/comunicacion",),
        permisos=(
            (
                "usa_comunicacion",
                "Entrar: ver el calendario interno y los avisos oficiales",
            ),
            (
                "publica_comunicacion",
                "Publicar: agregar y editar fechas del calendario y avisos",
            ),
        ),
    ),
    Modulo(
        clave="capacitacion",
        nombre="Capacitación",
        descripcion=(
            "Cursos, certificaciones, PRODEP/SNI y seguridad del personal y docentes."
        ),
        rutas=("/api/capacitacion",),
        permisos=(
            (
                "usa_capacitacion",
                "Entrar: ver capacitaciones y certificaciones del personal",
            ),
            (
                "maneja_capacitacion",
                "Administrar: registrar capacitaciones, constancias y descargar Excel",
            ),
        ),
    ),
    Modulo(
        clave="atencion",
        nombre="Atención",
        descripcion=("Dudas, quejas y sugerencias de alumnos con folio y seguimiento."),
        rutas=("/api/atencion",),
        permisos=(
            (
                "usa_atencion",
                "Entrar: consultar dudas, quejas y sugerencias y sus tiempos",
            ),
            (
                "atiende_atencion",
                "Atender: asignar, responder y cerrar casos de alumnos",
            ),
        ),
    ),
    Modulo(
        clave="tablero",
        nombre="Tablero",
        descripcion=(
            "Indicadores consolidados para la dirección e informe ejecutivo en PDF."
        ),
        rutas=("/api/tablero",),
        permisos=(
            (
                "usa_tablero",
                "Entrar: ver el tablero ejecutivo y descargar el informe en PDF",
            ),
        ),
    ),
    Modulo(
        clave="extracurriculares",
        nombre="Extracurriculares",
        descripcion=(
            "Actividades por área, topes de 40 h, asistencia y liberación AE1-AE6."
        ),
        rutas=("/api/extracurriculares",),
        permisos=(
            (
                "usa_extracurriculares",
                "Entrar: proponer actividades, ver catálogo y pasar lista en las suyas",
            ),
            (
                "coordina_extracurriculares",
                "Coordinar: aprobar o rechazar actividades, áreas, avance y rezago",
            ),
            (
                "libera_extracurriculares",
                "Liberar: también aprueba actividades, libera AE1-AE6 y constancias",
            ),
        ),
    ),
    Modulo(
        clave="oficios",
        nombre="Oficios y minutas",
        descripcion=(
            "Consecutivo anual de oficios con PDF/acuse, minutas y seguimiento de "
            "acuerdos."
        ),
        rutas=("/api/oficios",),
        permisos=(
            (
                "usa_oficios",
                "Entrar: consultar oficios y minutas, y avanzar sus acuerdos",
            ),
            (
                "maneja_oficios",
                "Gestionar: emitir oficios, acuses, series, minutas y acuerdos",
            ),
        ),
    ),
    Modulo(
        clave="reservas",
        nombre="Reservas",
        descripcion=(
            "Apartado de espacios y préstamo de recursos sin empalmes con clases."
        ),
        rutas=("/api/reservas",),
        permisos=(
            (
                "usa_reservas",
                "Entrar: ver disponibilidad, apartar espacios/recursos y seguir sus "
                "reservas",
            ),
            (
                "maneja_reservas",
                "Administrar: catálogo, autorizar, entregar, recibir devoluciones y "
                "Excel",
            ),
        ),
    ),
    Modulo(
        clave="evidencias",
        nombre="Evidencias de PTC",
        descripcion=(
            "Lo que cada PTC junta para Perfil Deseable, SNII y estímulo docente, y "
            "qué le falta."
        ),
        rutas=("/api/evidencias",),
        permisos=(
            (
                "usa_evidencias",
                "Entrar: cada PTC guarda sus evidencias y ve qué le falta",
            ),
            (
                "ve_evidencias",
                "Vinculación: ver y abrir las de todos, qué les falta, y decir quiénes "
                "son PTC",
            ),
        ),
    ),
    Modulo(
        clave="contabilidad",
        nombre="Contabilidad",
        descripcion=(
            "Rubros, centros de costo, gastos y comisiones bancarias, y cierres "
            "mensuales."
        ),
        rutas=("/api/contabilidad",),
        permisos=(
            (
                "usa_contabilidad",
                "Entrar: ver estado financiero, gastos, rubros y cierres",
            ),
            (
                "maneja_contabilidad",
                "Operar: catálogos, clasificar, gastos directos, comisiones, conciliar "
                "salidas, Excel y cerrar mes",
            ),
            (
                "autoriza_contabilidad",
                "Autorizar: aprobar gastos directos, anular autorizados y reabrir "
                "meses cerrados",
            ),
        ),
    ),
    Modulo(
        clave="badges",
        nombre="Badges",
        descripcion=(
            "Insignias digitales verificables (Open Badges 3.0) con firma "
            "criptográfica, PNG horneado y verificación pública."
        ),
        rutas=("/api/badges",),
        permisos=(
            ("usa_badges", "Entrar: ver el catálogo de insignias y las emitidas"),
            (
                "maneja_badges",
                "Administrar: crear insignias, emitir individual o masivamente y "
                "revocar",
            ),
        ),
    ),
    Modulo(
        clave="cursos",
        nombre="Cursos y diplomados",
        descripcion=(
            "Oferta de cursos, talleres y diplomados con aula en línea, pagos "
            "integrados, constancias QR e insignias."
        ),
        rutas=("/api/cursos",),
        permisos=(
            ("usa_cursos", "Entrar a Cursos y diplomados"),
            (
                "maneja_cursos",
                "Crear cursos, módulos, evaluaciones, revisar entregas y emitir "
                "constancias",
            ),
        ),
        de_fabrica=False,
    ),
)


def encendidos() -> set[str]:
    """Claves de los módulos encendidos."""
    guardado = dict(EstadoModulo.objects.values_list("clave", "activo"))
    return {m.clave for m in MODULOS if guardado.get(m.clave, m.de_fabrica)}


def modulos_de(permisos: Permisos) -> list[str]:
    """Los encendidos a los que esos permisos dejan entrar."""
    activos = encendidos()
    return [
        m.clave
        for m in MODULOS
        if m.clave in activos and getattr(permisos, f"usa_{m.clave}")
    ]


class SesionPorModulo(JWTAuthentication):
    """La sesión de siempre, y que el módulo pedido sea para esa persona.

    Se revisa aquí y no en cada vista para que ninguna se quede sin candado.
    """

    def authenticate(self, request):
        """Rechaza un módulo apagado (a todos) o sin permiso para entrar."""
        sesion = super().authenticate(request)
        modulo = next(
            (m for m in MODULOS if request.path_info.startswith(m.rutas)), None
        )
        if sesion and modulo:
            if modulo.clave not in encendidos():
                raise PermissionDenied(f"El módulo {modulo.nombre} está apagado.")
            if not getattr(permisos_de(sesion[0]), f"usa_{modulo.clave}"):
                raise PermissionDenied(
                    f"No tienes permiso para entrar a {modulo.nombre}."
                )
        return sesion
