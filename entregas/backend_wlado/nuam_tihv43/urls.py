from django.contrib import admin
from django.urls import path
from gestion import views

urlpatterns=[
    path('admin/', admin.site.urls),
    path('', views.inicio, name='inicio'),
    path('acceso/', views.acceso, name='login'),
    path('salir/', views.salir, name='logout'),
    path('panel/', views.panel, name='panel'),

path(
    'calificaciones/',
    views.consultar_calificaciones,
    name='consultar_calificaciones'
),

path(
    'calificaciones/registrar/',
    views.registrar_calificacion,
    name='registrar_calificacion'
),

path(
        'calificaciones/<int:calificacion_id>/editar/',
        views.editar_calificacion,
        name='editar_calificacion'
),

]
