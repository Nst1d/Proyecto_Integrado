"""Regla única de roles y acceso."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.views.decorators.cache import never_cache

from .roles import ADMINISTRADOR, CORREDOR


def rol_de(usuario):
    """Rol del usuario activo, o None. Con ambos grupos rige el más restrictivo."""
    if not (usuario.is_authenticated and usuario.is_active):
        return None
    grupos = set(usuario.groups.values_list('name', flat=True))
    if CORREDOR in grupos:
        return CORREDOR
    if ADMINISTRADOR in grupos:
        return ADMINISTRADOR
    return None


def corredora_de(usuario):
    try:
        return usuario.perfil.corredora
    except ObjectDoesNotExist:
        return None


def puede_consultar(usuario):
    rol = rol_de(usuario)
    if rol == ADMINISTRADOR:
        return True
    return rol == CORREDOR and corredora_de(usuario) is not None


def requiere_consulta(vista):
    """Exige sesión y un rol habilitado; evita que la página quede en caché."""
    @wraps(vista)
    def protegida(request, *args, **kwargs):
        if not puede_consultar(request.user):
            raise PermissionDenied
        return vista(request, *args, **kwargs)

    return never_cache(login_required(protegida))
