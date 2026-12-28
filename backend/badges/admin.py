"""Registro administrativo de solo lectura para Insignia y Credencial."""

from django.contrib import admin

from .models import Credencial, Insignia


@admin.register(Insignia)
class InsigniaAdmin(admin.ModelAdmin):
    """Consulta básica del catálogo de insignias."""

    list_display = ("clave", "nombre", "tipo", "activa", "vigencia_dias", "creada")
    list_filter = ("activa", "tipo")
    search_fields = ("clave", "nombre", "etiquetas")
    readonly_fields = ("creada", "actualizada")


@admin.register(Credencial)
class CredencialAdmin(admin.ModelAdmin):
    """Consulta básica de credenciales emitidas (no se editan firmas)."""

    list_display = ("folio", "codigo", "insignia", "receptor_nombre", "emitida_en")
    list_filter = ("insignia",)
    search_fields = ("codigo", "receptor_nombre", "receptor_correo")
    readonly_fields = (
        "codigo",
        "sal_correo",
        "credencial_json",
        "jwt_firmado",
        "emitida_en",
    )
