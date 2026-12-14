import os
import re

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from PIL import Image, UnidentifiedImageError

from Aplicaciones.core.models import ConfiguracionEmpresa
from Aplicaciones.crm.models import Actividad, Cotizacion, Etapa, Prospecto

User = get_user_model()

LOGO_MAX_BYTES = 2 * 1024 * 1024  # 2 MB
LOGO_EXTENSIONES_PERMITIDAS = {'.png', '.jpg', '.jpeg', '.webp'}
LOGO_FORMATOS_PILLOW = {'PNG', 'JPEG', 'WEBP'}


class ProspectoSeguimientoForm(forms.ModelForm):
    """Formulario rápido en la ficha del prospecto para actualizar etapa, seguimiento y valor."""

    class Meta:
        model = Prospecto
        fields = [
            'etapa',
            'fecha_proximo_seguimiento',
            'valor_estimado',
            'vendedor',
        ]
        widgets = {
            'etapa': forms.Select(attrs={'class': 'form-select'}),
            'fecha_proximo_seguimiento': forms.DateInput(
                format='%Y-%m-%d',
                attrs={'class': 'form-control', 'type': 'date'},
            ),
            'valor_estimado': forms.NumberInput(
                attrs={'class': 'form-control', 'step': '0.01', 'min': '0'},
            ),
            'vendedor': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['etapa'].queryset = Etapa.objects.all()
        if usuario and (usuario.is_superuser or usuario.is_staff):
            self.fields['vendedor'].queryset = User.objects.filter(is_active=True).order_by('username')
            self.fields['vendedor'].empty_label = 'Sin asignar'
        else:
            # Un vendedor regular no puede reasignar prospectos a otros vendedores
            self.fields.pop('vendedor', None)


class ProspectoCrearForm(forms.ModelForm):
    """Formulario interno del CRM para registrar un prospecto manualmente."""

    class Meta:
        model = Prospecto
        fields = [
            'nombre',
            'telefono',
            'correo',
            'ciudad',
            'servicio_interes',
            'medidas_o_detalle',
            'valor_estimado',
            'etapa',
            'fecha_proximo_seguimiento',
            'origen',
            'vendedor',
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nombre del cliente'}),
            'telefono': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '099 000 0000'}),
            'correo': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Opcional'}),
            'ciudad': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Ambato'}),
            'servicio_interes': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Servicio o producto'}),
            'medidas_o_detalle': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'valor_estimado': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'etapa': forms.Select(attrs={'class': 'form-select'}),
            'fecha_proximo_seguimiento': forms.DateInput(
                format='%Y-%m-%d',
                attrs={'class': 'form-control', 'type': 'date'},
            ),
            'origen': forms.Select(attrs={'class': 'form-select'}),
            'vendedor': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, usuario=None, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['etapa'].queryset = Etapa.objects.all()
        primera_etapa = Etapa.objects.first()
        if primera_etapa and not self.initial.get('etapa'):
            self.fields['etapa'].initial = primera_etapa
        if empresa and not self.initial.get('ciudad'):
            self.fields['ciudad'].initial = empresa.ciudad
        if usuario and (usuario.is_superuser or usuario.is_staff):
            self.fields['vendedor'].queryset = User.objects.filter(is_active=True).order_by('username')
            self.fields['vendedor'].empty_label = 'Sin asignar'
        else:
            self.fields.pop('vendedor', None)


class ActividadForm(forms.ModelForm):
    """Formulario para registrar una actividad en el timeline del prospecto."""

    class Meta:
        model = Actividad
        fields = ['tipo', 'descripcion']
        widgets = {
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Detalla lo conversado, acuerdos, medidas tomadas o siguiente paso...',
            }),
        }


