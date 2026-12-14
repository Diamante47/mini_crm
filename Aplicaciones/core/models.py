import re
from urllib.parse import quote

from django.core.validators import RegexValidator
from django.db import models

HEX_COLOR_VALIDATOR = RegexValidator(
    regex=r'^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$',
    message='Ingresa un color hexadecimal válido, por ejemplo #1E3A5F.',
)

WHATSAPP_VALIDATOR = RegexValidator(
    regex=r'^[0-9]{10,15}$',
    message='Ingresa solo dígitos en formato internacional sin +, por ejemplo 593999999999.',
)


class ConfiguracionEmpresa(models.Model):
    """Configuración activa de marca y datos comerciales de la empresa."""

    nombre_comercial = models.CharField(
        'Nombre comercial',
        max_length=160,
    )
    eslogan = models.CharField(
        'Eslogan',
        max_length=220,
        blank=True,
    )
    descripcion_corta = models.TextField(
        'Descripción corta',
        blank=True,
        help_text='Resumen comercial que aparece en la portada pública.',
    )
    telefono_whatsapp = models.CharField(
        'Teléfono WhatsApp',
        max_length=20,
        validators=[WHATSAPP_VALIDATOR],
        help_text='Formato internacional sin +, ej. 593999999999.',
    )
    correo = models.EmailField(
        'Correo electrónico',
        blank=True,
    )
    direccion = models.CharField(
        'Dirección',
        max_length=240,
        blank=True,
    )
    ciudad = models.CharField(
        'Ciudad',
        max_length=100,
        default='Ambato',
    )
    color_primario = models.CharField(
        'Color primario',
        max_length=7,
        default='#1E3A5F',
        validators=[HEX_COLOR_VALIDATOR],
        help_text='Código hexadecimal, ej. #1E3A5F.',
    )
    color_acento = models.CharField(
        'Color de acento',
        max_length=7,
        default='#D97706',
        validators=[HEX_COLOR_VALIDATOR],
        help_text='Código hexadecimal, ej. #D97706.',
    )
    logo = models.ImageField(
        'Logo de la empresa',
        upload_to='logos/',
        blank=True,
        null=True,
    )
    servicios_destacados = models.TextField(
        'Servicios destacados',
        blank=True,
        help_text='Escribe un servicio por línea. Se mostrarán automáticamente en la landing y formulario.',
    )
    mostrar_boton_crm_header = models.BooleanField(
        'Mostrar botón "Ir al CRM" en portada',
        default=True,
        help_text='Si se desactiva, oculta el botón del encabezado y deja solo el acceso discreto en el pie de página.',
    )
    activo = models.BooleanField(
        'Configuración activa',
        default=True,
    )
    actualizado_en = models.DateTimeField(
        'Última actualización',
        auto_now=True,
    )

    class Meta:
        verbose_name = 'Configuración de empresa'
        verbose_name_plural = 'Configuración de empresa'
        ordering = ['-activo', '-actualizado_en']

    def __str__(self):
        return self.nombre_comercial

    def save(self, *args, **kwargs):
        self.telefono_whatsapp = re.sub(r'\D+', '', self.telefono_whatsapp or '')
        super().save(*args, **kwargs)
        if self.activo:
            ConfiguracionEmpresa.objects.exclude(pk=self.pk).filter(activo=True).update(activo=False)

    @property
    def lista_servicios(self):
        """Devuelve la lista limpia de servicios destacados separados por línea."""
        if not self.servicios_destacados:
            return []
        return [
            linea.strip()
            for linea in self.servicios_destacados.splitlines()
            if linea.strip()
        ]

    @property
    def iniciales(self):
        """Iniciales de marca para mostrar cuando no se ha cargado un logo."""
        palabras = [p for p in re.split(r'[\s\-]+', self.nombre_comercial or '') if p]
        if not palabras:
            return 'MC'
        if len(palabras) == 1:
            return palabras[0][:2].upper()
        return (palabras[0][0] + palabras[1][0]).upper()

    @property
    def whatsapp_limpio(self):
        return re.sub(r'\D+', '', self.telefono_whatsapp or '')

    @property
    def telefono_legible(self):
        tel = self.whatsapp_limpio
        if tel.startswith('593') and len(tel) == 12:
            return f'+593 {tel[3:5]} {tel[5:8]} {tel[8:]}'
        return f'+{tel}' if tel else ''

    def enlace_whatsapp(self, mensaje=None):
        tel = self.whatsapp_limpio
        if not tel:
            return '#'
        texto = mensaje or f'Hola {self.nombre_comercial}, deseo solicitar información sobre sus servicios.'
        return f'https://wa.me/{tel}?text={quote(texto)}'

    @classmethod
    def obtener_activa(cls):
        """Retorna la configuración activa o una instancia en memoria sin guardar si aún no existe."""
        config = cls.objects.filter(activo=True).first() or cls.objects.first()
        if config:
            return config
        return cls(
            nombre_comercial='Tu Empresa Comercial',
            eslogan='Soluciones profesionales a medida',
            descripcion_corta='Configura los datos de tu empresa desde el panel de administración o ejecuta el comando cargar_demo.',
            telefono_whatsapp='593999999999',
            correo='ventas@tuempresa.ec',
            direccion='Dirección comercial',
            ciudad='Ambato',
            color_primario='#1E3A5F',
            color_acento='#D97706',
            servicios_destacados='Asesoría comercial\nVisita de medición\nFabricación e instalación',
            mostrar_boton_crm_header=True,
            activo=True,
        )
