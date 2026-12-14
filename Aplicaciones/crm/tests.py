from datetime import timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from Aplicaciones.core.models import ConfiguracionEmpresa
from Aplicaciones.crm.models import Actividad, Cotizacion, Etapa, ItemCotizacion, Prospecto

User = get_user_model()


class PermisosAislamientoVendedorTests(TestCase):
    def setUp(self):
        ConfiguracionEmpresa.objects.create(
            nombre_comercial='Empresa Prueba',
            telefono_whatsapp='593999111222',
            ciudad='Ambato',
        )
        self.etapa = Etapa.objects.create(nombre='Consulta Nueva', orden=1, color_badge='#2563EB')

        self.admin = User.objects.create_superuser('admin_test', 'admin@test.ec', 'pass12345')
        self.vendedor1 = User.objects.create_user('vend1', 'v1@test.ec', 'pass12345')
        self.vendedor2 = User.objects.create_user('vend2', 'v2@test.ec', 'pass12345')

        self.p_v1 = Prospecto.objects.create(
            nombre='Cliente Vendedor Uno',
            telefono='0991111111',
            ciudad='Ambato',
            servicio_interes='Cocina integral',
            etapa=self.etapa,
            vendedor=self.vendedor1,
            valor_estimado=Decimal('1500.00'),
        )
        self.p_v2 = Prospecto.objects.create(
            nombre='Cliente Vendedor Dos',
            telefono='0992222222',
            ciudad='Ambato',
            servicio_interes='Vidrio templado',
            etapa=self.etapa,
            vendedor=self.vendedor2,
            valor_estimado=Decimal('900.00'),
        )
        self.p_sin_asignar = Prospecto.objects.create(
            nombre='Cliente Sin Asignar',
            telefono='0993333333',
            ciudad='Ambato',
            servicio_interes='Clóset a medida',
            etapa=self.etapa,
            vendedor=None,
            valor_estimado=Decimal('1200.00'),
        )
        self.cot_v2 = Cotizacion.objects.create(prospecto=self.p_v2)
        ItemCotizacion.objects.create(
            cotizacion=self.cot_v2,
            descripcion='Puerta vidrio templado',
            cantidad=Decimal('1.00'),
            precio_unitario=Decimal('900.00'),
        )

    def test_crm_requiere_login(self):
        response = self.client.get(reverse('crm_dashboard'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('crm_dashboard')}")

    def test_vendedor_solo_ve_sus_prospectos_y_sin_asignar(self):
        self.client.force_login(self.vendedor1)
        response = self.client.get(reverse('crm_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cliente Vendedor Uno')
        self.assertContains(response, 'Cliente Sin Asignar')
        self.assertNotContains(response, 'Cliente Vendedor Dos')

    def test_vendedor_no_puede_acceder_a_prospecto_ni_cotizacion_de_otro(self):
        self.client.force_login(self.vendedor1)

        resp_detalle = self.client.get(reverse('crm_prospecto_detalle', args=[self.p_v2.pk]))
        self.assertEqual(resp_detalle.status_code, 403)

        resp_cotizar = self.client.get(reverse('crm_prospecto_cotizar', args=[self.p_v2.pk]))
        self.assertEqual(resp_cotizar.status_code, 403)

        resp_imprimir = self.client.get(reverse('crm_cotizacion_imprimir', args=[self.cot_v2.pk]))
        self.assertEqual(resp_imprimir.status_code, 403)

        # Pero sí puede acceder al suyo y al que no tiene vendedor asignado
        self.assertEqual(
            self.client.get(reverse('crm_prospecto_detalle', args=[self.p_v1.pk])).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse('crm_prospecto_detalle', args=[self.p_sin_asignar.pk])).status_code,
            200,
        )

    def test_admin_ve_todos_los_prospectos(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('crm_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cliente Vendedor Uno')
        self.assertContains(response, 'Cliente Vendedor Dos')
        self.assertContains(response, 'Cliente Sin Asignar')
        self.assertEqual(
            self.client.get(reverse('crm_cotizacion_imprimir', args=[self.cot_v2.pk])).status_code,
            200,
        )


class CotizacionCalculoTests(TestCase):
    def setUp(self):
        ConfiguracionEmpresa.objects.create(
            nombre_comercial='AluMueble Test',
            telefono_whatsapp='593999000111',
            ciudad='Ambato',
        )
        self.etapa_nueva = Etapa.objects.create(nombre='Consulta Nueva', orden=1)
        self.etapa_cotizado = Etapa.objects.create(nombre='Cotizado', orden=3)
        self.vendedor = User.objects.create_user('vendedor_cot', 'vc@test.ec', 'pass12345')
        self.prospecto = Prospecto.objects.create(
            nombre='Cliente Cotización',
            telefono='0998887766',
            ciudad='Ambato',
            servicio_interes='Cocina RH',
            etapa=self.etapa_nueva,
            vendedor=self.vendedor,
        )

    def test_calculo_items_subtotal_total_anticipo_y_correlativo(self):
        cot1 = Cotizacion.objects.create(
            prospecto=self.prospecto,
            porcentaje_anticipo=Decimal('50.00'),
        )
        self.assertEqual(cot1.numero_correlativo, 'COT-0001')

        item1 = ItemCotizacion.objects.create(
            cotizacion=cot1,
            descripcion='Mueble bajo',
            cantidad=Decimal('3.50'),
            precio_unitario=Decimal('200.00'),
        )
        item2 = ItemCotizacion.objects.create(
            cotizacion=cot1,
            descripcion='Mesón de cuarzo',
            cantidad=Decimal('1.00'),
            precio_unitario=Decimal('450.50'),
        )

        cot1.refresh_from_db()
        self.assertEqual(item1.subtotal, Decimal('700.00'))
        self.assertEqual(item2.subtotal, Decimal('450.50'))
        self.assertEqual(cot1.subtotal, Decimal('1150.50'))
        self.assertEqual(cot1.total, Decimal('1150.50'))
        self.assertEqual(cot1.monto_anticipo, Decimal('575.25'))
        self.assertEqual(cot1.saldo_pendiente, Decimal('575.25'))

        cot2 = Cotizacion.objects.create(prospecto=self.prospecto)
        self.assertEqual(cot2.numero_correlativo, 'COT-0002')

    def test_vista_constructor_cotizacion_guarda_items_y_actualiza_prospecto(self):
        self.client.force_login(self.vendedor)
        url = reverse('crm_prospecto_cotizar', args=[self.prospecto.pk])
        hoy = timezone.localdate()
        response = self.client.post(
            url,
            data={
                'fecha': hoy.isoformat(),
                'validez_dias': '15',
                'porcentaje_anticipo': '40',
                'notas_condiciones': 'Garantía de 1 año.',
                'item_descripcion[]': ['Mueble cocina RH', 'Instalación'],
                'item_cantidad[]': ['2', '1'],
                'item_precio[]': ['500.00', '150.00'],
            },
        )
        cot = Cotizacion.objects.first()
        self.assertIsNotNone(cot)
        self.assertRedirects(response, reverse('crm_cotizacion_imprimir', args=[cot.pk]))
        self.assertEqual(cot.items.count(), 2)
        self.assertEqual(cot.total, Decimal('1150.00'))
        self.assertEqual(cot.monto_anticipo, Decimal('460.00'))

        self.prospecto.refresh_from_db()
        self.assertEqual(self.prospecto.valor_estimado, Decimal('1150.00'))
        self.assertEqual(self.prospecto.etapa, self.etapa_cotizado)
        self.assertIsNotNone(self.prospecto.ultimo_cambio_etapa)

    def test_iva_mas_15_e_incluye_iva_y_comas_decimales(self):
        self.client.force_login(self.vendedor)
        url = reverse('crm_prospecto_cotizar', args=[self.prospecto.pk])
        hoy = timezone.localdate()

        # Más IVA 15% con coma decimal
        response = self.client.post(
            url,
            data={
                'fecha': hoy.isoformat(),
                'validez_dias': '15',
                'porcentaje_anticipo': '50,00',
                'tipo_iva': Cotizacion.IVA_MAS_15,
                'notas_condiciones': 'Incluye instalación.',
                'item_descripcion[]': ['Mueble RH'],
                'item_cantidad[]': ['2,5'],
                'item_precio[]': ['400,00'],
            },
        )
        cot_mas = Cotizacion.objects.get(tipo_iva=Cotizacion.IVA_MAS_15)
        self.assertRedirects(response, reverse('crm_cotizacion_imprimir', args=[cot_mas.pk]))
        self.assertEqual(cot_mas.subtotal, Decimal('1000.00'))
        self.assertEqual(cot_mas.iva_monto, Decimal('150.00'))
        self.assertEqual(cot_mas.total, Decimal('1150.00'))
        self.assertEqual(cot_mas.monto_anticipo, Decimal('575.00'))
        self.assertEqual(cot_mas.saldo_pendiente, Decimal('575.00'))

        # Precio final incluye IVA
        cot_incluye = Cotizacion.objects.create(
            prospecto=self.prospecto,
            tipo_iva=Cotizacion.IVA_INCLUYE,
        )
        ItemCotizacion.objects.create(
            cotizacion=cot_incluye,
            descripcion='Puerta vidrio',
            cantidad=Decimal('1.00'),
            precio_unitario=Decimal('115.00'),
        )
        cot_incluye.refresh_from_db()
        self.assertEqual(cot_incluye.total, Decimal('115.00'))
        self.assertEqual(cot_incluye.subtotal, Decimal('100.00'))
        self.assertEqual(cot_incluye.iva_monto, Decimal('15.00'))

    def test_proforma_publica_sin_login_y_enlace_whatsapp(self):
        cot = Cotizacion.objects.create(
            prospecto=self.prospecto,
            tipo_iva=Cotizacion.IVA_MAS_15,
            porcentaje_anticipo=Decimal('50.00'),
        )
        ItemCotizacion.objects.create(
            cotizacion=cot,
            descripcion='Clóset melamina',
            cantidad=Decimal('1.00'),
            precio_unitario=Decimal('1000.00'),
        )
        cot.refresh_from_db()

        # Enlace público accesible sin iniciar sesión
        url_publica = reverse('proforma_publica', args=[cot.token_publico])
        resp_publica = self.client.get(url_publica)
        self.assertEqual(resp_publica.status_code, 200)
        self.assertContains(resp_publica, cot.numero_correlativo)
        self.assertContains(resp_publica, 'Guardar como PDF / Imprimir')
        self.assertNotContains(resp_publica, 'Volver a la ficha')
        self.assertNotContains(resp_publica, 'Enviar por WhatsApp')

        # Vista interna de impresión incluye el enlace público en el botón de WhatsApp
        self.client.force_login(self.vendedor)
        resp_interna = self.client.get(reverse('crm_cotizacion_imprimir', args=[cot.pk]))
        self.assertEqual(resp_interna.status_code, 200)
        self.assertContains(resp_interna, 'Volver a la ficha')
        self.assertContains(resp_interna, quote(f'http://testserver{url_publica}'))

    def test_duplicar_cotizacion_precarga_y_crea_nueva_version(self):
        cot_orig = Cotizacion.objects.create(
            prospecto=self.prospecto,
            validez_dias=20,
            porcentaje_anticipo=Decimal('60.00'),
            tipo_iva=Cotizacion.IVA_MAS_15,
            notas_condiciones='Condición especial original.',
        )
        ItemCotizacion.objects.create(
            cotizacion=cot_orig,
            descripcion='Mueble aéreo RH',
            cantidad=Decimal('2.00'),
            precio_unitario=Decimal('300.00'),
        )

        self.client.force_login(self.vendedor)
        url_dup = reverse('crm_cotizacion_duplicar', args=[cot_orig.pk])

        resp_get = self.client.get(url_dup)
        self.assertEqual(resp_get.status_code, 200)
        self.assertContains(resp_get, 'Mueble aéreo RH')
        self.assertContains(resp_get, 'Condición especial original.')

        hoy = timezone.localdate()
        resp_post = self.client.post(
            url_dup,
            data={
                'fecha': hoy.isoformat(),
                'validez_dias': '25',
                'porcentaje_anticipo': '60.00',
                'tipo_iva': Cotizacion.IVA_MAS_15,
                'notas_condiciones': 'Condición especial v2.',
                'item_descripcion[]': ['Mueble aéreo RH actualizado'],
                'item_cantidad[]': ['3'],
                'item_precio[]': ['300.00'],
            },
        )
        self.assertEqual(Cotizacion.objects.count(), 2)
        cot_nueva = Cotizacion.objects.exclude(pk=cot_orig.pk).first()
        self.assertRedirects(resp_post, reverse('crm_cotizacion_imprimir', args=[cot_nueva.pk]))
        self.assertNotEqual(cot_nueva.numero_correlativo, cot_orig.numero_correlativo)
        self.assertEqual(cot_nueva.tipo_iva, Cotizacion.IVA_MAS_15)
        self.assertEqual(cot_nueva.subtotal, Decimal('900.00'))
        self.assertEqual(cot_nueva.iva_monto, Decimal('135.00'))
        self.assertEqual(cot_nueva.total, Decimal('1035.00'))

    def test_aprobar_y_rechazar_cotizacion_actualiza_etapa_y_actividad(self):
        etapa_ganada = Etapa.objects.create(nombre='Ganado', orden=5, es_ganada=True)
        cot1 = Cotizacion.objects.create(
            prospecto=self.prospecto,
            porcentaje_anticipo=Decimal('50.00'),
            tipo_iva=Cotizacion.IVA_MAS_15,
            estado=Cotizacion.ESTADO_ENVIADA,
        )
        ItemCotizacion.objects.create(
            cotizacion=cot1,
            descripcion='Cocina completa',
            cantidad=Decimal('1.00'),
            precio_unitario=Decimal('1000.00'),
        )
        cot2 = Cotizacion.objects.create(
            prospecto=self.prospecto,
            estado=Cotizacion.ESTADO_BORRADOR,
        )
        ItemCotizacion.objects.create(
            cotizacion=cot2,
            descripcion='Opción B',
            cantidad=Decimal('1.00'),
            precio_unitario=Decimal('800.00'),
        )
        cot1.refresh_from_db()

        self.client.force_login(self.vendedor)
        resp = self.client.post(
            reverse('crm_cotizacion_estado', args=[cot1.pk]),
            data={'estado': Cotizacion.ESTADO_APROBADA},
        )
        self.assertRedirects(resp, reverse('crm_prospecto_detalle', args=[self.prospecto.pk]))

        cot1.refresh_from_db()
        cot2.refresh_from_db()
        self.prospecto.refresh_from_db()

        self.assertEqual(cot1.estado, Cotizacion.ESTADO_APROBADA)
        self.assertEqual(cot2.estado, Cotizacion.ESTADO_RECHAZADA)
        self.assertEqual(self.prospecto.etapa, etapa_ganada)
        self.assertEqual(self.prospecto.valor_estimado, Decimal('1150.00'))
        self.assertIsNotNone(self.prospecto.ultimo_cambio_etapa)

        act = Actividad.objects.filter(prospecto=self.prospecto, tipo=Actividad.TIPO_COTIZACION).first()
        self.assertIsNotNone(act)
        self.assertIn('APROBADA', act.descripcion)
        self.assertIn('1150.00', act.descripcion)
        self.assertIn('575.00', act.descripcion)

        # Vista pública no debe mostrar botones internos de estado o duplicación
        self.client.logout()
        resp_pub = self.client.get(reverse('proforma_publica', args=[cot1.token_publico]))
        self.assertNotContains(resp_pub, 'Marcar Aprobada')
        self.assertNotContains(resp_pub, 'Marcar Rechazada')
        self.assertNotContains(resp_pub, 'Duplicar')

        # Rechazar otra cotización registra actividad
        self.client.force_login(self.vendedor)
        cot3 = Cotizacion.objects.create(prospecto=self.prospecto, estado=Cotizacion.ESTADO_ENVIADA)
        self.client.post(
            reverse('crm_cotizacion_estado', args=[cot3.pk]),
            data={'estado': Cotizacion.ESTADO_RECHAZADA},
        )
        cot3.refresh_from_db()
        self.assertEqual(cot3.estado, Cotizacion.ESTADO_RECHAZADA)
        self.assertTrue(
            Actividad.objects.filter(
                prospecto=self.prospecto,
                descripcion__icontains='RECHAZADA',
            ).exists()
        )


class DashboardFiltrosOrdenTests(TestCase):
    def setUp(self):
        ConfiguracionEmpresa.objects.create(
            nombre_comercial='Empresa Filtros',
            telefono_whatsapp='593999111222',
            ciudad='Ambato',
        )
        self.etapa1 = Etapa.objects.create(nombre='Consulta Nueva', orden=1)
        self.etapa2 = Etapa.objects.create(nombre='Visita Técnica', orden=2)
        self.admin = User.objects.create_superuser('admin_filtros', 'af@test.ec', 'pass12345')
        self.client.force_login(self.admin)

        ahora = timezone.now()
        self.p1 = Prospecto.objects.create(
            nombre='Ana Primero',
            telefono='0991111111',
            ciudad='Ambato',
            servicio_interes='Cocina',
            etapa=self.etapa1,
            valor_estimado=Decimal('500.00'),
        )
        self.p2 = Prospecto.objects.create(
            nombre='Beto Segundo',
            telefono='0992222222',
            ciudad='Quito',
            servicio_interes='Clóset',
            etapa=self.etapa1,
            valor_estimado=Decimal('2500.00'),
        )
        self.p3 = Prospecto.objects.create(
            nombre='Carla Tercero',
            telefono='0993333333',
            ciudad='Ambato',
            servicio_interes='Vidrio',
            etapa=self.etapa2,
            valor_estimado=Decimal('1200.00'),
        )

        # Ajustar fechas de creación para probar rango y orden recientes
        Prospecto.objects.filter(pk=self.p1.pk).update(creado_en=ahora - timedelta(days=10))
        Prospecto.objects.filter(pk=self.p2.pk).update(creado_en=ahora - timedelta(days=3))
        Prospecto.objects.filter(pk=self.p3.pk).update(creado_en=ahora - timedelta(days=1))

    def test_orden_recientes_y_cambio_etapa(self):
        resp_recientes = self.client.get(reverse('crm_dashboard'), {'orden': 'recientes'})
        self.assertEqual(resp_recientes.status_code, 200)
        ids_recientes = [p.pk for p in resp_recientes.context['prospectos']]
        self.assertEqual(ids_recientes, [self.p3.pk, self.p2.pk, self.p1.pk])

        # Cambiar etapa de p1 para que quede primero en cambio_etapa
        self.p1.etapa = self.etapa2
        self.p1.save()
        self.assertIsNotNone(self.p1.ultimo_cambio_etapa)

        resp_cambio = self.client.get(reverse('crm_dashboard'), {'orden': 'cambio_etapa'})
        self.assertEqual(resp_cambio.status_code, 200)
        ids_cambio = [p.pk for p in resp_cambio.context['prospectos']]
        self.assertEqual(ids_cambio[0], self.p1.pk)

    def test_filtro_rango_fechas_combinado(self):
        hoy = timezone.localdate()
        resp = self.client.get(
            reverse('crm_dashboard'),
            {
                'fecha_desde': (hoy - timedelta(days=5)).isoformat(),
                'fecha_hasta': hoy.isoformat(),
                'orden': 'valor_desc',
            },
        )
        self.assertEqual(resp.status_code, 200)
        ids = [p.pk for p in resp.context['prospectos']]
        # p1 es de hace 10 días (excluido); p2 (2500) antes que p3 (1200)
        self.assertEqual(ids, [self.p2.pk, self.p3.pk])

        # Combinado con etapa2 -> solo p3
        resp_comb = self.client.get(
            reverse('crm_dashboard'),
            {
                'fecha_desde': (hoy - timedelta(days=5)).isoformat(),
                'fecha_hasta': hoy.isoformat(),
                'etapa': str(self.etapa2.pk),
            },
        )
        self.assertEqual([p.pk for p in resp_comb.context['prospectos']], [self.p3.pk])


class ConfiguracionPermisosTests(TestCase):
    def setUp(self):
        self.empresa = ConfiguracionEmpresa.objects.create(
            nombre_comercial='Empresa Original',
            telefono_whatsapp='593998000111',
            ciudad='Ambato',
            activo=True,
        )
        self.etapa1 = Etapa.objects.create(nombre='Consulta Nueva', orden=1, color_badge='#2563EB')
        self.etapa2 = Etapa.objects.create(nombre='Cotizado', orden=2, color_badge='#D97706')
        self.admin = User.objects.create_superuser('admin_cfg', 'acfg@test.ec', 'pass12345')
        self.vendedor = User.objects.create_user('vend_cfg', 'vcfg@test.ec', 'pass12345')

    def _crear_png_bytes(self):
        buf = BytesIO()
        img = Image.new('RGB', (16, 16), color=(30, 58, 95))
        img.save(buf, format='PNG')
        return buf.getvalue()

    def test_vendedor_recibe_403_y_admin_accede_configuracion(self):
        url = reverse('crm_configuracion')

        self.client.force_login(self.vendedor)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_puede_actualizar_empresa_con_logo_y_reordenar_etapas(self):
        self.client.force_login(self.admin)
        url = reverse('crm_configuracion')

        logo_valido = SimpleUploadedFile('logo.png', self._crear_png_bytes(), content_type='image/png')
        resp_emp = self.client.post(
            url,
            data={
                'accion': 'guardar_empresa',
                'nombre_comercial': 'AluMueble Renovado',
                'eslogan': 'Calidad superior',
                'descripcion_corta': 'Descripción comercial',
                'telefono_whatsapp': '593999888777',
                'correo': 'hola@renovado.ec',
                'direccion': 'Av. Bolivariana',
                'ciudad': 'Ambato',
                'color_primario': '#123456',
                'color_acento': '#ABCDEF',
                'servicios_destacados': 'Cocinas\nClósets',
                'logo': logo_valido,
            },
        )
        self.assertRedirects(resp_emp, url)
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.nombre_comercial, 'AluMueble Renovado')
        self.assertEqual(self.empresa.color_primario, '#123456')
        self.assertTrue(bool(self.empresa.logo))
        # Limpiar archivo creado en test
        self.empresa.logo.delete(save=False)

        # Rechazar archivo no imagen
        archivo_malo = SimpleUploadedFile('malware.txt', b'no soy imagen', content_type='text/plain')
        resp_bad = self.client.post(
            url,
            data={
                'accion': 'guardar_empresa',
                'nombre_comercial': 'No Debe Guardar',
                'telefono_whatsapp': '593999888777',
                'ciudad': 'Ambato',
                'color_primario': '#123456',
                'color_acento': '#ABCDEF',
                'logo': archivo_malo,
            },
        )
        self.assertEqual(resp_bad.status_code, 200)
        self.empresa.refresh_from_db()
        self.assertEqual(self.empresa.nombre_comercial, 'AluMueble Renovado')

        # Reordenar etapa2 hacia arriba
        resp_mover = self.client.post(
            url,
            data={
                'accion': 'mover_etapa',
                'etapa_id': str(self.etapa2.pk),
                'direccion': 'subir',
            },
        )
        self.assertRedirects(resp_mover, url)
        self.etapa1.refresh_from_db()
        self.etapa2.refresh_from_db()
        self.assertLess(self.etapa2.orden, self.etapa1.orden)


class KanbanYExportacionCSVTests(TestCase):
    def setUp(self):
        ConfiguracionEmpresa.objects.create(
            nombre_comercial='Empresa Kanban',
            telefono_whatsapp='593999111222',
            ciudad='Ambato',
        )
        self.etapa1 = Etapa.objects.create(nombre='Consulta Nueva', orden=1, color_badge='#2563EB')
        self.etapa2 = Etapa.objects.create(nombre='Cotizado', orden=2, color_badge='#D97706')

        self.vendedor1 = User.objects.create_user('vend_k1', 'vk1@test.ec', 'pass12345')
        self.vendedor2 = User.objects.create_user('vend_k2', 'vk2@test.ec', 'pass12345')

        self.p_v1 = Prospecto.objects.create(
            nombre='María Kanban',
            telefono='0991111111',
            ciudad='Ambato',
            servicio_interes='Cocina RH',
            etapa=self.etapa1,
            vendedor=self.vendedor1,
            valor_estimado=Decimal('1800.00'),
        )
        self.p_v2 = Prospecto.objects.create(
            nombre='Pedro Ajeno',
            telefono='0992222222',
            ciudad='Quito',
            servicio_interes='Clóset',
            etapa=self.etapa1,
            vendedor=self.vendedor2,
            valor_estimado=Decimal('950.00'),
        )

    def test_vista_kanban_y_cambio_etapa_con_validacion_403(self):
        self.client.force_login(self.vendedor1)

        resp_kanban = self.client.get(reverse('crm_dashboard'), {'vista': 'kanban'})
        self.assertEqual(resp_kanban.status_code, 200)
        self.assertContains(resp_kanban, 'id="kanban-board"')
        self.assertContains(resp_kanban, 'María Kanban')
        self.assertNotContains(resp_kanban, 'Pedro Ajeno')

        # Mover prospecto propio desde Kanban vía AJAX
        resp_mover = self.client.post(
            reverse('crm_prospecto_mover_etapa', args=[self.p_v1.pk]),
            data={'etapa_id': str(self.etapa2.pk)},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resp_mover.status_code, 200)
        self.assertEqual(resp_mover.json()['etapa_id'], self.etapa2.pk)
        self.p_v1.refresh_from_db()
        self.assertEqual(self.p_v1.etapa, self.etapa2)
        self.assertIsNotNone(self.p_v1.ultimo_cambio_etapa)
        self.assertTrue(
            Actividad.objects.filter(
                prospecto=self.p_v1,
                descripcion__icontains='Kanban',
            ).exists()
        )

        # Intentar mover prospecto de otro vendedor debe devolver 403
        resp_403 = self.client.post(
            reverse('crm_prospecto_mover_etapa', args=[self.p_v2.pk]),
            data={'etapa_id': str(self.etapa2.pk)},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resp_403.status_code, 403)
        self.p_v2.refresh_from_db()
        self.assertEqual(self.p_v2.etapa, self.etapa1)

    def test_exportacion_csv_con_bom_filtros_y_permisos(self):
        self.client.force_login(self.vendedor1)
        resp = self.client.get(reverse('crm_exportar_csv'), {'q': 'María'})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp['Content-Type'].startswith('text/csv'))
        self.assertTrue(resp.content.startswith(b'\xef\xbb\xbf'))

        contenido = resp.content.decode('utf-8-sig')
        self.assertIn('Nombre,Teléfono,Ciudad,Servicio,Etapa,Valor Estimado,Vendedor,Próximo Seguimiento,Origen,Fecha Creación', contenido)
        self.assertIn('María Kanban', contenido)
        self.assertIn('1800.00', contenido)
        self.assertNotIn('Pedro Ajeno', contenido)


class ComandoCargarDemoTests(TestCase):
    def test_cargar_demo_es_idempotente(self):
        out = StringIO()
        call_command('cargar_demo', stdout=out)
        self.assertEqual(ConfiguracionEmpresa.objects.count(), 1)
        self.assertEqual(Etapa.objects.count(), 6)
        self.assertEqual(Prospecto.objects.count(), 8)
        self.assertEqual(Cotizacion.objects.count(), 2)

        # Ejecutar una segunda vez no debe duplicar registros
        call_command('cargar_demo', stdout=out)
        self.assertEqual(ConfiguracionEmpresa.objects.count(), 1)
        self.assertEqual(Etapa.objects.count(), 6)
        self.assertEqual(Prospecto.objects.count(), 8)
        self.assertEqual(Cotizacion.objects.count(), 2)
