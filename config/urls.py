from django.contrib import admin
from django.urls import include, path

from cuentas.limites import serializar_intentos

from .panel import panel

admin.site.site_header = 'NUAM · Administración'
admin.site.site_title = 'NUAM'
# El ingreso de /admin usa los mismos límites que el propio.
admin.site.login = serializar_intentos(admin.site.login)

urlpatterns = [
    path('', panel, name='panel'),
    path('cuentas/', include('cuentas.urls')),
    path('calificaciones/', include('calificaciones.urls')),
    path('cargas/', include('cargas.urls')),
    path('auditoria/', include('auditoria.urls')),
    path('admin/', admin.site.urls),
]
