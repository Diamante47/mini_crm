import csv
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import json
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, ProtectedError, Q, Sum, Value, When
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from Aplicaciones.core.models import ConfiguracionEmpresa
from Aplicaciones.crm.forms import (
    ActividadForm,
    ConfiguracionEmpresaForm,
    CotizacionForm,
    EtapaForm,
    ProspectoCrearForm,
    ProspectoSeguimientoForm,
)
from Aplicaciones.crm.models import (
    Actividad,
    Cotizacion,
    Etapa,
    ItemCotizacion,
    Prospecto,
)


def es_administrador(user):
    return bool(user.is_superuser or user.is_staff)


def prospectos_visibles_para(user):
    """Admin ve todo; un vendedor solo ve los asignados a él o sin asignar."""
    qs = Prospecto.objects.select_related('etapa', 'vendedor')
    if es_administrador(user):
        return qs
    return qs.filter(Q(vendedor=user) | Q(vendedor__isnull=True))


def obtener_prospecto_autorizado(user, pk):
    prospecto = get_object_or_404(
        Prospecto.objects.select_related('etapa', 'vendedor'),
        pk=pk,
    )
    if not es_administrador(user) and prospecto.vendedor_id not in (None, user.id):
        raise PermissionDenied('No tienes permiso para acceder a este prospecto.')
    return prospecto


def obtener_cotizacion_autorizada(user, pk):
    cotizacion = get_object_or_404(
        Cotizacion.objects.select_related(
            'prospecto',
            'prospecto__etapa',
            'prospecto__vendedor',
            'creado_por',
        ).prefetch_related('items'),
        pk=pk,
    )
    if not es_administrador(user) and cotizacion.prospecto.vendedor_id not in (None, user.id):
        raise PermissionDenied('No tienes permiso para acceder a esta cotización.')
    return cotizacion


def _parsear_fecha_iso(valor):
    if not valor:
        return None
    try:
        return date.fromisoformat(valor.strip())
    except ValueError:
        return None


def _url_con_filtros(base_url, params_activos, **cambios):
    params = params_activos.copy()
    for clave, valor in cambios.items():
        if valor in (None, ''):
            params.pop(clave, None)
        else:
            params[clave] = str(valor)
    if params.get('orden') == 'urgencia':
        params.pop('orden', None)
    if params.get('vista') == 'lista':
        params.pop('vista', None)
    qs = urlencode(params)
    return f'{base_url}?{qs}' if qs else base_url


def _redirigir_seguro(request, fallback_url):
    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback_url)


OPCIONES_ORDEN_DASHBOARD = [
    ('urgencia', 'Urgencia de seguimiento'),
    ('recientes', 'Más recientes primero'),
    ('cambio_etapa', 'Último cambio de etapa'),
    ('valor_desc', 'Mayor valor estimado'),
]


