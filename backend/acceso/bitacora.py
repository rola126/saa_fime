"""La bitácora: quién hizo qué y cuándo, en todos los módulos.

``BitacoraMiddleware`` anota todo cambio que la API o el panel ``/admin/`` aceptaron,
sin que cada módulo tenga que acordarse: uno nuevo queda cubierto desde el primer día.
Para que se lea bien, agrega sus acciones a ``ACCIONES``.
"""

import ipaddress
from datetime import timedelta

from django.utils import timezone
from rest_framework.throttling import BaseThrottle

from .models import Evento

# Nombre de la ruta y método → lo que se lee en la bitácora.
ACCIONES = {
    ("documento-list", "POST"): "Emitió un documento",
    ("documento-detail", "PATCH"): "Registró el pago",
    ("documento-cancelar", "POST"): "Canceló un documento",
    ("documento-correo", "POST"): "Envió un documento por correo",
    ("reporte-excel", "GET"): "Descargó el reporte en Excel",
    ("solicitud-list", "POST"): "Reportó una falla o pidió limpieza",
    ("solicitud-atender", "POST"): "Registró avance en Mantenimiento",
    ("equipo-list", "POST"): "Agregó equipo a un taller",
    ("equipo-detail", "PATCH"): "Cambió los datos de un equipo",
    ("equipo-baja", "POST"): "Dio de baja un equipo",
    ("equipo-alta", "POST"): "Volvió a poner en uso un equipo",
    ("equipo-importar", "POST"): "Cargó equipos desde Excel",
    ("insumo-list", "POST"): "Agregó un insumo",
    ("insumo-detail", "PATCH"): "Cambió un insumo",
    ("insumo-mover", "POST"): "Movió un insumo",
    ("insumo-inventario", "POST"): "Hizo el inventario de un almacén",
    ("insumo-importar", "POST"): "Cargó insumos desde Excel",
    ("rutina-list", "POST"): "Programó una rutina de mantenimiento",
    ("rutina-detail", "PATCH"): "Cambió una rutina de mantenimiento",
    ("rutina-hacer", "POST"): "Hizo una rutina de mantenimiento",
    ("ficha-list", "POST"): "Hizo una ficha de pago",
    ("ficha-avisar", "POST"): "Anotó el aviso de una transferencia",
    ("ficha-fotos", "POST"): "Subió la foto de un ticket",
    ("ficha-foto", "DELETE"): "Quitó la foto de un ticket",
    ("ficha-documento", "POST"): "Eligió el documento de una ficha",
    ("ficha-entregar", "POST"): "Anotó la entrega de lo que se pagó",
    ("ficha-confirmar", "POST"): "Validó un pago",
    ("ficha-rechazar", "POST"): "Rechazó el aviso de un pago",
    ("ficha-machote", "GET"): "Descargó la lista de los que deben, para anotar pagos",
    ("ficha-anular", "POST"): "Anuló la validación de un pago",
    ("ficha-recibo", "POST"): "Guardó el recibo oficial de un pago",
    ("ficha-recibo", "DELETE"): "Quitó el recibo oficial de un pago",
    ("adeudo-list", "POST"): "Cargó un adeudo",
    ("adeudo-cancelar", "POST"): "Quitó un adeudo",
    ("adeudo-condonar", "POST"): "Condonó un adeudo",
    ("adeudo-plazo", "POST"): "Cambió el plazo para pagar la cuota",
    ("adeudo-ya-no-son-alumnos", "POST"): "Quitó la cuota a quien ya no es alumno",
    ("adeudo-no-les-toca", "POST"): "Decidió no cobrar una baja o un reingreso",
    ("adeudo-a-todos", "POST"): "Cargó un adeudo a todos los alumnos activos",
    ("adeudo-a-varios", "POST"): "Cargó un adeudo a los de una lista",
    ("adeudo-importar", "POST"): "Cargó adeudos desde Excel",
    ("adeudo-deshacer", "POST"): "Deshizo una carga de adeudos",
    ("cuenta-excel", "GET"): "Descargó la lista de adeudos",
    ("cuenta-cuotas", "GET"): "Descargó el histórico de cuotas",
    ("pagos-auditoria", "GET"): "Descargó la carpeta de auditoría",
    ("cuenta-ficha", "POST"): "Hizo la ficha de lo que debe un alumno",
    ("cuenta-revisado", "POST"): "Marcó como revisado lo anterior de un alumno",
    ("cuenta-revisado", "DELETE"): "Quitó lo revisado de un alumno",
    ("cuenta-revisar-a-todos", "POST"): "Marcó como revisado lo anterior de todos",
    ("pagos-conciliacion", "POST"): "Subió movimientos del banco",
    ("deposito-list", "POST"): "Registró un depósito manual",
    ("deposito-detail", "DELETE"): "Eliminó un depósito manual",
    ("deposito-conciliar-manual", "POST"): "Concilió un pago manualmente",
    ("deposito-conciliar", "POST"): "Concilió un depósito",
    ("deposito-apartar", "POST"): "Apartó un depósito",
    ("deposito-devolver", "POST"): "Anotó que se devolvió un depósito",
    ("deposito-deshacer", "POST"): "Deshizo una conciliación",
    ("solicitud-alumno-emitir", "POST"): "Hizo un documento pedido en línea",
    ("solicitud-alumno-rechazar", "POST"): "Rechazó una solicitud en línea",
    ("solicitud-alumno-codigos", "POST"): "Dio a un alumno su código para entrar",
    ("portal-pedir", "POST"): "Pidió un documento en línea",
    ("portal-ficha", "POST"): "Hizo su ficha de lo que debe",
    ("portal-encuesta", "POST"): "Dijo qué materias llevaría",
    ("portal-apuntarse", "POST"): "Se apuntó o se quitó de una materia con costo",
    ("encuesta-sin-pagar", "POST"): "Quitó de una materia a quien no la pagó",
    ("encuesta-de-materias", "POST"): "Abrió o cambió la encuesta de materias",
    ("encuesta-se-abre", "POST"): "Dijo si se abre una materia con costo",
    ("concepto-list", "POST"): "Creó un concepto de pago",
    ("concepto-detail", "PATCH"): "Cambió un concepto de pago",
    ("aviso-privacidad", "POST"): "Publicó el aviso de privacidad",
    ("mis-datos", "POST"): "Pidió algo sobre sus datos",
    ("mis-datos-aviso", "POST"): "Leyó el aviso de privacidad",
    ("peticion-list", "POST"): "Anotó una petición sobre datos personales",
    ("peticion-atender", "POST"): "Contestó una petición sobre datos personales",
    ("requisicion-list", "POST"): "Pidió una compra",
    ("requisicion-descartar", "POST"): "Cerró lo que faltaba de una compra pedida",
    ("requisicion-recibir", "POST"): "Confirmó que llegó una compra",
    ("materia-list", "POST"): "Agregó una materia",
    ("materia-detail", "PATCH"): "Cambió una materia",
    ("materia-detail", "DELETE"): "Quitó una materia",
    ("materia-importar", "POST"): "Cargó las materias de un plan",
    ("materia-separar", "POST"): "Quitó una materia de sus equivalentes",
    ("equivalentes", "POST"): "Revisó materias equivalentes",
    ("grupo-escolar-list", "POST"): "Abrió grupos",
    ("grupo-escolar-detail", "DELETE"): "Quitó un grupo",
    ("grupo-escolar-asignar", "POST"): "Cambió quién da una materia",
    ("grupo-escolar-llevar", "POST"): "Cambió las materias de un grupo",
    ("grupo-escolar-hora", "POST"): "Cambió el horario de un grupo",
    ("grupo-escolar-detail", "PATCH"): "Cambió los alumnos o el turno de un grupo",
    ("turno-list", "POST"): "Agregó un turno",
    ("turno-detail", "PATCH"): "Cambió un turno",
    ("turno-detail", "DELETE"): "Quitó un turno",
    ("docencia", "PATCH"): "Cambió lo que da un docente y a qué horas puede",
    ("mi-horario", "PATCH"): "Dijo a qué horas puede dar clases",
    ("academia-list", "POST"): "Agregó una academia",
    ("academia-traer", "POST"): "Trajo las academias del semestre anterior",
    ("academia-detail", "PATCH"): "Cambió una academia",
    ("academia-detail", "DELETE"): "Quitó una academia",
    ("academia-reuniones", "POST"): "Convocó a una reunión de academia",
    ("reunion-detail", "PATCH"): "Cambió una reunión de academia",
    ("reunion-cancelar", "POST"): "Canceló una reunión de academia",
    ("reunion-contestar", "POST"): "Contestó si va a una reunión de academia",
    ("reunion-lista", "POST"): "Pasó lista en una reunión de academia",
    ("mi-celular", "POST"): "Enlazó un celular para checar",
    ("mis-justificaciones", "POST"): "Pidió justificar clases",
    ("mi-justificacion", "DELETE"): "Retiró una justificación",
    ("asistencia", "POST"): "Anotó la asistencia de un docente",
    ("asistencia-registro", "DELETE"): "Quitó una asistencia anotada",
    ("asistencia-dias", "POST"): "Puso los días de clase para la asistencia",
    ("asistencia-reloj", "POST"): "Subió los registros del reloj checador",
    ("justificacion-list", "POST"): "Justificó a un docente",
    ("justificacion-resolver", "POST"): "Revisó una justificación",
    ("checador-list", "POST"): "Agregó un checador",
    ("checador-detail", "DELETE"): "Quitó un checador",
    ("checador-enlace", "POST"): "Cambió el enlace de un checador",
    ("planeaciones", "POST"): "Pidió las planeaciones de un semestre",
    ("planeaciones", "DELETE"): "Dejó de pedir las planeaciones de un semestre",
    ("mis-evidencias", "POST"): "Subió una evidencia de PTC",
    ("evidencia-detail", "PATCH"): "Cambió una evidencia de PTC",
    ("evidencia-detail", "DELETE"): "Quitó una evidencia de PTC",
    ("quienes-son-ptc", "POST"): "Cambió quiénes son PTC",
    ("mis-planeaciones", "POST"): "Empezó la planeación de una materia",
    ("planeacion-detail", "PATCH"): "Cambió su carta descriptiva",
    ("planeacion-hora", "POST"): "Planeó una hora de clase",
    ("planeacion-importar", "POST"): "Cargó su planeación desde Excel",
    ("armado", "POST"): "Mandó armar el horario",
    ("armado-quitar", "POST"): "Quitó el horario que puso el sistema",
    ("armado-publicar", "POST"): "Publicó el horario, o dejó de publicarlo",
    ("salon-list", "POST"): "Agregó un salón",
    ("salon-detail", "PATCH"): "Cambió un salón",
    ("salon-detail", "DELETE"): "Quitó un salón",
    ("orden-list", "POST"): "Hizo una orden de compra",
    ("orden-detail", "PATCH"): "Cambió una orden de compra",
    ("orden-autorizar", "POST"): "Autorizó una orden de compra",
    ("orden-pedir", "POST"): "Anotó que se pidió una compra al proveedor",
    ("orden-recibir", "POST"): "Confirmó que llegó una compra",
    ("orden-deshacer", "POST"): "Quitó la última recepción de una compra",
    ("orden-cancelar", "POST"): "Canceló una orden de compra",
    ("orden-facturar", "POST"): "Guardó la factura de un proveedor",
    ("orden-verificar", "POST"): "Guardó el comprobante de vigencia de una factura",
    ("orden-anular-factura", "POST"): "Anuló la factura de un proveedor",
    ("orden-pagar", "POST"): "Registró un pago a un proveedor",
    ("orden-complementar", "POST"): "Guardó un complemento de pago",
    ("orden-anular-pago", "POST"): "Anuló un pago a un proveedor",
    ("salida-list", "POST"): "Registró una salida manual",
    ("salida-detail", "DELETE"): "Eliminó una salida manual",
    ("salida-conciliar-manual", "POST"): "Concilió un pago a proveedor manualmente",
    ("salida-conciliar", "POST"): "Concilió un pago a un proveedor",
    ("salida-deshacer", "POST"): "Deshizo la conciliación de un pago a un proveedor",
    ("proveedor-list", "POST"): "Registró un proveedor",
    ("proveedor-detail", "PATCH"): "Cambió un proveedor",
    ("producto-list", "POST"): "Creó un producto o servicio",
    ("producto-detail", "PATCH"): "Cambió un producto o servicio",
    ("gestion-usuario-list", "POST"): "Creó un usuario",
    ("gestion-usuario-detail", "PATCH"): "Cambió un usuario",
    ("gestion-usuario-quitar-codigo", "POST"): "Quitó la app de códigos",
    ("gestion-grupo-list", "POST"): "Creó un grupo",
    ("gestion-grupo-detail", "PATCH"): "Cambió un grupo",
    ("gestion-grupo-detail", "DELETE"): "Borró un grupo",
    ("gestion-grupo-aplicar-plantilla", "POST"): "Aplicó una plantilla de grupo",
    ("gestion-grupo-miembros", "POST"): "Cambió las personas de un grupo",
    ("modulo", "PATCH"): "Encendió o apagó un módulo",
    ("gestion-carrera-list", "POST"): "Creó una carrera",
    ("gestion-carrera-detail", "PATCH"): "Cambió una carrera",
    ("gestion-plan-list", "POST"): "Creó un plan de estudios",
    ("gestion-plan-detail", "PATCH"): "Cambió un plan de estudios",
    ("gestion-tipo-list", "POST"): "Creó un tipo de documento",
    ("gestion-tipo-detail", "PATCH"): "Cambió un tipo de documento",
    ("gestion-tipo-orden-campos", "POST"): "Ordenó los campos de un documento",
    ("gestion-campo-list", "POST"): "Creó un campo",
    ("gestion-campo-detail", "PATCH"): "Cambió un campo",
    ("gestion-campo-detail", "DELETE"): "Borró un campo",
    ("gestion-alumno-detail", "PATCH"): "Cambió un alumno",
    ("gestion-alumno-clasificar", "POST"): "Clasificó alumnos",
    ("gestion-alumno-padron-importar", "POST"): "Cargó el padrón de alumnos",
    ("gestion-empleado-importar", "POST"): "Cargó la lista de empleados",
    ("gestion-empleado-cuentas-docentes", "POST"): "Creó cuentas de docentes",
    ("gestion-puesto-list", "POST"): "Creó un puesto",
    ("gestion-puesto-detail", "PATCH"): "Cambió un puesto",
    ("gestion-puesto-detail", "DELETE"): "Borró un puesto",
    ("gestion-vacaciones-list", "POST"): "Creó un periodo de vacaciones",
    ("gestion-vacaciones-detail", "PATCH"): "Cambió un periodo de vacaciones",
    ("gestion-vacaciones-detail", "DELETE"): "Borró un periodo de vacaciones",
    ("material-lab-list", "POST"): "Agregó material de laboratorio",
    ("material-lab-detail", "PATCH"): "Cambió material de laboratorio",
    ("prestamo-lab-list", "POST"): "Registró un préstamo de laboratorio",
    ("prestamo-lab-devolver", "POST"): "Registró la devolución de material",
    ("prestamo-lab-resolver", "POST"): "Resolvió una incidencia de laboratorio",
    ("evento-calendario-list", "POST"): "Agregó una fecha al calendario",
    ("evento-calendario-detail", "PATCH"): "Cambió una fecha del calendario",
    ("evento-calendario-detail", "DELETE"): "Borró una fecha del calendario",
    ("aviso-oficial-list", "POST"): "Publicó un aviso oficial",
    ("aviso-oficial-detail", "PATCH"): "Cambió un aviso oficial",
    ("aviso-oficial-detail", "DELETE"): "Borró un aviso oficial",
    ("capacitacion-list", "POST"): "Registró una capacitación",
    ("capacitacion-detail", "PATCH"): "Cambió una capacitación",
    ("capacitacion-detail", "DELETE"): "Borró una capacitación",
    ("capacitacion-constancia", "POST"): "Subió la constancia de una capacitación",
    ("capacitacion-constancia", "DELETE"): "Quitó la constancia de una capacitación",
    ("capacitacion-excel", "GET"): "Descargó el Excel de capacitación",
    ("atencion-caso-atender", "POST"): "Asignó o actualizó un caso de atención",
    ("atencion-caso-responder", "POST"): "Respondió un caso de atención",
    ("atencion-caso-cerrar", "POST"): "Cerró un caso de atención",
    ("tablero-informe", "GET"): "Descargó el informe ejecutivo en PDF",
    ("ae-area-list", "POST"): "Agregó un área extracurricular",
    ("ae-area-detail", "PATCH"): "Cambió un área extracurricular",
    ("ae-actividad-list", "POST"): "Propuso una actividad extracurricular",
    ("ae-actividad-detail", "PATCH"): "Cambió una actividad extracurricular",
    ("ae-actividad-aprobar", "POST"): "Aprobó una actividad extracurricular",
    ("ae-actividad-rechazar", "POST"): "Rechazó una actividad extracurricular",
    ("ae-actividad-cancelar", "POST"): "Canceló una actividad extracurricular",
    ("ae-actividad-programa", "POST"): "Subió el programa PDF de una actividad",
    ("ae-actividad-programa", "DELETE"): "Quitó el programa PDF de una actividad",
    ("ae-actividad-sesiones", "POST"): "Agregó una sesión extracurricular",
    ("ae-actividad-sesion-detalle", "PATCH"): "Cambió una sesión extracurricular",
    ("ae-actividad-sesion-detalle", "DELETE"): "Borró una sesión extracurricular",
    ("ae-actividad-inscribir", "POST"): "Inscribió a un alumno en una actividad AE",
    (
        "ae-actividad-cancelar-inscripcion",
        "POST",
    ): "Canceló una inscripción extracurricular",
    ("ae-actividad-asistencia", "POST"): "Guardó asistencia extracurricular",
    ("ae-liberar", "POST"): "Liberó materias extracurriculares AE",
    ("ae-liberacion-pdf", "GET"): "Descargó constancia de liberación AE",
    ("ae-avance-excel", "GET"): "Descargó el Excel de avance AE",
    ("ae-rezago-excel", "GET"): "Descargó el Excel de rezago AE",
    ("oficio-serie-list", "POST"): "Agregó una serie de oficios",
    ("oficio-serie-detail", "PATCH"): "Cambió una serie de oficios",
    ("oficio-list", "POST"): "Registró un oficio",
    ("oficio-detail", "PATCH"): "Cambió un oficio",
    ("oficio-detail", "DELETE"): "Eliminó un borrador de oficio",
    ("oficio-emitir", "POST"): "Emitió un oficio y asignó folio",
    ("oficio-duplicar", "POST"): "Duplicó un oficio como borrador",
    ("oficio-marcar-enviado", "POST"): "Marcó un oficio como enviado",
    ("oficio-marcar-respondido", "POST"): "Marcó un oficio como respondido",
    ("oficio-cancelar", "POST"): "Canceló un oficio",
    ("oficio-acuse", "POST"): "Subió el acuse PDF de un oficio",
    ("oficio-acuse", "DELETE"): "Quitó el acuse PDF de un oficio",
    ("oficio-pdf", "GET"): "Descargó el PDF de un oficio",
    ("oficio-docx", "GET"): "Descargó el Word (.docx) de un oficio",
    ("oficio-excel", "GET"): "Descargó el Excel de oficios",
    ("oficio-plantilla-list", "POST"): "Creó un machote de oficio",
    ("oficio-plantilla-detail", "PATCH"): "Cambió un machote de oficio",
    ("oficio-plantilla-detail", "DELETE"): "Borró un machote de oficio",
    ("oficio-firma", "POST"): "Subió la firma digital de un puesto",
    ("oficio-firma", "DELETE"): "Quitó la firma digital de un puesto",
    ("minuta-list", "POST"): "Creó una minuta de junta",
    ("minuta-detail", "PATCH"): "Cambió una minuta de junta",
    ("minuta-contestar", "POST"): "Contestó si va a una junta",
    ("minuta-levantar", "POST"): "Empezó la minuta de una junta",
    ("minuta-aprobar", "POST"): "Aprobó una minuta de junta",
    ("minuta-cancelar", "POST"): "Canceló una minuta de junta",
    ("minuta-pdf", "GET"): "Descargó el PDF de una minuta",
    ("acuerdo-list", "POST"): "Agregó un acuerdo de minuta",
    ("acuerdo-detail", "PATCH"): "Actualizó un acuerdo de minuta",
    ("acuerdo-detail", "DELETE"): "Borró un acuerdo de minuta",
    ("acuerdo-excel", "GET"): "Descargó el Excel de acuerdos",
    ("reserva-recurso-list", "POST"): "Agregó un espacio o recurso reservable",
    ("reserva-recurso-detail", "PATCH"): "Cambió un espacio o recurso reservable",
    ("reserva-list", "POST"): "Creó una reserva de espacio o recurso",
    ("reserva-detail", "PATCH"): "Cambió una reserva de espacio o recurso",
    ("reserva-aprobar", "POST"): "Autorizó una reserva",
    ("reserva-rechazar", "POST"): "Rechazó una reserva",
    ("reserva-entregar", "POST"): "Registró la entrega o inicio de uso",
    ("reserva-devolver", "POST"): "Registró la devolución de una reserva",
    ("reserva-cancelar", "POST"): "Canceló una reserva",
    ("reserva-pdf", "GET"): "Descargó el comprobante PDF de una reserva",
    ("reserva-excel", "GET"): "Descargó el Excel de reservas",
    ("contabilidad-rubro-list", "POST"): "Agregó un rubro contable",
    ("contabilidad-rubro-detail", "PATCH"): "Cambió un rubro contable",
    ("contabilidad-centro-list", "POST"): "Agregó un centro de costo",
    ("contabilidad-centro-detail", "PATCH"): "Cambió un centro de costo",
    ("contabilidad-gasto-list", "POST"): "Registró un gasto o comisión bancaria",
    ("contabilidad-gasto-detail", "PATCH"): "Editó un gasto directo",
    ("contabilidad-gasto-aprobar", "POST"): "Autorizó un gasto directo",
    ("contabilidad-gasto-anular", "POST"): "Anuló un gasto directo",
    (
        "contabilidad-gasto-conciliar-salida",
        "POST",
    ): "Concilió un gasto directo con el banco",
    (
        "contabilidad-gasto-conciliar-manual",
        "POST",
    ): "Concilió un gasto directo manualmente",
    (
        "contabilidad-gasto-desconciliar-salida",
        "POST",
    ): "Desconcilió un gasto directo del banco",
    (
        "contabilidad-gasto-comprobante",
        "POST",
    ): "Subió el comprobante PDF de un gasto",
    (
        "contabilidad-gasto-comprobante",
        "DELETE",
    ): "Quitó el comprobante PDF de un gasto",
    ("contabilidad-clasificar-concepto", "POST"): "Clasificó un concepto de ingreso",
    ("contabilidad-clasificar-orden", "POST"): "Clasificó una orden de compra",
    ("contabilidad-cierre-cerrar", "POST"): "Cerró un mes contable",
    ("contabilidad-cierre-reabrir", "POST"): "Reabrió un mes contable",
    ("contabilidad-pdf", "GET"): "Descargó el estado financiero en PDF",
    ("contabilidad-excel", "GET"): "Descargó el Excel de contabilidad",
    ("badge-insignia-list", "POST"): "Creó una insignia en el catálogo",
    ("badge-insignia-detail", "PATCH"): "Editó una insignia del catálogo",
    ("badge-insignia-imagen", "POST"): "Subió la imagen PNG de una insignia",
    ("badge-insignia-imagen", "DELETE"): "Quitó la imagen PNG de una insignia",
    ("badge-credencial-list", "POST"): "Emitió una insignia digital",
    ("badge-credencial-masivo", "POST"): "Emitió insignias digitales en lote",
    ("badge-credencial-revocar", "POST"): "Revocó una insignia digital",
    ("badge-credencial-pdf", "GET"): "Descargó el certificado PDF de una insignia",
    ("badge-credencial-excel", "GET"): "Descargó el Excel de insignias emitidas",
    ("curso-catalogo-list", "POST"): "Creó un curso o diplomado",
    ("curso-catalogo-detail", "PATCH"): "Editó un curso o diplomado",
    ("curso-catalogo-detail", "DELETE"): "Eliminó un curso o diplomado",
    ("curso-catalogo-publicar", "POST"): "Publicó u ocultó un curso",
    ("curso-catalogo-duplicar", "POST"): "Duplicó un curso o diplomado",
    (
        "curso-catalogo-liberar-vencidas",
        "POST",
    ): "Liberó fichas vencidas de un curso",
    ("curso-catalogo-modulos", "POST"): "Agregó un módulo a un curso",
    ("curso-catalogo-evaluaciones", "POST"): "Agregó una evaluación a un curso",
    ("curso-catalogo-avisos", "POST"): "Publicó un aviso en un curso",
    ("curso-catalogo-mensajes", "POST"): "Respondió en el foro de un curso",
    ("curso-catalogo-sesiones", "POST"): "Programó una sesión en un curso",
    ("curso-aviso-detail", "PATCH"): "Editó un aviso de curso",
    ("curso-aviso-detail", "DELETE"): "Eliminó un aviso de curso",
    ("curso-mensaje-detail", "DELETE"): "Eliminó un mensaje del foro de un curso",
    ("curso-sesion-detail", "PATCH"): "Editó una sesión de curso",
    ("curso-sesion-detail", "DELETE"): "Eliminó una sesión de curso",
    ("curso-sesion-lista", "POST"): "Pasó lista en una sesión de curso",
    ("curso-modulo-detail", "PATCH"): "Editó un módulo de curso",
    ("curso-modulo-detail", "DELETE"): "Eliminó un módulo de curso",
    ("curso-modulo-lecciones", "POST"): "Agregó una lección a un curso",
    ("curso-leccion-detail", "PATCH"): "Editó una lección de curso",
    ("curso-leccion-detail", "DELETE"): "Eliminó una lección de curso",
    ("curso-leccion-pdf", "POST"): "Subió el PDF de una lección",
    ("curso-leccion-pdf", "DELETE"): "Quitó el PDF de una lección",
    ("curso-leccion-materiales", "POST"): "Subió material a una lección",
    ("curso-material-detail", "PATCH"): "Editó material de una lección",
    ("curso-material-detail", "DELETE"): "Quitó material de una lección",
    ("curso-evaluacion-detail", "PATCH"): "Editó una evaluación de curso",
    ("curso-evaluacion-detail", "DELETE"): "Eliminó una evaluación de curso",
    ("curso-evaluacion-preguntas", "POST"): "Agregó una pregunta a una evaluación",
    ("curso-pregunta-detail", "PATCH"): "Editó una pregunta de evaluación",
    ("curso-pregunta-detail", "DELETE"): "Eliminó una pregunta de evaluación",
    ("curso-inscripcion-list", "POST"): "Inscribió manualmente a un alumno en un curso",
    (
        "curso-inscripcion-inscribir-masivo",
        "POST",
    ): "Inscribió por lote a alumnos en un curso",
    (
        "curso-inscripcion-liberar-vencidas",
        "POST",
    ): "Liberó fichas vencidas en cursos",
    (
        "curso-inscripcion-codigo-externo",
        "POST",
    ): "Generó código de recuperación para externo de cursos",
    ("curso-inscripcion-asistencia", "POST"): "Actualizó asistencia en un curso",
    ("curso-inscripcion-revisar-entrega", "POST"): "Revisó una entrega de curso",
    ("curso-inscripcion-completar", "POST"): "Concluyó manualmente un curso",
    ("curso-inscripcion-emitir-badge", "POST"): "Emitió la insignia de un curso",
    ("curso-inscripcion-cancelar", "POST"): "Canceló una inscripción de curso",
    ("curso-inscripcion-constancia", "GET"): "Descargó constancia PDF de curso",
    ("curso-inscripcion-excel", "GET"): "Descargó el Excel de inscritos en cursos",
    ("admin:login", "POST"): "Entró al panel avanzado",
}
# No cambian nada, o ya se anotan aparte (la entrada, varios pagos, la cuenta).
SIN_ANOTAR = {
    "login",
    "refresh",
    "documento-vista-previa",
    "oficio-vista-previa",
    "gestion-tipo-vista-previa",
    "gestion-tipo-vista-previa-pdf",
    "gestion-alumno-padron-vista-previa",
    "gestion-alumno-cambiar-carrera",  # se anota aparte, con la que tenían antes
    "adeudo-a-varios-vista-previa",
    "adeudo-fichas",
    "admin:logout",
    "ficha-varios",
    "pagos-cuenta-de-banco",
    "ficha-importar",
    "portal-codigo",
    "portal-entrar",
    "portal-contrasena",
    "portal-salir",
    "solicitud-alumno-hojas",
    "atencion-mis-casos",
    "atencion-responder-mio",
    "portal-reportar-falla",
    "ae-portal-inscribirse",
    "ae-portal-cancelar",
    "ae-portal-constancia",
    "ae-portal-programa",
    "badge-publico-verificar-archivo",
    "curso-publico-registro",
    "curso-publico-entrar",
    "curso-publico-recuperar-codigo",
    "curso-publico-restablecer",
    "curso-aula-salir",
    "curso-aula-inscribirse",
    "curso-aula-completar-leccion",
    "curso-aula-intentar-evaluacion",
    "curso-aula-entrega",
    "curso-aula-cambiar-contrasena",
    "curso-aula-regenerar-ficha",
    "curso-aula-mensajes",
    "curso-aula-mensaje-borrar",
}
# Sacan muchos datos de una vez.
LECTURAS = {
    "reporte-excel",
    "cuenta-excel",
    "cuenta-cuotas",
    "ficha-machote",
    "pagos-auditoria",
    "capacitacion-excel",
    "tablero-informe",
    "ae-avance-excel",
    "ae-rezago-excel",
    "ae-liberacion-pdf",
    "oficio-pdf",
    "oficio-docx",
    "oficio-excel",
    "minuta-pdf",
    "acuerdo-excel",
    "reserva-pdf",
    "reserva-excel",
    "contabilidad-pdf",
    "contabilidad-excel",
    "badge-credencial-pdf",
    "badge-credencial-excel",
    "curso-inscripcion-constancia",
    "curso-inscripcion-excel",
}
# Abren los datos de una persona: queda quién los vio.
# shortcut: las listas y las búsquedas también traen nombres y no se anotan; hacerlo si
# lo pide el documento de seguridad.
CONSULTAS = {
    "alumno-detail": "Vio los datos de un alumno",
    "expediente-alumno": "Vio el expediente de un alumno",
    "pagos-alumno": "Vio los datos de un alumno",
    "empleado-detail": "Vio los datos de un empleado",
    "pagos-historial": "Vio lo que ha pagado una persona",
    "cuenta-detail": "Vio lo que debe un alumno",
    "cuenta-pdf": "Abrió el estado de cuenta de un alumno",
    "ficha-detail": "Vio una ficha de pago",
    "documento-detail": "Vio un documento",
    "documento-pdf": "Abrió el PDF de un documento",
    "solicitud-alumno-detail": "Vio lo que pidió un alumno en línea",
    "peticion-detail": "Vio una petición sobre datos personales",
    "atencion-caso-detail": "Vio un caso de atención",
}
OCULTOS = {"password", "csrfmiddlewaretoken", "foto"}  # una foto son miles de letras
NOMBRES = (
    *("folio", "referencia", "codigo", "username", "nombre", "etiqueta", "cargo"),
    "docente_nombre",
)


