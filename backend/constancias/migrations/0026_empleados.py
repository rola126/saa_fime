"""Empleados de la Facultad (se cargan con el machote de Excel)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('constancias', '0025_permisos_por_usuario'),
    ]

    operations = [
        migrations.CreateModel(
            name='Empleado',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('expediente', models.CharField(max_length=20, unique=True)),
                ('nombre', models.CharField(max_length=200)),
                ('fecha_ingreso', models.DateField(blank=True, null=True, verbose_name='fecha de ingreso')),
                ('fecha_relacion_laboral', models.DateField(blank=True, null=True, verbose_name='inicio de relación laboral')),
                ('puesto', models.CharField(blank=True, max_length=200)),
            ],
            options={
                'ordering': ['nombre'],
            },
        ),
    ]
