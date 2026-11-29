from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

admin.site.site_header = 'NUAM · Administración'
admin.site.site_title = 'NUAM'

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='calificaciones:lista')),
    path('cuentas/', include('cuentas.urls')),
    path('calificaciones/', include('calificaciones.urls')),
    path('cargas/', include('cargas.urls')),
    path('auditoria/', include('auditoria.urls')),
    path('admin/', admin.site.urls),
]
