"""Panel principal (HU-09): los módulos que cada rol puede usar."""
from django.shortcuts import render
from django.views.decorators.http import require_safe

from calificaciones.selectores import calificaciones_visibles
from cargas.models import CargaCSV
from cuentas.permisos import (
    corredora_de, puede_administrar, puede_gestionar, requiere_consulta)


@requiere_consulta
@require_safe
def panel(request):
    if puede_administrar(request.user):
        alcance = 'Gestiona las calificaciones de todas las corredoras activas.'
    elif puede_gestionar(request.user):
        alcance = (
            f'Gestiona las calificaciones de {corredora_de(request.user)} y'
            ' consulta las de la Bolsa.')
    else:
        alcance = (
            'Su corredora está inactiva: puede consultar, pero no registrar'
            ' cambios.')
    return render(request, 'panel.html', {
        'alcance': alcance,
        'total': calificaciones_visibles(request.user).count(),
        'pendientes': CargaCSV.objects.filter(
            usuario=request.user, estado=CargaCSV.Estado.PENDIENTE).count(),
    })