def _recortar(texto: str, largo: int) -> str:
    # Postgres no guarda NUL ni medio emoji en un texto.
    texto = texto.replace("\x00", "").encode(errors="replace").decode()
    return texto if len(texto) <= largo else texto[: largo - 1] + "…"


def _ip(request) -> str | None:
    """La IP con que se cuentan los intentos; vacía si el proxy manda otra cosa."""
    try:
        return str(ipaddress.ip_address(BaseThrottle().get_ident(request)))
    except ValueError:
        return None


def anotar(usuario: str, accion: str, objeto="", detalle="", request=None) -> None:
    """Agrega un renglón a la bitácora."""
    Evento.objects.create(
        usuario=usuario,
        ip=_ip(request) if request else None,
        accion=_recortar(accion, 80),
        objeto=_recortar(str(objeto or ""), 200),
        detalle=_recortar(detalle, 500),
    )


def _anotar_consulta(request, ruta, datos) -> None:
    """Quién vio los datos de quién, por su matrícula; una vez por hora."""
    datos = datos if isinstance(datos, dict) else {}
    persona = datos.get("alumno") or datos
    de_quien = (
        persona.get("matricula")
        or datos.get("identificador")  # el expediente, si es un empleado
        or next(iter(ruta.kwargs.values()), "")
    )
    visto = {
        "usuario": request.user.get_username(),
        "accion": CONSULTAS[ruta.view_name],
        "objeto": str(de_quien)[:200],
    }
    hace_una_hora = timezone.now() - timedelta(hours=1)
    if Evento.objects.filter(**visto, fecha__gte=hace_una_hora).exists():
        return
    Evento.objects.create(
        **visto,
        ip=_ip(request),
        detalle=str(datos.get("folio") or datos.get("referencia") or ""),
        consulta=True,
    )


