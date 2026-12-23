"""Un solo perfil: los permisos se guardan y se quitan usuario por usuario."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('constancias', '0024_perfiles'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveField(
            model_name='perfil',
            name='documentos',
        ),
        migrations.CreateModel(
            name='Permisos',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('todos_los_documentos', models.BooleanField(default=True)),
                ('puede_cancelar', models.BooleanField(default=True)),
                ('ve_todo', models.BooleanField(default=True)),
                ('ve_reportes', models.BooleanField(default=True)),
                ('documentos', models.ManyToManyField(blank=True, related_name='+', to='constancias.tipodocumento')),
                ('usuario', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='permisos', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name_plural': 'permisos',
            },
        ),
        migrations.DeleteModel(
            name='Acceso',
        ),
        migrations.DeleteModel(
            name='Perfil',
        ),
    ]