def _filtrar_prospectos_dashboard(request, base_qs, hoy, primera_etapa):
    """Aplica filtros combinables y ordenamiento compartidos entre Dashboard, Kanban y CSV."""
    etapa_id = request.GET.get('etapa', '').strip()
    busqueda = request.GET.get('q', '').strip()
    urgencia = request.GET.get('urgencia', '').strip()
    if urgencia not in ('nuevos', 'hoy', 'vencidos'):
        urgencia = ''

    fecha_desde = _parsear_fecha_iso(request.GET.get('fecha_desde', ''))
    fecha_hasta = _parsear_fecha_iso(request.GET.get('fecha_hasta', ''))
    if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
        fecha_desde, fecha_hasta = fecha_hasta, fecha_desde

    ordenes_validos = {clave for clave, _ in OPCIONES_ORDEN_DASHBOARD}
    orden = request.GET.get('orden', 'urgencia').strip()
    if orden not in ordenes_validos:
        orden = 'urgencia'

    prospectos_qs = base_qs
    if etapa_id.isdigit():
        prospectos_qs = prospectos_qs.filter(etapa_id=int(etapa_id))

    if busqueda:
        prospectos_qs = prospectos_qs.filter(
            Q(nombre__icontains=busqueda)
            | Q(telefono__icontains=busqueda)
            | Q(ciudad__icontains=busqueda)
            | Q(servicio_interes__icontains=busqueda)
        )

    if urgencia == 'vencidos':
        prospectos_qs = prospectos_qs.filter(
            etapa__es_ganada=False,
            etapa__es_perdida=False,
            fecha_proximo_seguimiento__lt=hoy,
        )
    elif urgencia == 'hoy':
        prospectos_qs = prospectos_qs.filter(
            etapa__es_ganada=False,
            etapa__es_perdida=False,
            fecha_proximo_seguimiento=hoy,
        )
    elif urgencia == 'nuevos' and primera_etapa:
        prospectos_qs = prospectos_qs.filter(etapa=primera_etapa)

    if fecha_desde:
        prospectos_qs = prospectos_qs.filter(creado_en__date__gte=fecha_desde)
    if fecha_hasta:
        prospectos_qs = prospectos_qs.filter(creado_en__date__lte=fecha_hasta)

    if orden == 'recientes':
        prospectos_qs = prospectos_qs.order_by('-creado_en', '-id')
    elif orden == 'cambio_etapa':
        prospectos_qs = prospectos_qs.order_by(
            F('ultimo_cambio_etapa').desc(nulls_last=True),
            '-actualizado_en',
            '-id',
        )
    elif orden == 'valor_desc':
        prospectos_qs = prospectos_qs.order_by('-valor_estimado', '-creado_en', '-id')
    else:
        prospectos_qs = (
            prospectos_qs.annotate(
                prioridad_urgencia=Case(
                    When(Q(etapa__es_ganada=True) | Q(etapa__es_perdida=True), then=Value(4)),
                    When(fecha_proximo_seguimiento__lt=hoy, then=Value(0)),
                    When(fecha_proximo_seguimiento=hoy, then=Value(1)),
                    When(fecha_proximo_seguimiento__gt=hoy, then=Value(2)),
                    default=Value(3),
                    output_field=IntegerField(),
                )
            )
            .order_by('prioridad_urgencia', 'fecha_proximo_seguimiento', '-creado_en')
        )

    filtros = {
        'etapa_id': etapa_id,
        'busqueda': busqueda,
        'urgencia': urgencia,
        'fecha_desde_str': fecha_desde.isoformat() if fecha_desde else '',
        'fecha_hasta_str': fecha_hasta.isoformat() if fecha_hasta else '',
        'orden': orden,
    }
    return prospectos_qs, filtros


