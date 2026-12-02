"""Única puerta de lectura de calificaciones."""
from django.db.models import Exists, OuterRef, Q

from cuentas.permisos import corredora_de, rol_de
from cuentas.roles import ADMINISTRADOR, CORREDOR

from .models import Calificacion


def calificaciones_visibles(usuario):
    """Calificaciones activas que el usuario puede consultar.

    Administrador: todas (provisional, D-03). Corredor: las de su corredora y
    las de la Bolsa. Es el límite de acceso; la prioridad de D-04 se aplica
    solo en la búsqueda consolidada.
    """
    activas = (Calificacion.objects.filter(activa=True)
               .select_related('evento__instrumento', 'corredora')
               .order_by('-evento__ejercicio', 'evento__instrumento__codigo',
                         'evento__secuencia', 'origen', 'corredora__nombre',
                         'pk'))
    rol = rol_de(usuario)
    if rol == ADMINISTRADOR:
        return activas
    corredora = corredora_de(usuario) if rol == CORREDOR else None
    if corredora is None:
        return activas.none()
    return activas.filter(Q(corredora=corredora) | Q(corredora__isnull=True))


def buscar_calificaciones(
        usuario, *, mercado, origen, ejercicio, instrumento=None):
    """Resultado del mantenedor, siempre dentro de lo visible.

    D-04 (provisional): en la vista consolidada del corredor, su calificación
    activa reemplaza a la de la Bolsa del mismo evento (instrumento, ejercicio
    y secuencia). Filtrando por origen Bolsa se ven todas las de la Bolsa.
    """
    resultado = calificaciones_visibles(usuario).filter(
        evento__instrumento__mercado=mercado, evento__ejercicio=ejercicio)
    if instrumento is not None:
        resultado = resultado.filter(evento__instrumento=instrumento)
    if origen in Calificacion.Origen.values:
        resultado = resultado.filter(origen=origen)
    elif rol_de(usuario) == CORREDOR:
        propia = Calificacion.objects.filter(
            activa=True, evento=OuterRef('evento'),
            corredora=corredora_de(usuario))
        resultado = resultado.exclude(
            Exists(propia), corredora__isnull=True)
    return resultado.prefetch_related('detalles')
