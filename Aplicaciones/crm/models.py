from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
import re
from urllib.parse import quote
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class Etapa(models.Model):
    """Etapas configurables del embudo comercial."""

    nombre = models.CharField('Nombre de etapa', max_length=100, unique=True)
    orden = models.IntegerField('Orden', default=1)
    color_badge = models.CharField(
        'Color de etiqueta',
        max_length=30,
        default='#1E3A5F',
        help_text='Color hexadecimal (ej. #2563EB) para identificar la etapa.',
    )
    es_ganada = models.BooleanField('Es etapa ganada', default=False)
    es_perdida = models.BooleanField('Es etapa perdida', default=False)

    class Meta:
        verbose_name = 'Etapa'
        verbose_name_plural = 'Etapas'
        ordering = ['orden', 'id']

    def __str__(self):
        return self.nombre

    @property
    def es_cerrada(self):
        return self.es_ganada or self.es_perdida


class Prospecto(models.Model):
    """Cliente potencial captado desde la landing o canales comerciales."""

    ORIGEN_LANDING = 'Landing Web'
    ORIGEN_WHATSAPP = 'WhatsApp'
    ORIGEN_REFERIDO = 'Referido'
    ORIGEN_LLAMADA = 'Llamada'

    ORIGEN_CHOICES = [
        (ORIGEN_LANDING, 'Landing Web'),
        (ORIGEN_WHATSAPP, 'WhatsApp'),
        (ORIGEN_REFERIDO, 'Referido'),
        (ORIGEN_LLAMADA, 'Llamada'),
    ]

    nombre = models.CharField('Nombre completo', max_length=150)
    telefono = models.CharField('Teléfono / WhatsApp', max_length=30)
    correo = models.EmailField('Correo electrónico', blank=True, null=True)
    ciudad = models.CharField('Ciudad / Sector', max_length=100, blank=True)
    servicio_interes = models.CharField('Servicio de interés', max_length=200)
    medidas_o_detalle = models.TextField('Medidas o detalle del proyecto', blank=True)
    valor_estimado = models.DecimalField(
        'Valor estimado (USD)',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    etapa = models.ForeignKey(
        Etapa,
        on_delete=models.PROTECT,
        related_name='prospectos',
        verbose_name='Etapa actual',
    )
    vendedor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='prospectos',
        verbose_name='Vendedor asignado',
    )
    fecha_proximo_seguimiento = models.DateField(
        'Próximo seguimiento',
        null=True,
        blank=True,
    )
    origen = models.CharField(
        'Origen',
        max_length=30,
        choices=ORIGEN_CHOICES,
        default=ORIGEN_LANDING,
    )
    ultimo_cambio_etapa = models.DateTimeField(
        'Último cambio de etapa',
        null=True,
        blank=True,
    )
    creado_en = models.DateTimeField('Creado el', auto_now_add=True)
    actualizado_en = models.DateTimeField('Actualizado el', auto_now=True)

    class Meta:
        verbose_name = 'Prospecto'
        verbose_name_plural = 'Prospectos'
        ordering = ['-creado_en']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._etapa_id_inicial = self.__dict__.get('etapa_id')

    def save(self, *args, **kwargs):
        if self.pk is not None and self.etapa_id != self._etapa_id_inicial:
            self.ultimo_cambio_etapa = timezone.now()
            update_fields = kwargs.get('update_fields')
            if update_fields is not None:
                update_fields_list = list(update_fields)
                if 'ultimo_cambio_etapa' not in update_fields_list:
                    update_fields_list.append('ultimo_cambio_etapa')
                kwargs['update_fields'] = update_fields_list
        super().save(*args, **kwargs)
        self._etapa_id_inicial = self.etapa_id

    def __str__(self):
        return f'{self.nombre} - {self.servicio_interes}'

    @property
    def telefono_whatsapp(self):
        """Normaliza teléfonos de Ecuador para enlaces https://wa.me/..."""
        digitos = re.sub(r'\D+', '', self.telefono or '')
        if not digitos:
            return ''
        if digitos.startswith('09') and len(digitos) == 10:
            return f'593{digitos[1:]}'
        if digitos.startswith('9') and len(digitos) == 9:
            return f'593{digitos}'
        return digitos

    @property
    def estado_seguimiento(self):
        """Clasifica la urgencia del seguimiento del prospecto."""
        if self.etapa.es_cerrada:
            return 'cerrado'
        if not self.fecha_proximo_seguimiento:
            return 'sin_fecha'
        hoy = timezone.localdate()
        if self.fecha_proximo_seguimiento < hoy:
            return 'vencido'
        if self.fecha_proximo_seguimiento == hoy:
            return 'hoy'
        return 'proximo'

    def construir_enlace_whatsapp(self, nombre_empresa=''):
        tel = self.telefono_whatsapp
        if not tel:
            return '#'
        firma = f' de {nombre_empresa}' if nombre_empresa else ''
        mensaje = (
            f'Hola {self.nombre}, te saludamos{firma}. '
            f'Damos seguimiento a tu solicitud sobre "{self.servicio_interes}". '
            f'¿Cómo te podemos ayudar hoy?'
        )
        return f'https://wa.me/{tel}?text={quote(mensaje)}'