@login_required
def dashboard_view(request):
    """Dashboard comercial con KPIs, filtros combinables, vista Lista/Kanban y exportación."""
    hoy = timezone.localdate()
    empresa = ConfiguracionEmpresa.obtener_activa()
    base_qs = prospectos_visibles_para(request.user)

    etapas = list(Etapa.objects.all())
    primera_etapa = etapas[0] if etapas else None

    abiertos_qs = base_qs.filter(etapa__es_ganada=False, etapa__es_perdida=False)
    kpi_nuevos = base_qs.filter(etapa=primera_etapa).count() if primera_etapa else 0
    kpi_hoy = abiertos_qs.filter(fecha_proximo_seguimiento=hoy).count()
    kpi_vencidos = abiertos_qs.filter(fecha_proximo_seguimiento__lt=hoy).count()
    kpi_monto_negociacion = (
        abiertos_qs.aggregate(total=Sum('valor_estimado'))['total'] or Decimal('0.00')
    )

    conteos_raw = (
        base_qs.values('etapa_id')
        .annotate(total=Count('id'))
    )
    conteos_etapa = {row['etapa_id']: row['total'] for row in conteos_raw}

    vista = request.GET.get('vista', 'lista').strip().lower()
    if vista not in ('lista', 'kanban'):
        vista = 'lista'

    prospectos_qs, filtros = _filtrar_prospectos_dashboard(
        request,
        base_qs,
        hoy,
        primera_etapa,
    )
    etapa_id = filtros['etapa_id']
    busqueda = filtros['busqueda']
    urgencia = filtros['urgencia']
    fecha_desde_str = filtros['fecha_desde_str']
    fecha_hasta_str = filtros['fecha_hasta_str']
    orden = filtros['orden']

    prospectos_lista = list(prospectos_qs)
    for prospecto in prospectos_lista:
        prospecto.whatsapp_url = prospecto.construir_enlace_whatsapp(empresa.nombre_comercial)

    # Construcción de enlaces combinables preservando parámetros GET activos
    dashboard_url = reverse('crm_dashboard')
    params_activos = {}
    if etapa_id.isdigit():
        params_activos['etapa'] = etapa_id
    if busqueda:
        params_activos['q'] = busqueda
    if urgencia:
        params_activos['urgencia'] = urgencia
    if fecha_desde_str:
        params_activos['fecha_desde'] = fecha_desde_str
    if fecha_hasta_str:
        params_activos['fecha_hasta'] = fecha_hasta_str
    if orden != 'urgencia':
        params_activos['orden'] = orden
    if vista != 'lista':
        params_activos['vista'] = vista

    for etapa in etapas:
        etapa.total_prospectos = conteos_etapa.get(etapa.id, 0)
        etapa.url_filtro = _url_con_filtros(dashboard_url, params_activos, etapa=etapa.id)

    kanban_columnas = []
    if vista == 'kanban':
        por_etapa = {etapa.id: [] for etapa in etapas}
        for p in prospectos_lista:
            if p.etapa_id in por_etapa:
                por_etapa[p.etapa_id].append(p)
        for etapa in etapas:
            items_col = por_etapa.get(etapa.id, [])
            monto_col = sum((item.valor_estimado or Decimal('0.00')) for item in items_col)
            kanban_columnas.append({
                'etapa': etapa,
                'prospectos': items_col,
                'total': len(items_col),
                'monto_total': monto_col,
            })

    hoy_iso = hoy.isoformat()
    hace_7d_iso = (hoy - timedelta(days=6)).isoformat()
    inicio_mes_iso = hoy.replace(day=1).isoformat()

    if not fecha_desde_str and not fecha_hasta_str:
        rango_fechas_activo = 'todos'
    elif fecha_desde_str == hoy_iso and fecha_hasta_str == hoy_iso:
        rango_fechas_activo = 'hoy'
    elif fecha_desde_str == hace_7d_iso and fecha_hasta_str == hoy_iso:
        rango_fechas_activo = '7d'
    elif fecha_desde_str == inicio_mes_iso and fecha_hasta_str == hoy_iso:
        rango_fechas_activo = 'mes'
    else:
        rango_fechas_activo = 'personalizado'

    hay_filtros_activos = bool(
        busqueda
        or etapa_id.isdigit()
        or urgencia
        or fecha_desde_str
        or fecha_hasta_str
        or orden != 'urgencia'
    )

    params_sin_vista = {k: v for k, v in params_activos.items() if k != 'vista'}
    url_exportar_csv = _url_con_filtros(reverse('crm_exportar_csv'), params_sin_vista)

    context = {
        'prospectos': prospectos_lista,
        'etapas': etapas,
        'kanban_columnas': kanban_columnas,
        'vista': vista,
        'etapa_seleccionada': int(etapa_id) if etapa_id.isdigit() else None,
        'busqueda': busqueda,
        'urgencia': urgencia,
        'fecha_desde': fecha_desde_str,
        'fecha_hasta': fecha_hasta_str,
        'orden': orden,
        'opciones_orden': OPCIONES_ORDEN_DASHBOARD,
        'rango_fechas_activo': rango_fechas_activo,
        'hay_filtros_activos': hay_filtros_activos,
        'url_vista_lista': _url_con_filtros(dashboard_url, params_activos, vista='lista'),
        'url_vista_kanban': _url_con_filtros(dashboard_url, params_activos, vista='kanban'),
        'url_limpiar_filtros': _url_con_filtros(dashboard_url, {'vista': vista} if vista != 'lista' else {}),
        'url_exportar_csv': url_exportar_csv,
        'url_todas_etapas': _url_con_filtros(dashboard_url, params_activos, etapa=None),
        'url_kpi_nuevos': _url_con_filtros(dashboard_url, params_activos, urgencia='nuevos'),
        'url_kpi_hoy': _url_con_filtros(dashboard_url, params_activos, urgencia='hoy'),
        'url_kpi_vencidos': _url_con_filtros(dashboard_url, params_activos, urgencia='vencidos'),
        'url_kpi_sin_urgencia': _url_con_filtros(dashboard_url, params_activos, urgencia=None),
        'url_fecha_todos': _url_con_filtros(dashboard_url, params_activos, fecha_desde=None, fecha_hasta=None),
        'url_fecha_hoy': _url_con_filtros(dashboard_url, params_activos, fecha_desde=hoy_iso, fecha_hasta=hoy_iso),
        'url_fecha_7d': _url_con_filtros(dashboard_url, params_activos, fecha_desde=hace_7d_iso, fecha_hasta=hoy_iso),
        'url_fecha_mes': _url_con_filtros(dashboard_url, params_activos, fecha_desde=inicio_mes_iso, fecha_hasta=hoy_iso),
        'total_visible': base_qs.count(),
        'kpi_nuevos': kpi_nuevos,
        'kpi_hoy': kpi_hoy,
        'kpi_vencidos': kpi_vencidos,
        'kpi_monto_negociacion': kpi_monto_negociacion,
        'es_admin': es_administrador(request.user),
        'hoy': hoy,
    }
    return render(request, 'crm/dashboard.html', context)


