from django.urls import path

from . import views

app_name = 'calificaciones'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('<uuid:pk>/', views.detalle, name='detalle'),
]
