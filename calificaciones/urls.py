from django.urls import path

from . import edicion, ingreso, views

app_name = 'calificaciones'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('ingresar/', ingreso.ingresar, name='ingresar'),
    path('<uuid:pk>/', views.detalle, name='detalle'),
    path('<uuid:pk>/modificar/', edicion.modificar, name='modificar'),
    path('<uuid:pk>/eliminar/', edicion.eliminar, name='eliminar'),
]
