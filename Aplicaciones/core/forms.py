import re
import time

from django import forms
from django.core.exceptions import ValidationError
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner

from Aplicaciones.crm.models import Prospecto

TIME_TRAP_SALT = 'mini-crm-landing-time-trap'
TIME_TRAP_MIN_SECONDS = 2.0
TIME_TRAP_MAX_AGE_SECONDS = 7200  # 2 horas

_CONTROL_CHARS_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_URL_IN_NAME_RE = re.compile(r'(https?://|www\.)', re.IGNORECASE)
_EC_PHONE_RE = re.compile(r'^(?:09\d{8}|0[2-7]\d{7}|9\d{8}|593(?:9\d{8}|[2-7]\d{7}))$')


def limpiar_texto_entrada(valor, *, permitir_saltos=False):
    """Elimina caracteres de control y espacios sobrantes de una entrada de texto."""
    texto = _CONTROL_CHARS_RE.sub('', valor or '')
    if permitir_saltos:
        lineas = [re.sub(r'[ \t]+', ' ', linea).strip() for linea in texto.splitlines()]
        return '\n'.join(lineas).strip()
    return re.sub(r'\s+', ' ', texto).strip()


def generar_token_tiempo(timestamp=None):
    """Genera un token firmado con la marca de tiempo de carga del formulario."""
    ts = time.time() if timestamp is None else float(timestamp)
    signer = TimestampSigner(salt=TIME_TRAP_SALT)
    return signer.sign(f'{ts:.3f}')


def validar_token_tiempo(token, min_seconds=TIME_TRAP_MIN_SECONDS, max_age=TIME_TRAP_MAX_AGE_SECONDS):
    """Valida firma, vigencia (< 2 horas) y tiempo mínimo de llenado (>= 2 segundos)."""
    if not token or not isinstance(token, str):
        return False
    signer = TimestampSigner(salt=TIME_TRAP_SALT)
    try:
        raw_ts = signer.unsign(token.strip(), max_age=max_age)
        transcurrido = time.time() - float(raw_ts)
    except (BadSignature, SignatureExpired, ValueError, TypeError):
        return False
    return min_seconds <= transcurrido <= max_age


class SolicitudCotizacionForm(forms.ModelForm):
    """Formulario público de captación de prospectos desde la landing."""

    sitio_web_ref = forms.CharField(
        required=False,
        label='',
        max_length=120,
        widget=forms.TextInput(attrs={
            'class': 'campo-trampa-input',
            'tabindex': '-1',
            'autocomplete': 'off',
            'aria-hidden': 'true',
        }),
    )
    tiempo_firma = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
    )
    servicio_interes = forms.CharField(
        label='Servicio de interés',
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ej. Cocina integral en melamina RH',
            'maxlength': '200',
        }),
    )

    class Meta:
        model = Prospecto
        fields = [
            'nombre',
            'telefono',
            'correo',
            'ciudad',
            'servicio_interes',
            'medidas_o_detalle',
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Tu nombre completo',
                'autocomplete': 'name',
                'maxlength': '120',
            }),
            'telefono': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. 099 123 4567',
                'autocomplete': 'tel',
                'maxlength': '25',
            }),
            'correo': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'correo@ejemplo.com (opcional)',
                'autocomplete': 'email',
                'maxlength': '150',
            }),
            'ciudad': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ciudad o sector',
                'maxlength': '100',
            }),
            'medidas_o_detalle': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'maxlength': '1500',
                'placeholder': 'Cuéntanos medidas aproximadas, materiales deseados o horario sugerido para visita de medición...',
            }),
        }

    def __init__(self, *args, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['nombre'].max_length = 120
        self.fields['telefono'].max_length = 25
        self.fields['ciudad'].max_length = 100
        self.fields['correo'].required = False
        self.fields['correo'].max_length = 150
        self.fields['ciudad'].required = True
        self.fields['medidas_o_detalle'].required = True
        self.fields['medidas_o_detalle'].max_length = 1500

        if empresa:
            if not self.initial.get('ciudad') and empresa.ciudad:
                self.fields['ciudad'].initial = empresa.ciudad

            servicios = empresa.lista_servicios
            if servicios:
                opciones = [('', 'Selecciona un servicio...')] + [
                    (servicio, servicio) for servicio in servicios
                ] + [('Otro proyecto a medida', 'Otro proyecto a medida')]
                self.fields['servicio_interes'] = forms.ChoiceField(
                    label='Servicio de interés',
                    choices=opciones,
                    widget=forms.Select(attrs={'class': 'form-select'}),
                )

    def clean_nombre(self):
        nombre = limpiar_texto_entrada(self.cleaned_data.get('nombre', ''))
        if len(nombre) < 2:
            raise ValidationError('Ingresa tu nombre completo.')
        if len(nombre) > 120:
            raise ValidationError('El nombre no puede superar los 120 caracteres.')
        if _URL_IN_NAME_RE.search(nombre):
            raise ValidationError('Por favor ingresa un nombre válido sin enlaces web.')
        return nombre

    def clean_telefono(self):
        telefono = limpiar_texto_entrada(self.cleaned_data.get('telefono', ''))
        if len(telefono) > 25:
            raise ValidationError('El teléfono no puede superar los 25 caracteres.')
        digitos = re.sub(r'\D+', '', telefono)
        if not _EC_PHONE_RE.fullmatch(digitos):
            raise ValidationError(
                'Ingresa un número ecuatoriano válido (9 a 10 dígitos locales, ej. 0991234567, o formato 593...).'
            )
        return telefono

    def clean_ciudad(self):
        ciudad = limpiar_texto_entrada(self.cleaned_data.get('ciudad', ''))
        if not ciudad:
            raise ValidationError('Indica tu ciudad o sector.')
        if len(ciudad) > 100:
            raise ValidationError('La ciudad no puede superar los 100 caracteres.')
        return ciudad

    def clean_servicio_interes(self):
        servicio = limpiar_texto_entrada(self.cleaned_data.get('servicio_interes', ''))
        if not servicio:
            raise ValidationError('Selecciona o indica el servicio de interés.')
        if len(servicio) > 200:
            raise ValidationError('El servicio de interés no puede superar los 200 caracteres.')
        return servicio

    def clean_medidas_o_detalle(self):
        detalle = limpiar_texto_entrada(
            self.cleaned_data.get('medidas_o_detalle', ''),
            permitir_saltos=True,
        )
        if not detalle:
            raise ValidationError('Cuéntanos brevemente qué necesitas cotizar.')
        if len(detalle) > 1500:
            raise ValidationError('El detalle no puede superar los 1500 caracteres.')
        return detalle
