"""Backfill de firmantes existentes y siembra de 5 machotes institucionales."""

from django.db import migrations

PLANTILLAS_INICIALES = (
    {
        "nombre": "Oficio general libre",
        "descripcion": "Estructura formal base para cualquier comunicado o solicitud.",
        "orden": 1,
        "asunto": "Asunto del oficio",
        "destinatario": "",
        "cargo_destinatario": "",
        "dependencia": "",
        "cuerpo": (
            "[sangria] Por medio de la presente le envío un cordial saludo y, a la "
            "vez, me permito informarle / solicitarle lo siguiente:\n\n"
            "[sangria] (Escribe aquí el detalle del oficio. Usa la barra de formato "
            "para agregar negritas, listas o tablas.)\n\n"
            "[sangria] Sin más por el momento, agradezco de antemano las atenciones "
            "que se sirva brindar a la presente."
        ),
        "con_copia": "Archivo / Minutario.",
        "incluir_lema": True,
        "con_validacion": False,
        "firmantes_base": [],
    },
    {
        "nombre": "Solicitud con visto bueno",
        "descripcion": "Solicitud con firma del responsable y Vo. Bo. de Dirección.",
        "orden": 2,
        "asunto": "Solicitud de apoyo",
        "destinatario": "",
        "cargo_destinatario": "",
        "dependencia": "Universidad Autónoma de Coahuila",
        "cuerpo": (
            "[sangria] Por medio del presente le solicito de la manera más atenta "
            "su valioso apoyo para:\n\n"
            "- **Concepto:** (describir lo que se solicita)\n"
            "- **Fecha requerida:** (día, mes y año)\n"
            "- **Justificación:** (motivo institucional)\n\n"
            "[sangria] Agradeciendo de antemano su favorable respuesta, quedo a "
            "sus apreciables órdenes."
        ),
        "con_copia": "Archivo / Minutario.",
        "incluir_lema": True,
        "con_validacion": False,
        "firmantes_base": [
            {
                "encabezado": "Solicita",
                "puesto": None,
                "nombre": "Nombre del solicitante",
                "cargo": "Coordinación / Área solicitante",
                "usar_firma_digital": False,
            },
            {
                "encabezado": "Vo. Bo.",
                "puesto": None,
                "nombre": "Nombre de Dirección",
                "cargo": "Dirección de la Facultad",
                "usar_firma_digital": False,
            },
        ],
    },
    {
        "nombre": "Oficio de comisión de evento",
        "descripcion": "Incluye tabla de integrantes y espacio para 3 firmas.",
        "orden": 3,
        "asunto": "Comisión para evento académico",
        "destinatario": "",
        "cargo_destinatario": "",
        "dependencia": "Facultad de Ingeniería Mecánica y Eléctrica",
        "cuerpo": (
            "[sangria] Por medio de la presente se hace constar la integración de "
            "la comisión encargada de organizar y dar seguimiento al siguiente "
            "evento académico:\n\n"
            "## Integrantes y responsabilidades\n\n"
            "| Integrante | Rol | Horario |\n"
            "| --- | --- | --- |\n"
            "| Integrante 1 | Coordinación general | 08:00 a 14:00 |\n"
            "| Integrante 2 | Logística y registro | 08:00 a 14:00 |\n"
            "| Integrante 3 | Evaluación y cierre | 10:00 a 16:00 |\n\n"
            "[sangria] Se extiende la presente para los fines académicos y "
            "administrativos a que haya lugar."
        ),
        "con_copia": "Archivo / Minutario.",
        "incluir_lema": True,
        "con_validacion": False,
        "firmantes_base": [
            {
                "encabezado": "Por la Comisión Organizadora",
                "puesto": None,
                "nombre": "Nombre integrante 1",
                "cargo": "Coordinación del evento",
                "usar_firma_digital": False,
            },
            {
                "encabezado": "Por la Comisión Organizadora",
                "puesto": None,
                "nombre": "Nombre integrante 2",
                "cargo": "Logística y registro",
                "usar_firma_digital": False,
            },
            {
                "encabezado": "Vo. Bo.",
                "puesto": None,
                "nombre": "Nombre integrante 3",
                "cargo": "Secretaría Académica",
                "usar_firma_digital": False,
            },
        ],
    },
    {
        "nombre": "Invitación a sinodal o jurado",
        "descripcion": "Invitación formal con datos del sustentante, fecha y sede.",
        "orden": 4,
        "asunto": "Invitación como sinodal",
        "destinatario": "",
        "cargo_destinatario": "Docente / Especialista",
        "dependencia": "Facultad de Ingeniería Mecánica y Eléctrica",
        "cuerpo": (
            "[sangria] Por medio de la presente me permito extenderle una cordial "
            "invitación para participar como **sinodal** en el acto protocolario "
            "con los siguientes datos:\n\n"
            "- **Sustentante:** (nombre completo)\n"
            "- **Programa / Trabajo:** (nombre del proyecto o examen)\n"
            "- **Fecha y hora:** (día, mes, año y hora)\n"
            "- **Lugar:** (auditorio o sala)\n\n"
            "[sangria] Agradecemos confirmar su disponibilidad a la brevedad "
            "posible."
        ),
        "con_copia": "Control Escolar.\nArchivo / Minutario.",
        "incluir_lema": True,
        "con_validacion": False,
        "firmantes_base": [],
    },
    {
        "nombre": "Circular interna",
        "descripcion": "Comunicado para personal docente y administrativo.",
        "orden": 5,
        "asunto": "Circular informativa",
        "destinatario": "A todo el personal docente y administrativo",
        "cargo_destinatario": "Facultad de Ingeniería Mecánica y Eléctrica",
        "dependencia": "Presente",
        "cuerpo": (
            "[sangria] Por medio de la presente circular se hace de su "
            "conocimiento las siguientes disposiciones:\n\n"
            "1. (Primer punto o indicación general.)\n"
            "2. (Segundo punto o fecha límite.)\n"
            "3. (Contacto o área responsable para dudas.)\n\n"
            "[sangria] Agradecemos su puntual atención y colaboración."
        ),
        "con_copia": "Archivo / Minutario.",
        "incluir_lema": True,
        "con_validacion": False,
        "firmantes_base": [],
    },
)


