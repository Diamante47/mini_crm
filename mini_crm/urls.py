"""Configuración principal de URLs para mini_crm."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

from Aplicaciones.crm import views as crm_views

admin.site.site_header = 'Administración Mini-CRM Comercial'
admin.site.site_title = 'Mini-CRM Admin'
admin.site.index_title = 'Configuración de Marca, Etapas y Datos Comerciales'

urlpatterns = [
    path('admin/', admin.site.urls),
    path(
        'login/',
        LoginView.as_view(
            template_name='core/login.html',
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('proforma/<uuid:token>/', crm_views.cotizacion_publica_view, name='proforma_publica'),
    path('crm/', include('Aplicaciones.crm.urls')),
    path('', include('Aplicaciones.core.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