def _objeto(kwargs: dict, datos) -> str:
    """A qué se le hizo: su folio o su nombre; si no, su número."""
    datos = datos if isinstance(datos, dict) else {}
    nombre = next((datos[n] for n in NOMBRES if datos.get(n)), "")
    return nombre or kwargs.get("folio") or kwargs.get("pk") or ""


def _lo_dado_primero(datos) -> dict:
    """Lo vacío o apagado, al final: la lista de permisos es larga y se recorta."""
    return {
        campo: _lo_dado_primero(valor) if isinstance(valor, dict) else valor
        for campo, valor in sorted(datos.items(), key=lambda par: not par[1])
    }


def _detalle(enviado) -> str:
    """Lo que se mandó cambiar, sin la contraseña."""
    if not hasattr(enviado, "items"):
        return ""
    return "; ".join(
        f"{campo}: {'(cambiada)' if campo in OCULTOS else valor}"
        for campo, valor in _lo_dado_primero(enviado).items()
    )


def _lo_enviado(api) -> str:
    """Nunca falla: el cambio ya se hizo y tiene que quedar anotado."""
    try:
        return _detalle(api.data)
    except Exception:  # noqa: BLE001 - lo que manda un atacante puede fallar de todo
        return "(no se pudo leer lo que se mandó)"