@login_required
def exportar_csv_view(request):
    """Exporta los prospectos visibles y filtrados a CSV con BOM UTF-8 compatible con Excel."""
    hoy = timezone.localdate()
    base_qs = prospectos_visibles_para(request.user)
    primera_etapa = Etapa.objects.order_by('orden', 'id').first()

    prospectos_qs, _ = _filtrar_prospectos_dashboard(
        request,
        base_qs,
        hoy,
        primera_etapa,
    )

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="prospectos_crm_{hoy.strftime("%Y%m%d")}.csv"'
    response.write('\ufeff')

    writer = csv.writer(response)
    writer.writerow([
        'Nombre',
        'Teléfono',
        'Ciudad',
        'Servicio',
        'Etapa',
        'Valor Estimado',
        'Vendedor',
        'Próximo Seguimiento',
        'Origen',
        'Fecha Creación',
    ])

    for p in prospectos_qs:
        writer.writerow([
            p.nombre,
            p.telefono,
            p.ciudad,
            p.servicio_interes,
            p.etapa.nombre,
            f'{p.valor_estimado:.2f}',
            p.vendedor.username if p.vendedor else 'Sin asignar',
            p.fecha_proximo_seguimiento.strftime('%Y-%m-%d') if p.fecha_proximo_seguimiento else '',
            p.origen,
            timezone.localtime(p.creado_en).strftime('%Y-%m-%d %H:%M'),
        ])

    return response


@login_required
@require_POST
def prospecto_mover_etapa_view(request, pk):
    """Actualiza la etapa de un prospecto desde el tablero Kanban con verificación de permisos."""
    prospecto = obtener_prospecto_autorizado(request.user, pk)

    es_json = (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in (request.headers.get('Accept') or '')
        or (request.content_type or '').startswith('application/json')
    )

    etapa_id_raw = request.POST.get('etapa_id', '').strip()
    if not etapa_id_raw and (request.content_type or '').startswith('application/json'):
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
            etapa_id_raw = str(payload.get('etapa_id', '')).strip()
        except (ValueError, UnicodeDecodeError):
            etapa_id_raw = ''

    if not etapa_id_raw.isdigit():
        if es_json:
            return JsonResponse({'ok': False, 'error': 'Etapa inválida.'}, status=400)
        messages.error(request, 'No se pudo cambiar la etapa: etapa inválida.')
        return _redirigir_seguro(request, f"{reverse('crm_dashboard')}?vista=kanban")

    nueva_etapa = get_object_or_404(Etapa, pk=int(etapa_id_raw))
    etapa_anterior = prospecto.etapa

    if etapa_anterior.pk != nueva_etapa.pk:
        with transaction.atomic():
            prospecto.etapa = nueva_etapa
            prospecto.save()
            Actividad.objects.create(
                prospecto=prospecto,
                usuario=request.user,
                tipo=Actividad.TIPO_NOTA,
                descripcion=f'Cambio de etapa en Kanban: "{etapa_anterior.nombre}" → "{nueva_etapa.nombre}".',
            )

    if es_json:
        return JsonResponse({
            'ok': True,
            'prospecto_id': prospecto.pk,
            'etapa_id': nueva_etapa.pk,
            'etapa_nombre': nueva_etapa.nombre,
            'estado_seguimiento': prospecto.estado_seguimiento,
        })

    messages.success(request, f'"{prospecto.nombre}" movido a "{nueva_etapa.nombre}".')
    return _redirigir_seguro(request, f"{reverse('crm_dashboard')}?vista=kanban")


@login_required
def prospecto_crear_view(request):
    """Permite registrar un nuevo prospecto directamente desde el CRM."""
    empresa = ConfiguracionEmpresa.obtener_activa()
    if request.method == 'POST':
        form = ProspectoCrearForm(request.POST, usuario=request.user, empresa=empresa)
        if form.is_valid():
            prospecto = form.save(commit=False)
            if not es_administrador(request.user):
                prospecto.vendedor = request.user
            prospecto.save()
            Actividad.objects.create(
                prospecto=prospecto,
                usuario=request.user,
                tipo=Actividad.TIPO_NOTA,
                descripcion=f'Prospecto registrado manualmente en el CRM (Origen: {prospecto.origen}).',
            )
            messages.success(request, f'Prospecto "{prospecto.nombre}" creado correctamente.')
            return redirect('crm_prospecto_detalle', pk=prospecto.pk)
    else:
        form = ProspectoCrearForm(usuario=request.user, empresa=empresa)

    return render(request, 'crm/prospecto_crear.html', {'form': form})


