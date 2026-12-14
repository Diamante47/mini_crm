from django.contrib import admin

from Aplicaciones.crm.models import (
    Actividad,
    Cotizacion,
    Etapa,
    ItemCotizacion,
    Prospecto,
)


@admin.register(Etapa)
class EtapaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'orden', 'color_badge', 'es_ganada', 'es_perdida')
    list_editable = ('orden', 'color_badge', 'es_ganada', 'es_perdida')
    ordering = ('orden',)


class ActividadInline(admin.TabularInline):
    model = Actividad
    extra = 0
    fields = ('tipo', 'usuario', 'descripcion', 'creado_en')
    readonly_fields = ('creado_en',)


@admin.register(Prospecto)
class ProspectoAdmin(admin.ModelAdmin):
    list_display = (
        'nombre',
        'telefono',
        'ciudad',
        'servicio_interes',
        'etapa',
        'vendedor',
        'valor_estimado',
        'fecha_proximo_seguimiento',
        'origen',
    )
    list_filter = ('etapa', 'origen', 'vendedor', 'ciudad')
    search_fields = ('nombre', 'telefono', 'correo', 'servicio_interes', 'ciudad')
    date_hierarchy = 'creado_en'
    readonly_fields = ('ultimo_cambio_etapa',)
    inlines = [ActividadInline]


@admin.register(Actividad)
class ActividadAdmin(admin.ModelAdmin):
    list_display = ('prospecto', 'tipo', 'usuario', 'creado_en')
    list_filter = ('tipo', 'usuario')
    search_fields = ('prospecto__nombre', 'descripcion')


class ItemCotizacionInline(admin.TabularInline):
    model = ItemCotizacion
    extra = 1
    fields = ('descripcion', 'cantidad', 'precio_unitario', 'subtotal')
    readonly_fields = ('subtotal',)


@admin.register(Cotizacion)
class CotizacionAdmin(admin.ModelAdmin):
    list_display = (
        'numero_correlativo',
        'prospecto',
        'estado',
        'fecha',
        'validez_dias',
        'porcentaje_anticipo',
        'tipo_iva',
        'iva_monto',
        'total',
    )
    list_filter = ('estado', 'fecha', 'tipo_iva')
    search_fields = ('numero_correlativo', 'prospecto__nombre')
    readonly_fields = ('numero_correlativo', 'token_publico', 'subtotal', 'iva_monto', 'total')
    inlines = [ItemCotizacionInline]
