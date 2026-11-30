from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from mantenedor import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(template_name="mantenedor/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.panel, name="panel"),
    path("ingreso/paso-1/", views.ingreso_paso1, name="ingreso_paso1"),
    path("ingreso/paso-2/", views.ingreso_paso2, name="ingreso_paso2"),
    path("ingreso/paso-3/", views.ingreso_paso3, name="ingreso_paso3"),
    path("carga-masiva/", views.carga_masiva, name="carga_masiva"),
    path("calificacion/<int:pk>/editar/", views.editar_calificacion, name="editar_calificacion"),
    path("calificacion/<int:pk>/eliminar/", views.eliminar_calificacion, name="eliminar_calificacion"),
    path("auditoria/", views.auditoria, name="auditoria"),
]
