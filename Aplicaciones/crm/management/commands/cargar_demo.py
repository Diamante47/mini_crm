from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from Aplicaciones.core.models import ConfiguracionEmpresa
from Aplicaciones.crm.models import (
    Actividad,
    Cotizacion,
    Etapa,
    ItemCotizacion,
    Prospecto,
)

User = get_user_model()


class Command(BaseCommand):
    help = 'Carga datos realistas de demostración de manera idempotente para Mini-CRM + Landing.'

    @transaction.atomic
    def handle(self, *args, **options):
        hoy = timezone.localdate()

        # 1. Usuarios demo
        admin_user, admin_creado = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@alumuebleambato.ec',
                'first_name': 'Carlos',
                'last_name': 'Mendoza',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if admin_creado:
            admin_user.set_password('admin123')
            admin_user.save()

        vendedor_user, vendedor_creado = User.objects.get_or_create(
            username='vendedor1',
            defaults={
                'email': 'ventas1@alumuebleambato.ec',
                'first_name': 'Andrea',
                'last_name': 'Paredes',
                'is_staff': False,
                'is_superuser': False,
            },
        )
        if vendedor_creado:
            vendedor_user.set_password('vendedor123')
            vendedor_user.save()

        # 2. Configuración de empresa
        empresa, _ = ConfiguracionEmpresa.objects.update_or_create(
            nombre_comercial='AluMueble Ambato - Cocinas Integrales y Vidrio Templado',
            defaults={
                'eslogan': 'Cocinas integrales, clósets a medida y vidrio templado con precisión arquitectónica',
                'descripcion_corta': (
                    'Diseñamos, fabricamos e instalamos mobiliario en melamina RH resistente a la humedad, '
                    'mamparas de vidrio templado y pasamanos en aluminio arquitectónico para hogares y comercios en Ambato y Tungurahua.'
                ),
                'telefono_whatsapp': '593998451230',
                'correo': 'ventas@alumuebleambato.ec',
                'direccion': 'Av. Cevallos y Montalvo, Sector Ficoa',
                'ciudad': 'Ambato',
                'color_primario': '#1E3A5F',
                'color_acento': '#D97706',
                'servicios_destacados': '\n'.join([
                    'Cocinas integrales en melamina RH',
                    'Clósets y vestidores a medida',
                    'Puertas y mamparas de vidrio templado',
                    'Pasamanos de aluminio y vidrio',
                    'Ventanas corredizas de aluminio arquitectónico',
                    'Muebles de baño y centros de entretenimiento',
                ]),
                'activo': True,
            },
        )

        # 3. Etapas del embudo (6 etapas)
        etapas_config = [
            ('Consulta Nueva', 1, '#2563EB', False, False),
            ('Visita de Medición', 2, '#7C3AED', False, False),
            ('Cotizado', 3, '#D97706', False, False),
            ('En Negociación', 4, '#EA580C', False, False),
            ('Ganado', 5, '#16A34A', True, False),
            ('Perdido', 6, '#6B7280', False, True),
        ]
        etapas_map = {}
        for nombre, orden, color, es_ganada, es_perdida in etapas_config:
            etapa, _ = Etapa.objects.update_or_create(
                nombre=nombre,
                defaults={
                    'orden': orden,
                    'color_badge': color,
                    'es_ganada': es_ganada,
                    'es_perdida': es_perdida,
                },
            )
            etapas_map[nombre] = etapa

        # 4. 8 prospectos realistas repartidos en etapas
        prospectos_data = [
            {
                'nombre': 'María Fernanda Salazar',
                'telefono': '0994128831',
                'correo': 'mfsalazar@gmail.com',
                'ciudad': 'Ambato - Ficoa',
                'servicio_interes': 'Cocinas integrales en melamina RH',
                'medidas_o_detalle': 'Cocina en L de 3.40 m x 2.20 m en melamina RH blanco mate con mesón de cuarzo gris y herrajes cierre lento.',
                'valor_estimado': Decimal('2850.00'),
                'etapa': etapas_map['En Negociación'],
                'vendedor': vendedor_user,
                'fecha_proximo_seguimiento': hoy - timedelta(days=2),
                'origen': Prospecto.ORIGEN_LANDING,
                'actividades': [
                    (Actividad.TIPO_WHATSAPP, 'Cliente envió plano referencial de la cocina por WhatsApp.'),
                    (Actividad.TIPO_VISITA, 'Se realizó medición técnica en Ficoa; se definió melamina RH 18mm y mesón de cuarzo.'),
                ],
            },
            {
                'nombre': 'Ing. Diego Villacís',
                'telefono': '0987654120',
                'correo': 'dvillacis@constructora.ec',
                'ciudad': 'Ambato - Miraflores',
                'servicio_interes': 'Pasamanos de aluminio y vidrio',
                'medidas_o_detalle': '14 metros lineales de pasamanos en aluminio anodizado negro con vidrio templado laminado 10mm para terraza dúplex.',
                'valor_estimado': Decimal('1960.00'),
                'etapa': etapas_map['Cotizado'],
                'vendedor': vendedor_user,
                'fecha_proximo_seguimiento': hoy,
                'origen': Prospecto.ORIGEN_REFERIDO,
                'actividades': [
                    (Actividad.TIPO_LLAMADA, 'Confirmó recepción de proforma y solicita revisar plazo de instalación.'),
                ],
            },
            {
                'nombre': 'Carolina Naranjo',
                'telefono': '0992347710',
                'correo': 'carolina.naranjo@hotmail.com',
                'ciudad': 'Ambato - Atocha',
                'servicio_interes': 'Clósets y vestidores a medida',
                'medidas_o_detalle': 'Dos clósets completos de piso a techo (2.60 m x 2.40 m y 1.90 m x 2.40 m) con puertas corredizas y cajoneras.',
                'valor_estimado': Decimal('1650.00'),
                'etapa': etapas_map['Visita de Medición'],
                'vendedor': vendedor_user,
                'fecha_proximo_seguimiento': hoy,
                'origen': Prospecto.ORIGEN_WHATSAPP,
                'actividades': [
                    (Actividad.TIPO_WHATSAPP, 'Se agendó visita de medición para hoy en la tarde en el sector Atocha.'),
                ],
            },
            {
                'nombre': 'Patricio Altamirano',
                'telefono': '0983319904',
                'correo': 'paltamirano@yahoo.com',
                'ciudad': 'Pelileo',
                'servicio_interes': 'Puertas y mamparas de vidrio templado',
                'medidas_o_detalle': 'Puerta batiente de vidrio templado 10mm arenado con freno hidráulico para ingreso de local comercial (2.20 m x 1.15 m).',
                'valor_estimado': Decimal('780.00'),
                'etapa': etapas_map['Consulta Nueva'],
                'vendedor': None,
                'fecha_proximo_seguimiento': hoy - timedelta(days=1),
                'origen': Prospecto.ORIGEN_LANDING,
                'actividades': [
                    (Actividad.TIPO_NOTA, 'Solicitud ingresada desde la Landing Web pendiente de primer contacto.'),
                ],
            },
            {
                'nombre': 'Dra. Verónica Coba',
                'telefono': '0998123405',
                'correo': 'vcoba.odonto@gmail.com',
                'ciudad': 'Ambato - Centro',
                'servicio_interes': 'Muebles de baño y centros de entretenimiento',
                'medidas_o_detalle': 'Mobiliario clínico y mueble de recepción en melamina RH roble natural para consultorio odontológico.',
                'valor_estimado': Decimal('1240.00'),
                'etapa': etapas_map['Consulta Nueva'],
                'vendedor': None,
                'fecha_proximo_seguimiento': hoy + timedelta(days=1),
                'origen': Prospecto.ORIGEN_LANDING,
                'actividades': [
                    (Actividad.TIPO_NOTA, 'Pidió visita de medición en consultorio del centro de Ambato.'),
                ],
            },
            {
                'nombre': 'Esteban Proaño',
                'telefono': '0984402198',
                'correo': 'eproano@gmail.com',
                'ciudad': 'Latacunga',
                'servicio_interes': 'Ventanas corredizas de aluminio arquitectónico',
                'medidas_o_detalle': '6 ventanas corredizas serie europea color negro mate con vidrio claro 6mm para casa nueva.',
                'valor_estimado': Decimal('2150.00'),
                'etapa': etapas_map['Visita de Medición'],
                'vendedor': admin_user,
                'fecha_proximo_seguimiento': hoy + timedelta(days=3),
                'origen': Prospecto.ORIGEN_LLAMADA,
                'actividades': [
                    (Actividad.TIPO_LLAMADA, 'Cliente solicitó cotización referencial y visita técnica en Latacunga.'),
                ],
            },
            {
                'nombre': 'Lucía Morales',
                'telefono': '0991186642',
                'correo': 'luciamorales@gmail.com',
                'ciudad': 'Ambato - Ingahurco',
                'servicio_interes': 'Cocinas integrales en melamina RH',
                'medidas_o_detalle': 'Remodelación integral de cocina con isla central en melamina RH grafito y vidrio templado para salpicadero.',
                'valor_estimado': Decimal('3400.00'),
                'etapa': etapas_map['Ganado'],
                'vendedor': vendedor_user,
                'fecha_proximo_seguimiento': None,
                'origen': Prospecto.ORIGEN_REFERIDO,
                'actividades': [
                    (Actividad.TIPO_COTIZACION, 'Proforma aprobada por el cliente. Anticipo del 50% transferido.'),
                ],
            },
            {
                'nombre': 'Jorge Luis Zambrano',
                'telefono': '0989923411',
                'correo': '',
                'ciudad': 'Baños de Agua Santa',
                'servicio_interes': 'Puertas y mamparas de vidrio templado',
                'medidas_o_detalle': '3 mamparas corredizas de ducha en vidrio templado 8mm para hostería.',
                'valor_estimado': Decimal('1080.00'),
                'etapa': etapas_map['Perdido'],
                'vendedor': vendedor_user,
                'fecha_proximo_seguimiento': None,
                'origen': Prospecto.ORIGEN_WHATSAPP,
                'actividades': [
                    (Actividad.TIPO_LLAMADA, 'Cliente decidió posponer la remodelación de baños para el próximo trimestre.'),
                ],
            },
        ]

        prospectos_map = {}
        for item in prospectos_data:
            prospecto, creado = Prospecto.objects.get_or_create(
                nombre=item['nombre'],
                telefono=item['telefono'],
                defaults={
                    'correo': item['correo'] or None,
                    'ciudad': item['ciudad'],
                    'servicio_interes': item['servicio_interes'],
                    'medidas_o_detalle': item['medidas_o_detalle'],
                    'valor_estimado': item['valor_estimado'],
                    'etapa': item['etapa'],
                    'vendedor': item['vendedor'],
                    'fecha_proximo_seguimiento': item['fecha_proximo_seguimiento'],
                    'origen': item['origen'],
                },
            )
            prospectos_map[item['nombre']] = prospecto

            if creado:
                for tipo_act, desc_act in item['actividades']:
                    Actividad.objects.create(
                        prospecto=prospecto,
                        usuario=item['vendedor'] or admin_user,
                        tipo=tipo_act,
                        descripcion=desc_act,
                    )

        # 5. Dos cotizaciones ya generadas (idempotentes por numero_correlativo)
        cot1, cot1_creada = Cotizacion.objects.get_or_create(
            numero_correlativo='COT-0001',
            defaults={
                'prospecto': prospectos_map['María Fernanda Salazar'],
                'fecha': hoy - timedelta(days=3),
                'validez_dias': 15,
                'porcentaje_anticipo': Decimal('50.00'),
                'creado_por': vendedor_user,
                'notas_condiciones': (
                    '• Tiempo de entrega: 12 días laborables tras el pago del anticipo.\n'
                    '• Incluye transporte, nivelación e instalación en Ambato (Sector Ficoa).\n'
                    '• Garantía de 1 año en herrajes de cierre lento y mano de obra.'
                ),
            },
        )
        if cot1_creada:
            items_cot1 = [
                ('Mueble bajo de cocina en melamina RH 18mm color blanco mate (5.60 ml)', Decimal('5.60'), Decimal('240.00')),
                ('Mueble alto con puertas abatibles y pistones hidráulicos (3.40 ml)', Decimal('3.40'), Decimal('195.00')),
                ('Mesón de cuarzo gris claro con zócalo e instalación', Decimal('1.00'), Decimal('680.00')),
                ('Kit herrajes cierre lento, rieles telescópicos y tiradores aluminio', Decimal('1.00'), Decimal('163.00')),
            ]
            for desc, cant, precio in items_cot1:
                ItemCotizacion.objects.create(
                    cotizacion=cot1,
                    descripcion=desc,
                    cantidad=cant,
                    precio_unitario=precio,
                )
            Actividad.objects.create(
                prospecto=cot1.prospecto,
                usuario=vendedor_user,
                tipo=Actividad.TIPO_COTIZACION,
                descripcion=f'Se generó proforma {cot1.numero_correlativo} por ${cot1.total:.2f} USD.',
            )

        cot2, cot2_creada = Cotizacion.objects.get_or_create(
            numero_correlativo='COT-0002',
            defaults={
                'prospecto': prospectos_map['Ing. Diego Villacís'],
                'fecha': hoy - timedelta(days=1),
                'validez_dias': 15,
                'porcentaje_anticipo': Decimal('50.00'),
                'creado_por': vendedor_user,
                'notas_condiciones': (
                    '• Vidrio templado laminado 10mm certificado con cantos pulidos.\n'
                    '• Incluye perfilería de aluminio anodizado negro mate y anclajes inoxidables.\n'
                    '• Plazo de entrega e instalación: 10 días laborables.'
                ),
            },
        )
        if cot2_creada:
            items_cot2 = [
                ('Pasamanos en aluminio anodizado negro con vidrio templado 10mm (ml)', Decimal('14.00'), Decimal('125.00')),
                ('Anclajes de acero inoxidable y sellado estructural exterior', Decimal('1.00'), Decimal('210.00')),
            ]
            for desc, cant, precio in items_cot2:
                ItemCotizacion.objects.create(
                    cotizacion=cot2,
                    descripcion=desc,
                    cantidad=cant,
                    precio_unitario=precio,
                )
            Actividad.objects.create(
                prospecto=cot2.prospecto,
                usuario=vendedor_user,
                tipo=Actividad.TIPO_COTIZACION,
                descripcion=f'Se generó proforma {cot2.numero_correlativo} por ${cot2.total:.2f} USD.',
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Datos demo listos para "{empresa.nombre_comercial}". '
                f'Etapas: {Etapa.objects.count()}, '
                f'Prospectos: {Prospecto.objects.count()}, '
                f'Cotizaciones: {Cotizacion.objects.count()}.'
            )
        )
        self.stdout.write('Credenciales demo: admin / admin123  |  vendedor1 / vendedor123')
