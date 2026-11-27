from django.contrib.auth import views as auth_views
from django.urls import path

app_name = 'cuentas'

urlpatterns = [
    path('ingresar/', auth_views.LoginView.as_view(
        template_name='cuentas/ingresar.html',
        redirect_authenticated_user=True), name='ingresar'),
    # Django solo admite cerrar sesión por POST.
    path('salir/', auth_views.LogoutView.as_view(), name='salir'),
]