class CotizacionForm(forms.ModelForm):
    """Encabezado, tratamiento de IVA y condiciones comerciales de la cotización."""

    class Meta:
        model = Cotizacion
        fields = ['fecha', 'validez_dias', 'porcentaje_anticipo', 'tipo_iva', 'estado', 'notas_condiciones']
        widgets = {
            'fecha': forms.DateInput(
                format='%Y-%m-%d',
                attrs={'class': 'form-control', 'type': 'date'},
            ),
            'validez_dias': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'max': '365'}),
            'porcentaje_anticipo': forms.TextInput(
                attrs={'class': 'form-control', 'inputmode': 'decimal', 'id': 'id_porcentaje_anticipo'},
            ),
            'tipo_iva': forms.Select(attrs={'class': 'form-select', 'id': 'id_tipo_iva'}),
            'estado': forms.Select(attrs={'class': 'form-select', 'id': 'id_estado'}),
            'notas_condiciones': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        if args and args[0] is not None:
            data = args[0].copy()
            if 'porcentaje_anticipo' in data and isinstance(data['porcentaje_anticipo'], str):
                data['porcentaje_anticipo'] = data['porcentaje_anticipo'].strip().replace(',', '.')
            args = (data,) + args[1:]
        elif kwargs.get('data') is not None:
            data = kwargs['data'].copy()
            if 'porcentaje_anticipo' in data and isinstance(data['porcentaje_anticipo'], str):
                data['porcentaje_anticipo'] = data['porcentaje_anticipo'].strip().replace(',', '.')
            kwargs['data'] = data

        super().__init__(*args, **kwargs)
        self.fields['tipo_iva'].required = False
        self.fields['estado'].required = False
        self.fields['estado'].choices = [
            (Cotizacion.ESTADO_ENVIADA, 'Enviada'),
            (Cotizacion.ESTADO_BORRADOR, 'Borrador'),
        ]

    def clean_tipo_iva(self):
        return self.cleaned_data.get('tipo_iva') or Cotizacion.IVA_SIN_IVA

    def clean_estado(self):
        return self.cleaned_data.get('estado') or Cotizacion.ESTADO_ENVIADA


class ConfiguracionEmpresaForm(forms.ModelForm):
    """Formulario de configuración de marca, contacto, colores y logo."""

    class Meta:
        model = ConfiguracionEmpresa
        fields = [
            'nombre_comercial',
            'eslogan',
            'descripcion_corta',
            'telefono_whatsapp',
            'correo',
            'direccion',
            'ciudad',
            'color_primario',
            'color_acento',
            'logo',
            'servicios_destacados',
            'mostrar_boton_crm_header',
        ]
        widgets = {
            'nombre_comercial': forms.TextInput(attrs={'class': 'form-control'}),
            'eslogan': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion_corta': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'telefono_whatsapp': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '593999999999'}),
            'correo': forms.EmailInput(attrs={'class': 'form-control'}),
            'direccion': forms.TextInput(attrs={'class': 'form-control'}),
            'ciudad': forms.TextInput(attrs={'class': 'form-control'}),
            'color_primario': forms.TextInput(
                attrs={'type': 'color', 'class': 'form-control form-control-color w-100'},
            ),
            'color_acento': forms.TextInput(
                attrs={'type': 'color', 'class': 'form-control form-control-color w-100'},
            ),
            'logo': forms.ClearableFileInput(
                attrs={'class': 'form-control', 'accept': 'image/png,image/jpeg,image/webp'},
            ),
            'servicios_destacados': forms.Textarea(attrs={'class': 'form-control', 'rows': 5}),
            'mostrar_boton_crm_header': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean_telefono_whatsapp(self):
        telefono = re.sub(r'\D+', '', self.cleaned_data.get('telefono_whatsapp') or '')
        if not re.fullmatch(r'[0-9]{10,15}', telefono):
            raise ValidationError(
                'Ingresa solo dígitos en formato internacional sin +, por ejemplo 593999999999.'
            )
        return telefono

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if not logo or not isinstance(logo, UploadedFile):
            return logo

        if logo.size > LOGO_MAX_BYTES:
            raise ValidationError('El logo no puede superar los 2 MB.')

        _, ext = os.path.splitext((logo.name or '').lower())
        if ext not in LOGO_EXTENSIONES_PERMITIDAS:
            raise ValidationError('Formato no permitido. Sube una imagen PNG, JPG o WEBP.')

        try:
            with Image.open(logo) as img:
                formato = (img.format or '').upper()
                img.verify()
        except (UnidentifiedImageError, OSError, ValueError):
            raise ValidationError('El archivo seleccionado no es una imagen válida (PNG, JPG o WEBP).')
        finally:
            logo.seek(0)

        if formato not in LOGO_FORMATOS_PILLOW:
            raise ValidationError('Formato de imagen no válido. Solo se permiten archivos PNG, JPG o WEBP.')

        return logo


class EtapaForm(forms.ModelForm):
    """Formulario para crear o editar una etapa del embudo comercial."""

    class Meta:
        model = Etapa
        fields = ['nombre', 'orden', 'color_badge', 'es_ganada', 'es_perdida']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control form-control-sm'}),
            'orden': forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'min': '1'}),
            'color_badge': forms.TextInput(
                attrs={'type': 'color', 'class': 'form-control form-control-color form-control-sm'},
            ),
            'es_ganada': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'es_perdida': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('es_ganada') and cleaned.get('es_perdida'):
            raise ValidationError('Una etapa no puede marcarse como ganada y perdida al mismo tiempo.')
        return cleaned
