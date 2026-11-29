from django.urls import path

from . import ingreso, views

app_name = 'calificaciones'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('ingresar/', ingreso.ingresar, name='ingresar'),
    path('<uuid:pk>/', views.detalle, name='detalle'),
]