@login_required
def prospecto_detalle_view(request, pk):
    """Ficha del prospecto: cambio rápido de etapa/seguimiento, actividades y cotizaciones."""
    prospecto = obtener_prospecto_autorizado(request.user, pk)
    empresa = ConfiguracionEmpresa.obtener_activa()

    seguimiento_form = ProspectoSeguimientoForm(instance=prospecto, usuario=request.user)
    actividad_form = ActividadForm()

    if request.method == 'POST':
        accion = request.POST.get('accion', '')

        if accion == 'actualizar_seguimiento':
            etapa_anterior = prospecto.etapa
            fecha_anterior = prospecto.fecha_proximo_seguimiento
            seguimiento_form = ProspectoSeguimientoForm(
                request.POST,
                instance=prospecto,
                usuario=request.user,
            )
            if seguimiento_form.is_valid():
                actualizado = seguimiento_form.save()
                cambios = []
                if etapa_anterior.pk != actualizado.etapa.pk:
                    cambios.append(f'Etapa: "{etapa_anterior.nombre}" → "{actualizado.etapa.nombre}"')
                if fecha_anterior != actualizado.fecha_proximo_seguimiento:
                    nueva_fecha = (
                        actualizado.fecha_proximo_seguimiento.strftime('%d/%m/%Y')
                        if actualizado.fecha_proximo_seguimiento
                        else 'Sin fecha'
                    )
                    cambios.append(f'Próximo seguimiento: {nueva_fecha}')
                if cambios:
                    Actividad.objects.create(
                        prospecto=actualizado,
                        usuario=request.user,
                        tipo=Actividad.TIPO_NOTA,
                        descripcion='Actualización comercial: ' + ' | '.join(cambios),
                    )
                messages.success(request, 'Datos de seguimiento actualizados correctamente.')
                return redirect('crm_prospecto_detalle', pk=prospecto.pk)

        elif accion == 'registrar_actividad':
            actividad_form = ActividadForm(request.POST)
            if actividad_form.is_valid():
                actividad = actividad_form.save(commit=False)
                actividad.prospecto = prospecto
                actividad.usuario = request.user
                actividad.save()
                messages.success(request, 'Actividad registrada en el historial.')
                return redirect('crm_prospecto_detalle', pk=prospecto.pk)

        elif accion == 'tomar_prospecto':
            if prospecto.vendedor is None:
                prospecto.vendedor = request.user
                prospecto.save(update_fields=['vendedor', 'actualizado_en'])
                Actividad.objects.create(
                    prospecto=prospecto,
                    usuario=request.user,
                    tipo=Actividad.TIPO_NOTA,
                    descripcion=f'Prospecto asignado a {request.user.get_full_name() or request.user.username}.',
                )
                messages.success(request, 'Te has asignado este prospecto.')
            return redirect('crm_prospecto_detalle', pk=prospecto.pk)

    actividades = prospecto.actividades.select_related('usuario').all()
    cotizaciones = prospecto.cotizaciones.prefetch_related('items').all()

    context = {
        'prospecto': prospecto,
        'seguimiento_form': seguimiento_form,
        'actividad_form': actividad_form,
        'actividades': actividades,
        'cotizaciones': cotizaciones,
        'whatsapp_url': prospecto.construir_enlace_whatsapp(empresa.nombre_comercial),
        'es_admin': es_administrador(request.user),
    }
    return render(request, 'crm/prospecto_detalle.html', context)


