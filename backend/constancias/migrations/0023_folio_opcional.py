"""Ya no hay folio «general»: un tipo sin prefijo emite documentos sin folio.

Lo ya emitido conserva su folio.
"""

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0022_nombre_de_tipo_emitido"),
    ]

    operations = [
        migrations.AlterField(
            model_name="documento",
            name="folio",
            field=models.CharField(
                editable=False, max_length=30, null=True, unique=True
            ),
        ),
        migrations.AlterField(
            model_name="tipodocumento",
            name="folio_prefijo",
            field=models.CharField(
                blank=True,
                help_text="Clave del área que expide, p. ej. CE: el folio queda "
                "CE-2026-00001, con su propio consecutivo. Vacío = los documentos salen "
                "sin folio. Los tipos con el mismo prefijo comparten consecutivo.",
                max_length=15,
                validators=[
                    django.core.validators.RegexValidator(
                        "^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$",
                        "Solo letras, números y guiones, sin espacios (ej. CE).",
                    )
                ],
                verbose_name="prefijo del folio",
            ),
        ),
    ]
