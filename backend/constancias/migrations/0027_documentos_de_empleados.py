"""Documentos para empleados (constancia laboral) y documentos sin validación."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('constancias', '0026_empleados'),
    ]

    operations = [
        migrations.AddField(
            model_name='documento',
            name='con_validacion',
            field=models.BooleanField(default=True, editable=False),
        ),
        migrations.AddField(
            model_name='documento',
            name='empleado',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='documentos', to='constancias.empleado'),
        ),
        migrations.AddField(
            model_name='permisos',
            name='empleados',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='tipodocumento',
            name='lleva_validacion',
            field=models.BooleanField(default=True, help_text='Apagado, la hoja sale sin el recuadro de validación y se firma a mano.', verbose_name='lleva validación (QR y código)'),
        ),
        migrations.AddField(
            model_name='tipodocumento',
            name='para_empleados',
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AlterField(
            model_name='documento',
            name='alumno',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='constancias.alumno'),
        ),
    ]
