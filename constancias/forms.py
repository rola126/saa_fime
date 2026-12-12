from django import forms

from .models import Alumno, Documento, TipoDocumento


class EmitirForm(forms.Form):
    matricula = forms.CharField(max_length=20)
    nombre = forms.CharField(max_length=200)
    carrera = forms.CharField(max_length=200)
    semestre = forms.CharField(max_length=30, required=False)
    promedio = forms.DecimalField(max_digits=5, decimal_places=2, required=False)
    tipo = forms.ModelChoiceField(TipoDocumento.objects.filter(activo=True))
    periodo = forms.CharField(max_length=60, required=False, help_text="Ej. Ago-Dic 2026")
    estado_pago = forms.ChoiceField(choices=Documento.Pago.choices)
    monto = forms.DecimalField(max_digits=8, decimal_places=2, required=False, min_value=0)
    recibo = forms.CharField(max_length=60, required=False)
    observaciones = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)

    def clean(self):
        c = super().clean()
        if c.get("estado_pago") == Documento.Pago.PAGADO and not c.get("recibo"):
            self.add_error("recibo", "Indica el folio de recibo si el documento está pagado.")
        if c.get("estado_pago") == Documento.Pago.BECA:
            c["monto"] = 0
        return c


class PagoForm(forms.ModelForm):
    class Meta:
        model = Documento
        fields = ["estado_pago", "monto", "recibo", "observaciones"]
        widgets = {"observaciones": forms.Textarea(attrs={"rows": 2})}


def guardar_alumno(c):
    alumno, _ = Alumno.objects.update_or_create(
        matricula=c["matricula"].strip(),
        defaults=dict(nombre=c["nombre"].strip().upper(), carrera=c["carrera"].strip(),
                      semestre=c.get("semestre", ""), promedio=c.get("promedio")))
    return alumno