class Actividad(models.Model):
    """Historial cronológico de seguimiento de un prospecto."""

    TIPO_LLAMADA = 'Llamada'
    TIPO_WHATSAPP = 'WhatsApp'
    TIPO_VISITA = 'Visita/Medición'
    TIPO_COTIZACION = 'Cotización'
    TIPO_NOTA = 'Nota'

    TIPO_CHOICES = [
        (TIPO_LLAMADA, 'Llamada'),
        (TIPO_WHATSAPP, 'WhatsApp'),
        (TIPO_VISITA, 'Visita/Medición'),
        (TIPO_COTIZACION, 'Cotización'),
        (TIPO_NOTA, 'Nota'),
    ]

    prospecto = models.ForeignKey(
        Prospecto,
        on_delete=models.CASCADE,
        related_name='actividades',
        verbose_name='Prospecto',
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='actividades',
        verbose_name='Registrado por',
    )
    tipo = models.CharField(
        'Tipo de actividad',
        max_length=30,
        choices=TIPO_CHOICES,
        default=TIPO_NOTA,
    )
    descripcion = models.TextField('Descripción')
    creado_en = models.DateTimeField('Fecha y hora', auto_now_add=True)

    class Meta:
        verbose_name = 'Actividad'
        verbose_name_plural = 'Actividades'
        ordering = ['-creado_en', '-id']

    def __str__(self):
        return f'{self.tipo} - {self.prospecto.nombre}'


