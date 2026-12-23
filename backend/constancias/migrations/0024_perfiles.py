"""Perfiles de usuario con sus permisos, y quién canceló cada documento."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def sembrar(apps, schema_editor):
    """Los dos perfiles de arranque; el administrador los ajusta en la app."""
    Perfil = apps.get_model("constancias", "Perfil")
    # Lo que ya hacían las secretarias: todos los documentos y solo ven los suyos.
    Perfil.objects.create(
        nombre="Secretaria", todos_los_documentos=True, predeterminado=True
    )
    # Qué emite lo marca el administrador.
    Perfil.objects.create(
        nombre="Directivo", puede_cancelar=True, ve_todo=True, ve_reportes=True
    )


class Migration(migrations.Migration):

    dependencies = [
        ('constancias', '0023_folio_opcional'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='documento',
            name='cancelado_por',
            field=models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.CreateModel(
            name='Perfil',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=60, unique=True)),
                ('todos_los_documentos', models.BooleanField(default=False)),
                ('puede_cancelar', models.BooleanField(default=False)),
                ('ve_todo', models.BooleanField(default=False)),
                ('ve_reportes', models.BooleanField(default=False)),
                ('predeterminado', models.BooleanField(default=False, editable=False)),
                ('documentos', models.ManyToManyField(blank=True, related_name='perfiles', to='constancias.tipodocumento')),
            ],
            options={
                'verbose_name_plural': 'perfiles',
                'ordering': ['id'],
            },
        ),
        migrations.CreateModel(
            name='Acceso',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('usuario', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='acceso', to=settings.AUTH_USER_MODEL)),
                ('perfil', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='accesos', to='constancias.perfil')),
            ],
        ),
        migrations.RunPython(sembrar, migrations.RunPython.noop),
    ]
