from django.urls import path

from Aplicaciones.crm import views

urlpatterns = [
    path('', views.dashboard_view, name='crm_dashboard'),
    path('exportar/', views.exportar_csv_view, name='crm_exportar_csv'),
    path('prospecto/nuevo/', views.prospecto_crear_view, name='crm_prospecto_crear'),
    path('prospecto/<int:pk>/', views.prospecto_detalle_view, name='crm_prospecto_detalle'),
    path('prospecto/<int:pk>/mover-etapa/', views.prospecto_mover_etapa_view, name='crm_prospecto_mover_etapa'),
    path('prospecto/<int:pk>/cotizar/', views.prospecto_cotizar_view, name='crm_prospecto_cotizar'),
    path('cotizacion/<int:pk>/duplicar/', views.cotizacion_duplicar_view, name='crm_cotizacion_duplicar'),
    path('cotizacion/<int:pk>/estado/', views.cotizacion_cambiar_estado_view, name='crm_cotizacion_estado'),
    path('cotizacion/<int:pk>/imprimir/', views.cotizacion_imprimir_view, name='crm_cotizacion_imprimir'),
    path('configuracion/', views.configuracion_view, name='crm_configuracion'),
]
