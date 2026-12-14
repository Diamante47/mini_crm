from django.urls import path

from Aplicaciones.core import views

urlpatterns = [
    path('', views.landing_view, name='landing'),
]
