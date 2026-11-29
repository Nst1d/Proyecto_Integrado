from django.urls import path

from . import views

app_name = 'cargas'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('ejemplo/<str:tipo>/', views.plantilla, name='plantilla'),
    path('<uuid:pk>/', views.carga, name='carga'),
    path('<uuid:pk>/confirmar/', views.confirmar, name='confirmar'),
    path('<uuid:pk>/original/', views.original, name='original'),
]
