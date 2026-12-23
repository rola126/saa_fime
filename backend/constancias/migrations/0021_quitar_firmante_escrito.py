"""El firmante ya está en el catálogo de puestos (0020)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0020_puestos"),
    ]

    operations = [
        migrations.RemoveField(model_name="tipodocumento", name="firmante_cargo"),
        migrations.RemoveField(model_name="tipodocumento", name="firmante_nombre"),
    ]