class Cotizacion(models.Model):
    """Proforma comercial emitida para un prospecto."""

    IVA_SIN_IVA = 'SIN_IVA'
    IVA_MAS_15 = 'MAS_IVA_15'
    IVA_INCLUYE = 'INCLUYE_IVA'

    TIPO_IVA_CHOICES = [
        (IVA_SIN_IVA, 'Sin IVA / RIMPE'),
        (IVA_MAS_15, 'Más IVA 15%'),
        (IVA_INCLUYE, 'Precio final incluye IVA'),
    ]
    PORCENTAJE_IVA = Decimal('0.15')

    ESTADO_BORRADOR = 'BORRADOR'
    ESTADO_ENVIADA = 'ENVIADA'
    ESTADO_APROBADA = 'APROBADA'
    ESTADO_RECHAZADA = 'RECHAZADA'

    ESTADO_CHOICES = [
        (ESTADO_BORRADOR, 'Borrador'),
        (ESTADO_ENVIADA, 'Enviada'),
        (ESTADO_APROBADA, 'Aprobada'),
        (ESTADO_RECHAZADA, 'Rechazada'),
    ]

    ESTADO_BADGE_CLASES = {
        ESTADO_BORRADOR: 'bg-secondary-subtle text-secondary border border-secondary-subtle',
        ESTADO_ENVIADA: 'bg-primary-subtle text-primary border border-primary-subtle',
        ESTADO_APROBADA: 'bg-success-subtle text-success border border-success-subtle',
        ESTADO_RECHAZADA: 'bg-danger-subtle text-danger border border-danger-subtle',
    }

    prospecto = models.ForeignKey(
        Prospecto,
        on_delete=models.CASCADE,
        related_name='cotizaciones',
        verbose_name='Prospecto',
    )
    numero_correlativo = models.CharField(
        'Número de cotización',
        max_length=20,
        unique=True,
        blank=True,
    )
    token_publico = models.UUIDField(
        'Token público',
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    fecha = models.DateField('Fecha de emisión', default=timezone.localdate)
    validez_dias = models.PositiveIntegerField(
        'Validez (días)',
        default=15,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    porcentaje_anticipo = models.DecimalField(
        'Porcentaje de anticipo (%)',
        max_digits=5,
        decimal_places=2,
        default=Decimal('50.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
    )
    tipo_iva = models.CharField(
        'Tratamiento de IVA',
        max_length=20,
        choices=TIPO_IVA_CHOICES,
        default=IVA_SIN_IVA,
    )
    estado = models.CharField(
        'Estado',
        max_length=20,
        choices=ESTADO_CHOICES,
        default=ESTADO_ENVIADA,
    )
    notas_condiciones = models.TextField(
        'Notas y condiciones comerciales',
        blank=True,
        default=(
            '• Tiempo de entrega: 10 a 15 días laborables a partir de la confirmación del anticipo.\n'
            '• Incluye transporte e instalación dentro del perímetro urbano.\n'
            '• Garantía de 1 año en herrajes, instalación y defectos de fabricación.'
        ),
    )
    subtotal = models.DecimalField(
        'Subtotal (USD)',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    iva_monto = models.DecimalField(
        'IVA 15% (USD)',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    total = models.DecimalField(
        'Total (USD)',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cotizaciones_creadas',
        verbose_name='Elaborada por',
    )
    creado_en = models.DateTimeField('Creada el', auto_now_add=True)

    class Meta:
        verbose_name = 'Cotización'
        verbose_name_plural = 'Cotizaciones'
        ordering = ['-fecha', '-id']

    def __str__(self):
        return f'{self.numero_correlativo or "COT"} - {self.prospecto.nombre}'

    @classmethod
    def generar_siguiente_correlativo(cls):
        ultimo_numero = 0
        for codigo in cls.objects.values_list('numero_correlativo', flat=True):
            match = re.search(r'(\d+)$', codigo or '')
            if match:
                ultimo_numero = max(ultimo_numero, int(match.group(1)))
        return f'COT-{ultimo_numero + 1:04d}'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._tipo_iva_inicial = self.__dict__.get('tipo_iva')

    def save(self, *args, **kwargs):
        es_edicion = self.pk is not None
        if not self.numero_correlativo:
            self.numero_correlativo = self.generar_siguiente_correlativo()
        super().save(*args, **kwargs)
        if es_edicion and self.tipo_iva != self._tipo_iva_inicial:
            self.recalcular_totales(save=True)
        self._tipo_iva_inicial = self.tipo_iva

    def recalcular_totales(self, save=True):
        """Recalcula subtotal, IVA y total a partir de los ítems y el tratamiento de IVA."""
        agregado = self.items.aggregate(suma=Sum('subtotal'))['suma']
        suma_items = (agregado or Decimal('0.00')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        if self.tipo_iva == self.IVA_MAS_15:
            self.subtotal = suma_items
            self.iva_monto = (suma_items * self.PORCENTAJE_IVA).quantize(
                Decimal('0.01'),
                rounding=ROUND_HALF_UP,
            )
            self.total = (self.subtotal + self.iva_monto).quantize(
                Decimal('0.01'),
                rounding=ROUND_HALF_UP,
            )
        elif self.tipo_iva == self.IVA_INCLUYE:
            self.total = suma_items
            self.subtotal = (suma_items / (Decimal('1.00') + self.PORCENTAJE_IVA)).quantize(
                Decimal('0.01'),
                rounding=ROUND_HALF_UP,
            )
            self.iva_monto = (self.total - self.subtotal).quantize(
                Decimal('0.01'),
                rounding=ROUND_HALF_UP,
            )
        else:
            self.subtotal = suma_items
            self.iva_monto = Decimal('0.00')
            self.total = suma_items

        if save and self.pk:
            Cotizacion.objects.filter(pk=self.pk).update(
                subtotal=self.subtotal,
                iva_monto=self.iva_monto,
                total=self.total,
            )
        return self.total

    @property
    def monto_anticipo(self):
        return (
            (self.total or Decimal('0.00'))
            * (self.porcentaje_anticipo or Decimal('0.00'))
            / Decimal('100.00')
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    @property
    def saldo_pendiente(self):
        return ((self.total or Decimal('0.00')) - self.monto_anticipo).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )

    @property
    def fecha_vencimiento(self):
        return self.fecha + timedelta(days=self.validez_dias or 0)

    @property
    def estado_badge_clase(self):
        return self.ESTADO_BADGE_CLASES.get(
            self.estado,
            'bg-light text-dark border',
        )

    def construir_enlace_whatsapp(self, nombre_empresa='', url_publica=''):
        tel = self.prospecto.telefono_whatsapp
        if not tel:
            return '#'
        firma = f' de {nombre_empresa}' if nombre_empresa else ''
        enlace_texto = f' Puedes ver y descargar tu proforma en línea aquí: {url_publica}' if url_publica else ''
        mensaje = (
            f'Hola {self.prospecto.nombre}, te compartimos la proforma {self.numero_correlativo}{firma} '
            f'por un total de ${self.total:.2f} USD '
            f'(anticipo del {self.porcentaje_anticipo:.0f}%: ${self.monto_anticipo:.2f} USD).'
            f'{enlace_texto} '
            f'Quedamos atentos a tus comentarios.'
        )
        return f'https://wa.me/{tel}?text={quote(mensaje)}'


class ItemCotizacion(models.Model):
    """Detalle de cada línea o rubro de una cotización."""

    cotizacion = models.ForeignKey(
        Cotizacion,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='Cotización',
    )
    descripcion = models.CharField('Descripción del ítem', max_length=255)
    cantidad = models.DecimalField(
        'Cantidad',
        max_digits=10,
        decimal_places=2,
        default=Decimal('1.00'),
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    precio_unitario = models.DecimalField(
        'Precio unitario (USD)',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    subtotal = models.DecimalField(
        'Subtotal (USD)',
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
    )

    class Meta:
        verbose_name = 'Ítem de cotización'
        verbose_name_plural = 'Ítems de cotización'
        ordering = ['id']

    def __str__(self):
        return f'{self.descripcion} ({self.cantidad} x ${self.precio_unitario})'

    def save(self, *args, **kwargs):
        cantidad_dec = Decimal(str(self.cantidad or 0))
        precio_dec = Decimal(str(self.precio_unitario or 0))
        self.subtotal = (cantidad_dec * precio_dec).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP,
        )
        super().save(*args, **kwargs)
        self.cotizacion.recalcular_totales(save=True)

    def delete(self, *args, **kwargs):
        cotizacion = self.cotizacion
        super().delete(*args, **kwargs)
        cotizacion.recalcular_totales(save=True)
