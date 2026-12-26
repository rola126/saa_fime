"""El panel ``/admin/`` también pide el código de la app."""

from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm

from . import segundo_paso
from .models import SegundoPaso
from .views import CODIGO_MALO


class EntradaForm(AdminAuthenticationForm):
    """La entrada de siempre, con el código de la app."""

    codigo = forms.CharField(
        label="Código de tu app",
        max_length=10,
        required=False,
        widget=forms.TextInput(
            attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}
        ),
    )

    def clean(self):
        """Comprueba la contraseña y después el código."""
        datos = super().clean()
        usuario = self.get_user()
        if usuario is None:
            return datos
        if not SegundoPaso.objects.filter(usuario=usuario, ultimo__gt=0).exists():
            msg = "Entra primero al sistema para configurar tu app de códigos."
            raise forms.ValidationError(msg)
        try:
            if not segundo_paso.comprobar(usuario, datos.get("codigo", "")):
                raise forms.ValidationError(CODIGO_MALO)
        except segundo_paso.DemasiadosCodigosError as error:
            msg = "Demasiados códigos equivocados. Prueba de nuevo en 1 hora."
            raise forms.ValidationError(msg) from error
        return datos


admin.site.login_form = EntradaForm
admin.site.login_template = "acceso/entrada_admin.html"