def _constructor_cotizacion(request, prospecto, cotizacion_origen=None):
    """Constructor compartido para crear o duplicar una proforma con guardado atómico."""
    errores_items = []
    items_previos = []

    if request.method == 'POST':
        form = CotizacionForm(request.POST)
        descripciones = request.POST.getlist('item_descripcion[]')
        cantidades = request.POST.getlist('item_cantidad[]')
        precios = request.POST.getlist('item_precio[]')

        items_validos = []
        total_filas = max(len(descripciones), len(cantidades), len(precios))
        for idx in range(total_filas):
            desc = (descripciones[idx] if idx < len(descripciones) else '').strip()
            cant_str = (cantidades[idx] if idx < len(cantidades) else '').strip().replace(',', '.')
            precio_str = (precios[idx] if idx < len(precios) else '').strip().replace(',', '.')

            if not desc and not cant_str and not precio_str:
                continue

            items_previos.append({
                'descripcion': desc,
                'cantidad': cant_str or '1',
                'precio_unitario': precio_str or '0.00',
            })

            if not desc:
                errores_items.append(f'La fila #{idx + 1} requiere una descripción.')
                continue

            try:
                cantidad_dec = Decimal(cant_str)
                precio_dec = Decimal(precio_str)
                if cantidad_dec <= 0:
                    errores_items.append(f'La cantidad en la fila #{idx + 1} debe ser mayor a 0.')
                    continue
                if precio_dec < 0:
                    errores_items.append(f'El precio unitario en la fila #{idx + 1} no puede ser negativo.')
                    continue
            except (InvalidOperation, ValueError):
                errores_items.append(f'Revisa los valores numéricos de la fila #{idx + 1}.')
                continue

            items_validos.append({
                'descripcion': desc,
                'cantidad': cantidad_dec,
                'precio_unitario': precio_dec,
            })

        if not items_validos and not errores_items:
            errores_items.append('Agrega al menos un ítem válido para generar la cotización.')

        if form.is_valid() and items_validos and not errores_items:
            with transaction.atomic():
                cotizacion = form.save(commit=False)
                cotizacion.prospecto = prospecto
                cotizacion.creado_por = request.user
                cotizacion.save()

                for item_data in items_validos:
                    ItemCotizacion.objects.create(
                        cotizacion=cotizacion,
                        descripcion=item_data['descripcion'],
                        cantidad=item_data['cantidad'],
                        precio_unitario=item_data['precio_unitario'],
                    )

                cotizacion.refresh_from_db()

                # Actualizar valor estimado del prospecto con la última cotización generada
                prospecto.valor_estimado = cotizacion.total
                etapa_cotizado = Etapa.objects.filter(nombre__iexact='Cotizado').first()
                if etapa_cotizado and not prospecto.etapa.es_cerrada and prospecto.etapa.orden < etapa_cotizado.orden:
                    prospecto.etapa = etapa_cotizado
                prospecto.save(update_fields=['valor_estimado', 'etapa', 'actualizado_en'])

                nota_origen = f' (duplicada desde {cotizacion_origen.numero_correlativo})' if cotizacion_origen else ''
                Actividad.objects.create(
                    prospecto=prospecto,
                    usuario=request.user,
                    tipo=Actividad.TIPO_COTIZACION,
                    descripcion=(
                        f'Se generó la proforma {cotizacion.numero_correlativo}{nota_origen} '
                        f'por ${cotizacion.total:.2f} USD '
                        f'(anticipo {cotizacion.porcentaje_anticipo:.0f}%: ${cotizacion.monto_anticipo:.2f} USD).'
                    ),
                )

            messages.success(
                request,
                f'Cotización {cotizacion.numero_correlativo} creada por ${cotizacion.total:.2f} USD.',
            )
            return redirect('crm_cotizacion_imprimir', pk=cotizacion.pk)
    else:
        if cotizacion_origen:
            form = CotizacionForm(initial={
                'fecha': timezone.localdate(),
                'validez_dias': cotizacion_origen.validez_dias,
                'porcentaje_anticipo': cotizacion_origen.porcentaje_anticipo,
                'tipo_iva': cotizacion_origen.tipo_iva,
                'estado': Cotizacion.ESTADO_ENVIADA,
                'notas_condiciones': cotizacion_origen.notas_condiciones,
            })
            items_origen = list(cotizacion_origen.items.all())
            items_previos = [
                {
                    'descripcion': item.descripcion,
                    'cantidad': f'{item.cantidad:.2f}',
                    'precio_unitario': f'{item.precio_unitario:.2f}',
                }
                for item in items_origen
            ]
        else:
            form = CotizacionForm(initial={'fecha': timezone.localdate()})

        if not items_previos:
            items_previos = [
                {
                    'descripcion': prospecto.servicio_interes,
                    'cantidad': '1',
                    'precio_unitario': f'{prospecto.valor_estimado:.2f}' if prospecto.valor_estimado > 0 else '',
                }
            ]

    context = {
        'prospecto': prospecto,
        'form': form,
        'items_previos': items_previos,
        'errores_items': errores_items,
        'cotizacion_origen': cotizacion_origen,
    }
    return render(request, 'crm/cotizar.html', context)


@login_required
def prospecto_cotizar_view(request, pk):
    """Constructor dinámico de proforma con cálculo en vivo y guardado atómico."""
    prospecto = obtener_prospecto_autorizado(request.user, pk)
    return _constructor_cotizacion(request, prospecto)


@login_required
def cotizacion_duplicar_view(request, pk):
    """Abre el constructor precargado a partir de una cotización existente para crear una nueva versión."""
    cotizacion_origen = obtener_cotizacion_autorizada(request.user, pk)
    return _constructor_cotizacion(
        request,
        cotizacion_origen.prospecto,
        cotizacion_origen=cotizacion_origen,
    )


