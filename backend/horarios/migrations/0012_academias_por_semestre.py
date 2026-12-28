"""Las academias son de un semestre, porque sus miembros cambian."""

from django.core.validators import RegexValidator
from django.db import migrations, models
from django.db.models.functions import Upper


class Migration(migrations.Migration):
    dependencies = [("horarios", "0011_academias")]

    operations = [
        # Las que ya había se agregaron el día anterior, para enero – junio de 2027.
        migrations.AddField(
            model_name="academia",
            name="periodo",
            field=models.CharField(
                default="2027-1",
                max_length=6,
                validators=[RegexValidator("^20\\d{2}-[12]$")],
            ),
            preserve_default=False,
        ),
        migrations.RemoveConstraint("academia", "academia_una_sola_vez"),
        migrations.AddConstraint(
            model_name="academia",
            constraint=models.UniqueConstraint(
                "periodo", Upper("nombre"), name="academia_una_por_semestre"
            ),
        ),
    ]