class BitacoraMiddleware:
    """Anota cada cambio aceptado (respuesta 2xx de la API, 302 del panel)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Deja pasar la petición y, si cambió algo, la anota."""
        respuesta = self.get_response(request)
        ruta = request.resolver_match
        if ruta is None or respuesta.status_code >= 400:
            return respuesta
        seguro = request.method in ("GET", "HEAD", "OPTIONS")
        if request.method == "GET" and ruta.view_name in CONSULTAS:
            if request.user.is_authenticated:
                _anotar_consulta(request, ruta, getattr(respuesta, "data", None))
            return respuesta
        if ruta.view_name in SIN_ANOTAR or (seguro and ruta.view_name not in LECTURAS):
            return respuesta
        if request.path.startswith("/admin/"):
            if respuesta.status_code == 302:
                accion = ACCIONES.get((ruta.view_name, "POST"), "Usó el panel avanzado")
                objeto = "" if ruta.view_name == "admin:login" else request.path
                anotar(request.user.get_username(), accion, objeto, request=request)
        elif request.path.startswith("/api/") and request.user.is_authenticated:
            metodo = request.method
            accion = ACCIONES.get(
                (ruta.view_name, metodo), f"{metodo} {ruta.view_name}"
            )
            api = (getattr(respuesta, "renderer_context", None) or {}).get("request")
            # Al crear basta el folio o el nombre: lo demás ya quedó guardado ahí.
            crea = metodo == "POST" and ruta.view_name.endswith(("-list", "-emitir"))
            if seguro:
                detalle = request.GET.urlencode()
            else:
                detalle = "" if crea or api is None else _lo_enviado(api)
            objeto = _objeto(ruta.kwargs, getattr(respuesta, "data", None))
            anotar(request.user.get_username(), accion, objeto, detalle, request)
        return respuesta
