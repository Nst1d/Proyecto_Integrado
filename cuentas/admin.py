"""/admin solo para usuarios, corredoras y perfiles (D-20).

Las calificaciones no se registran: su escritura debe pasar por la aplicación,
con validaciones y auditoría.
"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from .models import Corredora, Perfil
from .permisos import rol_de
from .roles import ADMINISTRADOR


class SoloAdministrador:
    """Permite ver, crear y cambiar al rol Administrador. Nunca borrar."""

    def _autorizado(self, request):
        usuario = request.user
        return usuario.is_active and usuario.is_staff and (
            usuario.is_superuser or rol_de(usuario) == ADMINISTRADOR)

    def has_module_permission(self, request):
        return self._autorizado(request)

    def has_view_permission(self, request, obj=None):
        return self._autorizado(request)

    def has_add_permission(self, request):
        return self._autorizado(request)

    def has_change_permission(self, request, obj=None):
        # Solo un superusuario puede cambiar a otro superusuario.
        if (isinstance(obj, User) and obj.is_superuser
                and not request.user.is_superuser):
            return False
        return self._autorizado(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Corredora)
class CorredoraAdmin(SoloAdministrador, admin.ModelAdmin):
    list_display = ('nombre', 'activa')
    search_fields = ('nombre',)


@admin.register(Perfil)
class PerfilAdmin(SoloAdministrador, admin.ModelAdmin):
    list_display = ('usuario', 'corredora')
    list_select_related = ('usuario', 'corredora')


admin.site.unregister(User)


@admin.register(User)
class UsuarioAdmin(SoloAdministrador, UserAdmin):
    def get_readonly_fields(self, request, obj=None):
        campos = super().get_readonly_fields(request, obj)
        if request.user.is_superuser:
            return campos
        # Evita que un administrador se otorgue privilegios técnicos.
        return (*campos, 'is_superuser', 'user_permissions')