@login_required
@require_POST
def cotizacion_cambiar_estado_view(request, pk):
    """Cambia el estado de una cotización y ejecuta las acciones comerciales asociadas."""
    cotizacion = obtener_cotizacion_autorizada(request.user, pk)
    prospecto = cotizacion.prospecto
    nuevo_estado = (request.POST.get('estado') or '').strip().upper()
    estados_validos = {clave for clave, _ in Cotizacion.ESTADO_CHOICES}

    if nuevo_estado not in estados_validos:
        messages.error(request, 'Estado de cotización no válido.')
        return _redirigir_seguro(request, reverse('crm_prospecto_detalle', args=[prospecto.pk]))

    with transaction.atomic():
        if nuevo_estado == Cotizacion.ESTADO_APROBADA:
            cotizacion.estado = Cotizacion.ESTADO_APROBADA
            cotizacion.save(update_fields=['estado'])

            # Cerrar como rechazadas las demás cotizaciones abiertas del prospecto
            Cotizacion.objects.filter(
                prospecto=prospecto,
                estado__in=[Cotizacion.ESTADO_BORRADOR, Cotizacion.ESTADO_ENVIADA],
            ).exclude(pk=cotizacion.pk).update(estado=Cotizacion.ESTADO_RECHAZADA)

            etapa_ganada = Etapa.objects.filter(es_ganada=True).order_by('orden', 'id').first()
            prospecto.valor_estimado = cotizacion.total
            if etapa_ganada:
                prospecto.etapa = etapa_ganada
            prospecto.save(update_fields=['valor_estimado', 'etapa', 'actualizado_en'])

            Actividad.objects.create(
                prospecto=prospecto,
                usuario=request.user,
                tipo=Actividad.TIPO_COTIZACION,
                descripcion=(
                    f'Proforma {cotizacion.numero_correlativo} marcada como APROBADA '
                    f'por ${cotizacion.total:.2f} USD '
                    f'(anticipo esperado {cotizacion.porcentaje_anticipo:.0f}%: ${cotizacion.monto_anticipo:.2f} USD).'
                ),
            )
            messages.success(
                request,
                f'Proforma {cotizacion.numero_correlativo} aprobada. Prospecto actualizado por ${cotizacion.total:.2f} USD.',
            )
        elif nuevo_estado == Cotizacion.ESTADO_RECHAZADA:
            cotizacion.estado = Cotizacion.ESTADO_RECHAZADA
            cotizacion.save(update_fields=['estado'])
            Actividad.objects.create(
                prospecto=prospecto,
                usuario=request.user,
                tipo=Actividad.TIPO_COTIZACION,
                descripcion=f'Proforma {cotizacion.numero_correlativo} marcada como RECHAZADA.',
            )
            messages.info(request, f'Proforma {cotizacion.numero_correlativo} marcada como rechazada.')
        else:
            cotizacion.estado = nuevo_estado
            cotizacion.save(update_fields=['estado'])
            Actividad.objects.create(
                prospecto=prospecto,
                usuario=request.user,
                tipo=Actividad.TIPO_COTIZACION,
                descripcion=f'Proforma {cotizacion.numero_correlativo} actualizada a estado {cotizacion.get_estado_display()}.',
            )
            messages.success(
                request,
                f'Proforma {cotizacion.numero_correlativo} actualizada a {cotizacion.get_estado_display()}.',
            )

    return _redirigir_seguro(request, reverse('crm_prospecto_detalle', args=[prospecto.pk]))


@login_required
def cotizacion_imprimir_view(request, pk):
    """Vista imprimible profesional de la proforma con soporte @media print."""
    cotizacion = obtener_cotizacion_autorizada(request.user, pk)

    empresa = ConfiguracionEmpresa.obtener_activa()
    url_publica = request.build_absolute_uri(
        reverse('proforma_publica', args=[cotizacion.token_publico])
    )
    context = {
        'cotizacion': cotizacion,
        'prospecto': cotizacion.prospecto,
        'items': cotizacion.items.all(),
        'whatsapp_cotizacion_url': cotizacion.construir_enlace_whatsapp(
            empresa.nombre_comercial,
            url_publica=url_publica,
        ),
        'url_publica_proforma': url_publica,
        'es_vista_publica': False,
    }
    return render(request, 'crm/cotizacion_imprimir.html', context)


def cotizacion_publica_view(request, token):
    """Vista pública de solo lectura de una proforma mediante su token UUID."""
    cotizacion = get_object_or_404(
        Cotizacion.objects.select_related(
            'prospecto',
            'creado_por',
        ).prefetch_related('items'),
        token_publico=token,
    )
    context = {
        'cotizacion': cotizacion,
        'prospecto': cotizacion.prospecto,
        'items': cotizacion.items.all(),
        'es_vista_publica': True,
    }
    return render(request, 'crm/cotizacion_imprimir.html', context)


