"""«Docentes» se separa de «Materias y horarios»: cada quien conserva lo que veía."""

from django.db import migrations, models


def repartir(apps, schema_editor):
    """Entrar a Materias es ya ver lo de todos; a Docentes entra quien entraba."""

    def ve_todo(x):
        return x.usa_horarios and (x.ve_horarios or x.arma_horarios)

    for p in apps.get_model("constancias", "Permisos").objects.all():
        grupos, quitados = list(p.grupos.all()), set(p.quitados)

        def tiene(campo, p=p, grupos=grupos, quitados=frozenset(quitados)):
            return campo not in quitados and any(getattr(x, campo) for x in (p, *grupos))

        antes = tiene("usa_horarios") and (
            tiene("ve_horarios") or tiene("arma_horarios")
        )
        lo_da = any(ve_todo(g) for g in grupos)
        for viejo, nuevo in (
            ("usa_horarios", "usa_docentes"),
            ("ve_horarios", "ve_docentes"),
            ("arma_horarios", "coordina_docentes"),
        ):
            if viejo in quitados:
                quitados.add(nuevo)
        quitados -= {"usa_horarios", "ve_horarios"}
        if lo_da and not antes:
            quitados.add("usa_horarios")
        p.quitados = sorted(quitados)
        p.usa_docentes, p.coordina_docentes = p.usa_horarios, p.arma_horarios
        p.usa_horarios = antes and not lo_da
        p.save()
    for g in apps.get_model("constancias", "GrupoPermisos").objects.all():
        g.usa_docentes, g.coordina_docentes = g.usa_horarios, g.arma_horarios
        g.usa_horarios = ve_todo(g)
        g.save()


MODELOS = ("grupopermisos", "permisos")


class Migration(migrations.Migration):
    dependencies = [("constancias", "0059_lleva_alumnos")]

    operations = [
        *(
            migrations.AddField(modelo, campo, models.BooleanField(default=False))
            for modelo in MODELOS
            for campo in ("usa_docentes", "coordina_docentes")
        ),
        migrations.RunPython(repartir, migrations.RunPython.noop),
        *(
            migrations.RenameField(modelo, "ve_horarios", "ve_docentes")
            for modelo in MODELOS
        ),
    ]
