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


def puede_administrar(usuario):
    """Solo el Administrador crea, modifica o elimina calificaciones."""
    return rol_de(usuario) == ADMINISTRADOR


def _exigir(permiso, vista):
    """Exige sesión y el permiso; evita que la página quede en caché."""
    @wraps(vista)
    def protegida(request, *args, **kwargs):
        if not permiso(request.user):
            raise PermissionDenied
        return vista(request, *args, **kwargs)

    return never_cache(login_required(protegida))


def requiere_consulta(vista):
    return _exigir(puede_consultar, vista)


def requiere_administrador(vista):
    return _exigir(puede_administrar, vista)
