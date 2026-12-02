from django.conf import settings
from django.contrib.auth import views as auth_views
from django.urls import path

from . import recuperacion, usuarios, views
from .limites import serializar_intentos

app_name = 'cuentas'

urlpatterns = [
    path('ingresar/', serializar_intentos(auth_views.LoginView.as_view(
        template_name='cuentas/ingresar.html',
        redirect_authenticated_user=True)), name='ingresar'),
    path('diagnostico-red/', views.diagnostico_de_red,
         name='diagnostico_red'),
    path('usuarios/', usuarios.lista, name='usuarios'),
    path('usuarios/nuevo/', usuarios.nuevo, name='usuario_nuevo'),
    path('usuarios/<int:pk>/', usuarios.editar, name='usuario_editar'),
    path('recuperar/', recuperacion.Solicitar.as_view(), name='recuperar'),
    path('recuperar/enviado/', recuperacion.Enviado.as_view(
        extra_context={'minutos': settings.PASSWORD_RESET_TIMEOUT // 60}),
        name='recuperar_enviado'),
    path('restablecer/<uidb64>/<token>/', recuperacion.Restablecer.as_view(),
         name='restablecer'),
    path('restablecer/completo/', recuperacion.Completo.as_view(),
         name='recuperar_completo'),
    # Django solo admite cerrar sesión por POST.
    path('salir/', auth_views.LogoutView.as_view(), name='salir'),
]
