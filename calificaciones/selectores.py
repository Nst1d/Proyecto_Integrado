"""Única puerta de lectura de calificaciones."""
from django.db.models import Q

from cuentas.permisos import corredora_de, rol_de
from cuentas.roles import ADMINISTRADOR, CORREDOR

from .models import Calificacion


def calificaciones_visibles(usuario):
    """Calificaciones activas que el usuario puede consultar.

    Administrador: todas (provisional, D-03). Corredor: las de su corredora y
    las de la Bolsa. La precedencia entre ambas sigue pendiente (D-04): se
    muestran las dos.
    """
    activas = (Calificacion.objects.filter(activa=True)
               .select_related('evento__instrumento', 'corredora')
               .order_by('-evento__ejercicio', 'evento__instrumento__codigo',
                         'evento__secuencia', 'origen', 'corredora__nombre'))
    rol = rol_de(usuario)
    if rol == ADMINISTRADOR:
        return activas
    corredora = corredora_de(usuario) if rol == CORREDOR else None
    if corredora is None:
        return activas.none()
    return activas.filter(Q(corredora=corredora) | Q(corredora__isnull=True))
