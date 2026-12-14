from django.contrib import admin

from Aplicaciones.core.models import ConfiguracionEmpresa


@admin.register(ConfiguracionEmpresa)
class ConfiguracionEmpresaAdmin(admin.ModelAdmin):
    list_display = (
        'nombre_comercial',
        'ciudad',
        'telefono_whatsapp',
        'color_primario',
        'color_acento',
        'activo',
        'actualizado_en',
    )
    list_filter = ('activo', 'ciudad')
    search_fields = ('nombre_comercial', 'eslogan', 'ciudad', 'correo')
    fieldsets = (
        (
            'Identidad Comercial',
            {
                'fields': (
                    'nombre_comercial',
                    'eslogan',
                    'descripcion_corta',
                    'logo',
                    'activo',
                )
            },
        ),
        (
            'Contacto y Ubicación',
            {
                'fields': (
                    'telefono_whatsapp',
                    'correo',
                    'direccion',
                    'ciudad',
                )
            },
        ),
        (
            'Colores y Servicios',
            {
                'fields': (
                    'color_primario',
                    'color_acento',
                    'servicios_destacados',
                    'mostrar_boton_crm_header',
                )
            },
        ),
    )
