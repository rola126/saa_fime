"""Prefijo de folio por tipo de documento (consecutivo independiente por área)."""

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("constancias", "0012_firmante_por_tipo"),
    ]

    operations = [
        migrations.AddField(
            model_name="tipodocumento",
            name="folio_prefijo",
            field=models.CharField(
                blank=True,
                help_text="Clave del área que expide, p. ej. CE (Control Escolar): el folio queda CE-2026-00001, con su propio consecutivo. Vacío = el general (SACAD). Los tipos con el mismo prefijo comparten consecutivo.",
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
