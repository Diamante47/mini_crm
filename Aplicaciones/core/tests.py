import time

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from Aplicaciones.core.forms import generar_token_tiempo
from Aplicaciones.core.models import ConfiguracionEmpresa
from Aplicaciones.crm.models import Actividad, Etapa, Prospecto


class LandingCaptacionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.empresa = ConfiguracionEmpresa.objects.create(
            nombre_comercial='AluMueble Ambato Demo',
            eslogan='Cocinas y vidrio templado',
            descripcion_corta='Especialistas en acabados a medida.',
            telefono_whatsapp='593998451230',
            correo='ventas@alumuebleambato.ec',
            direccion='Av. Cevallos',
            ciudad='Ambato',
            color_primario='#1E3A5F',
            color_acento='#D97706',
            servicios_destacados='Cocinas integrales en melamina RH\nPuertas de vidrio templado',
            activo=True,
        )
        self.etapa_inicial = Etapa.objects.create(
            nombre='Consulta Nueva',
            orden=1,
            color_badge='#2563EB',
        )
        Etapa.objects.create(
            nombre='Cotizado',
            orden=2,
            color_badge='#D97706',
        )

    def tearDown(self):
        cache.clear()

    def _payload_valido(self, **overrides):
        data = {
            'nombre': 'Sofía Guevara',
            'telefono': '0995554433',
            'correo': 'sofia@ejemplo.ec',
            'ciudad': 'Ambato',
            'servicio_interes': 'Cocinas integrales en melamina RH',
            'medidas_o_detalle': 'Cocina de 3 metros lineales en melamina RH blanca.',
            'sitio_web_ref': '',
            'tiempo_firma': generar_token_tiempo(time.time() - 5),
        }
        data.update(overrides)
        return data

    def test_landing_muestra_datos_dinamicos_empresa(self):
        response = self.client.get(reverse('landing'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'AluMueble Ambato Demo')
        self.assertContains(response, 'Cocinas integrales en melamina RH')
        self.assertContains(response, 'https://wa.me/593998451230')
        self.assertContains(response, 'name="tiempo_firma"')
        self.assertContains(response, 'name="sitio_web_ref"')

    def test_creacion_prospecto_desde_landing_en_primera_etapa(self):
        response = self.client.post(reverse('landing'), data=self._payload_valido())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Solicitud recibida con éxito')
        self.assertContains(response, 'https://wa.me/593998451230')

        self.assertEqual(Prospecto.objects.count(), 1)
        prospecto = Prospecto.objects.first()
        self.assertEqual(prospecto.nombre, 'Sofía Guevara')
        self.assertEqual(prospecto.etapa, self.etapa_inicial)
        self.assertEqual(prospecto.origen, Prospecto.ORIGEN_LANDING)
        self.assertIsNone(prospecto.vendedor)
        self.assertEqual(Actividad.objects.filter(prospecto=prospecto).count(), 1)

    def test_honeypot_retorna_exito_falso_sin_crear_prospecto(self):
        payload = self._payload_valido(sitio_web_ref='https://bot-spam.example.com')
        response = self.client.post(reverse('landing'), data=payload)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Solicitud recibida con éxito')
        self.assertEqual(Prospecto.objects.count(), 0)
        self.assertEqual(Actividad.objects.count(), 0)

    def test_time_trap_rechaza_envio_rapido_firma_invalida_o_expirada(self):
        # Menos de 2 segundos
        resp_rapido = self.client.post(
            reverse('landing'),
            data=self._payload_valido(tiempo_firma=generar_token_tiempo(time.time() - 0.5)),
        )
        self.assertEqual(resp_rapido.status_code, 200)
        self.assertEqual(Prospecto.objects.count(), 0)

        # Firma manipulada
        resp_invalido = self.client.post(
            reverse('landing'),
            data=self._payload_valido(tiempo_firma='token-falso'),
        )
        self.assertEqual(resp_invalido.status_code, 200)
        self.assertEqual(Prospecto.objects.count(), 0)

        # Expirado (> 2 horas)
        resp_expirado = self.client.post(
            reverse('landing'),
            data=self._payload_valido(tiempo_firma=generar_token_tiempo(time.time() - 7300)),
        )
        self.assertEqual(resp_expirado.status_code, 200)
        self.assertEqual(Prospecto.objects.count(), 0)

    def test_rate_limiting_por_ip_bloquea_cuarto_envio(self):
        url = reverse('landing')
        for idx in range(3):
            resp = self.client.post(
                url,
                data=self._payload_valido(nombre=f'Cliente {idx + 1}'),
                HTTP_X_FORWARDED_FOR='190.15.10.25',
            )
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'Solicitud recibida con éxito')

        self.assertEqual(Prospecto.objects.count(), 3)

        # Cuarto envío desde la misma IP debe bloquearse amigablemente
        resp_bloqueado = self.client.post(
            url,
            data=self._payload_valido(nombre='Cliente Bloqueado'),
            HTTP_X_FORWARDED_FOR='190.15.10.25',
        )
        self.assertEqual(resp_bloqueado.status_code, 200)
        self.assertContains(resp_bloqueado, 'WhatsApp')
        self.assertEqual(Prospecto.objects.count(), 3)

        # Otra IP diferente sí puede enviar
        resp_otra_ip = self.client.post(
            url,
            data=self._payload_valido(nombre='Cliente Otra IP'),
            HTTP_X_FORWARDED_FOR='190.15.10.99',
        )
        self.assertEqual(resp_otra_ip.status_code, 200)
        self.assertEqual(Prospecto.objects.count(), 4)

    def test_validacion_nombre_sin_url_y_telefono_ecuatoriano(self):
        resp_url = self.client.post(
            reverse('landing'),
            data=self._payload_valido(nombre='Visita https://spam.ec'),
        )
        self.assertEqual(resp_url.status_code, 200)
        self.assertEqual(Prospecto.objects.count(), 0)

        resp_tel_mal = self.client.post(
            reverse('landing'),
            data=self._payload_valido(telefono='12345'),
        )
        self.assertEqual(resp_tel_mal.status_code, 200)
        self.assertEqual(Prospecto.objects.count(), 0)

        resp_tel_593 = self.client.post(
            reverse('landing'),
            data=self._payload_valido(telefono='+593 99 555 4433'),
        )
        self.assertEqual(resp_tel_593.status_code, 200)
        self.assertEqual(Prospecto.objects.count(), 1)

    def test_control_boton_crm_header_y_acceso_equipo_footer(self):
        # Con mostrar_boton_crm_header=True (por defecto)
        resp_visible = self.client.get(reverse('landing'))
        self.assertEqual(resp_visible.status_code, 200)
        self.assertContains(resp_visible, 'Acceso CRM')
        self.assertContains(resp_visible, 'Acceso equipo')

        # Al desactivarlo, se oculta del header pero permanece en el footer
        self.empresa.mostrar_boton_crm_header = False
        self.empresa.save()
        resp_oculto = self.client.get(reverse('landing'))
        self.assertEqual(resp_oculto.status_code, 200)
        self.assertNotContains(resp_oculto, 'Acceso CRM')
        self.assertContains(resp_oculto, 'Acceso equipo')
