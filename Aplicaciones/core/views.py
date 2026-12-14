import ipaddress

from django.core.cache import cache
from django.shortcuts import render

from Aplicaciones.core.forms import (
    SolicitudCotizacionForm,
    generar_token_tiempo,
    limpiar_texto_entrada,
    validar_token_tiempo,
)
from Aplicaciones.core.models import ConfiguracionEmpresa
from Aplicaciones.crm.models import Actividad, Etapa, Prospecto

LANDING_RATE_LIMIT_MAX = 3
LANDING_RATE_LIMIT_WINDOW = 600  # 10 minutos


def obtener_ip_cliente(request):
    """Obtiene la IP del cliente considerando proxies como PythonAnywhere de forma segura."""
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if xff:
        for parte in xff.split(','):
            candidato = parte.strip()
            if not candidato:
                continue
            try:
                return str(ipaddress.ip_address(candidato))
            except ValueError:
                continue

    for header in ('HTTP_X_REAL_IP', 'REMOTE_ADDR'):
        candidato = (request.META.get(header) or '').strip()
        if candidato:
            try:
                return str(ipaddress.ip_address(candidato))
            except ValueError:
                continue

    return 'desconocida'


def landing_view(request):
    """Landing pública corporativa con formulario protegido de captación de prospectos."""
    empresa = ConfiguracionEmpresa.obtener_activa()
    prospecto_creado = None
    whatsapp_confirmacion_url = None
    rate_limit_superado = False

    if request.method == 'POST':
        # 1. Honeypot: si llega con contenido, simular éxito sin guardar nada en BD
        honeypot = (request.POST.get('sitio_web_ref') or '').strip()
        if honeypot:
            nombre_falso = limpiar_texto_entrada(request.POST.get('nombre', '')) or 'Cliente'
            servicio_falso = limpiar_texto_entrada(request.POST.get('servicio_interes', '')) or 'tu proyecto'
            prospecto_creado = Prospecto(
                nombre=nombre_falso[:120],
                servicio_interes=servicio_falso[:200],
            )
            whatsapp_confirmacion_url = empresa.enlace_whatsapp()
            form = SolicitudCotizacionForm(
                empresa=empresa,
                initial={'tiempo_firma': generar_token_tiempo()},
            )
        else:
            token_tiempo = (request.POST.get('tiempo_firma') or '').strip()
            token_valido = validar_token_tiempo(token_tiempo)

            post_data = request.POST.copy()
            if not token_valido:
                post_data['tiempo_firma'] = generar_token_tiempo()

            form = SolicitudCotizacionForm(post_data, empresa=empresa)

            # 2. Trampa de tiempo: rechazar envíos < 2s, manipulados o expirados (> 2h)
            if not token_valido:
                form.is_valid()
                form.add_error(
                    None,
                    'No se pudo validar el tiempo de envío del formulario. '
                    'Por favor, espera un momento e inténtalo nuevamente.',
                )
            else:
                # 3. Rate limiting por IP (máximo 3 envíos cada 10 minutos)
                ip_cliente = obtener_ip_cliente(request)
                cache_key = f'landing_rate_limit:{ip_cliente}'
                intentos = cache.get(cache_key, 0)

                if intentos >= LANDING_RATE_LIMIT_MAX:
                    rate_limit_superado = True
                    form.is_valid()
                    form.add_error(
                        None,
                        'Has superado el límite temporal de envíos desde tu conexión. '
                        'Por favor, intenta nuevamente en unos minutos o escríbenos directo por WhatsApp.',
                    )
                elif form.is_valid():
                    cache.add(cache_key, 0, timeout=LANDING_RATE_LIMIT_WINDOW)
                    try:
                        cache.incr(cache_key)
                    except ValueError:
                        cache.set(cache_key, intentos + 1, LANDING_RATE_LIMIT_WINDOW)

                    primera_etapa = Etapa.objects.order_by('orden', 'id').first()
                    if not primera_etapa:
                        primera_etapa = Etapa.objects.create(
                            nombre='Consulta Nueva',
                            orden=1,
                            color_badge='#2563EB',
                        )

                    prospecto_creado = form.save(commit=False)
                    prospecto_creado.etapa = primera_etapa
                    prospecto_creado.origen = Prospecto.ORIGEN_LANDING
                    prospecto_creado.save()

                    Actividad.objects.create(
                        prospecto=prospecto_creado,
                        tipo=Actividad.TIPO_NOTA,
                        descripcion=(
                            f'Solicitud registrada desde la Landing Web. '
                            f'Servicio: {prospecto_creado.servicio_interes}. '
                            f'Ciudad: {prospecto_creado.ciudad or "No indicada"}.'
                        ),
                    )

                    mensaje_wa = (
                        f'Hola {empresa.nombre_comercial}, soy {prospecto_creado.nombre}. '
                        f'Acabo de enviar una solicitud en su web para "{prospecto_creado.servicio_interes}" '
                        f'en {prospecto_creado.ciudad or empresa.ciudad}. '
                        f'Detalle: {prospecto_creado.medidas_o_detalle[:180]}'
                    )
                    whatsapp_confirmacion_url = empresa.enlace_whatsapp(mensaje_wa)
                    form = SolicitudCotizacionForm(
                        empresa=empresa,
                        initial={'tiempo_firma': generar_token_tiempo()},
                    )
    else:
        form = SolicitudCotizacionForm(
            empresa=empresa,
            initial={'tiempo_firma': generar_token_tiempo()},
        )

    context = {
        'form': form,
        'servicios': empresa.lista_servicios,
        'prospecto_creado': prospecto_creado,
        'whatsapp_confirmacion_url': whatsapp_confirmacion_url,
        'whatsapp_general_url': empresa.enlace_whatsapp(),
        'rate_limit_superado': rate_limit_superado,
    }
    return render(request, 'core/landing.html', context)