@login_required
def configuracion_view(request):
    """Panel propio de configuración de empresa y etapas (solo administradores)."""
    if not es_administrador(request.user):
        raise PermissionDenied('No tienes permiso para acceder a la configuración del CRM.')

    empresa_db = ConfiguracionEmpresa.objects.filter(activo=True).first() or ConfiguracionEmpresa.objects.first()
    empresa_instancia = empresa_db or ConfiguracionEmpresa.obtener_activa()
    etapas = list(Etapa.objects.annotate(total_prospectos=Count('prospectos')).order_by('orden', 'id'))

    empresa_form = ConfiguracionEmpresaForm(instance=empresa_instancia)
    nueva_etapa_form = EtapaForm(
        prefix='nueva',
        initial={'orden': (etapas[-1].orden + 1) if etapas else 1, 'color_badge': '#1E3A5F'},
    )
    etapa_forms = [
        (etapa, EtapaForm(instance=etapa, prefix=f'etapa_{etapa.pk}'))
        for etapa in etapas
    ]

    if request.method == 'POST':
        accion = request.POST.get('accion', '').strip()

        if accion == 'guardar_empresa':
            empresa_form = ConfiguracionEmpresaForm(
                request.POST,
                request.FILES,
                instance=empresa_instancia,
            )
            if empresa_form.is_valid():
                empresa_guardada = empresa_form.save(commit=False)
                empresa_guardada.activo = True
                empresa_guardada.save()
                messages.success(request, 'Configuración de empresa y marca actualizada correctamente.')
                return redirect('crm_configuracion')
            messages.error(request, 'Revisa los errores en los datos de la empresa.')

        elif accion == 'crear_etapa':
            nueva_etapa_form = EtapaForm(request.POST, prefix='nueva')
            if nueva_etapa_form.is_valid():
                etapa_creada = nueva_etapa_form.save()
                messages.success(request, f'Etapa "{etapa_creada.nombre}" agregada correctamente.')
                return redirect('crm_configuracion')
            messages.error(request, 'No se pudo agregar la etapa. Revisa los campos.')

        elif accion == 'actualizar_etapas':
            etapa_forms = [
                (etapa, EtapaForm(request.POST, instance=etapa, prefix=f'etapa_{etapa.pk}'))
                for etapa in etapas
            ]
            if all(form.is_valid() for _, form in etapa_forms):
                with transaction.atomic():
                    for _, form in etapa_forms:
                        form.save()
                messages.success(request, 'Etapas del embudo comercial actualizadas.')
                return redirect('crm_configuracion')
            messages.error(request, 'Revisa los errores en las etapas antes de guardar.')

        elif accion == 'mover_etapa':
            etapa_id = request.POST.get('etapa_id', '').strip()
            direccion = request.POST.get('direccion', '').strip()
            if etapa_id.isdigit() and direccion in ('subir', 'bajar'):
                etapa_id_int = int(etapa_id)
                idx = next((i for i, e in enumerate(etapas) if e.pk == etapa_id_int), None)
                if idx is not None:
                    objetivo = idx - 1 if direccion == 'subir' else idx + 1
                    if 0 <= objetivo < len(etapas):
                        with transaction.atomic():
                            etapas[idx], etapas[objetivo] = etapas[objetivo], etapas[idx]
                            for pos, item in enumerate(etapas, start=1):
                                if item.orden != pos:
                                    Etapa.objects.filter(pk=item.pk).update(orden=pos)
                        messages.success(request, 'Orden de etapas actualizado.')
            return redirect('crm_configuracion')

        elif accion == 'eliminar_etapa':
            etapa_id = request.POST.get('etapa_id', '').strip()
            if etapa_id.isdigit():
                etapa = get_object_or_404(Etapa, pk=int(etapa_id))
                if len(etapas) <= 1:
                    messages.error(request, 'Debe existir al menos una etapa en el embudo comercial.')
                else:
                    try:
                        nombre_etapa = etapa.nombre
                        etapa.delete()
                        messages.success(request, f'Etapa "{nombre_etapa}" eliminada.')
                    except ProtectedError:
                        messages.error(
                            request,
                            f'No se puede eliminar la etapa "{etapa.nombre}" porque tiene prospectos asignados.',
                        )
            return redirect('crm_configuracion')

    context = {
        'empresa_form': empresa_form,
        'nueva_etapa_form': nueva_etapa_form,
        'etapa_forms': etapa_forms,
        'empresa_instancia': empresa_instancia,
    }
    return render(request, 'crm/configuracion.html', context)
