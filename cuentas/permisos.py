"""Regla única de roles y acceso."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.views.decorators.cache import never_cache

from .models import Corredora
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
    """Funciones exclusivas del Administrador: usuarios y auditoría."""
    return rol_de(usuario) == ADMINISTRADOR


def corredoras_gestionables(usuario):
    """Regla única de escritura (D-30): en qué corredoras puede crear,
    modificar, eliminar y cargar. Solo corredoras activas (D-03).

    El Administrador, todas; el Corredor, únicamente la suya.
    """
    activas = Corredora.objects.filter(activa=True)
    rol = rol_de(usuario)
    if rol == ADMINISTRADOR:
        return activas
    propia = corredora_de(usuario) if rol == CORREDOR else None
    return activas.filter(pk=propia.pk) if propia else activas.none()


def puede_gestionar(usuario):
    """Si puede usar las pantallas de ingreso y carga."""
    rol = rol_de(usuario)
    if rol == ADMINISTRADOR:
        return True
    propia = corredora_de(usuario) if rol == CORREDOR else None
    return propia is not None and propia.activa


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


def requiere_gestion(vista):
    return _exigir(puede_gestionar, vista)


def requiere_administrador(vista):
    return _exigir(puede_administrar, vista)