def migrar_y_sembrar(apps, schema_editor):
    """Pasa firmantes legacy a OficioFirmante y siembra 5 machotes iniciales."""
    Oficio = apps.get_model("oficios", "Oficio")
    OficioFirmante = apps.get_model("oficios", "OficioFirmante")
    PlantillaOficio = apps.get_model("oficios", "PlantillaOficio")

    for oficio in Oficio.objects.select_related("firmante").iterator():
        if oficio.firmantes.exists():
            continue
        tiene_dato = (
            oficio.firmante_id or oficio.firmante_nombre or oficio.firmante_cargo
        )
        if not tiene_dato:
            continue
        nombre = oficio.firmante_nombre or (
            oficio.firmante.nombre if oficio.firmante else ""
        )
        cargo = oficio.firmante_cargo or (
            oficio.firmante.cargo if oficio.firmante else ""
        )
        OficioFirmante.objects.create(
            oficio=oficio,
            orden=1,
            encabezado="",
            puesto=oficio.firmante,
            nombre=nombre or cargo or "Firmante",
            cargo=cargo,
            usar_firma_digital=False,
        )

    for data in PLANTILLAS_INICIALES:
        PlantillaOficio.objects.get_or_create(
            nombre=data["nombre"],
            defaults={k: v for k, v in data.items() if k != "nombre"},
        )


def revertir(apps, schema_editor):
    """Elimina solo las plantillas semilla."""
    PlantillaOficio = apps.get_model("oficios", "PlantillaOficio")
    nombres = [p["nombre"] for p in PLANTILLAS_INICIALES]
    PlantillaOficio.objects.filter(nombre__in=nombres).delete()


class Migration(migrations.Migration):
    """Backfill de OficioFirmante y plantillas base de oficios."""

    dependencies = [
        ("oficios", "0003_redactor_firmantes_plantillas"),
    ]

    operations = [
        migrations.RunPython(migrar_y_sembrar, revertir),
    ]
