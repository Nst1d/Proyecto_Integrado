from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from cuentas.permisos import requiere_consulta

from .calculo import columnas_ajustadas, referencia_de_calculo
from .selectores import calificaciones_visibles
from .servicios import motivo_de_proteccion

POR_PAGINA = 25


@requiere_consulta
@require_safe
def lista(request):
    paginas = Paginator(calificaciones_visibles(request.user), POR_PAGINA)
    pagina = paginas.get_page(request.GET.get('pagina'))
    return render(request, 'calificaciones/lista.html', {'pagina': pagina})


@requiere_consulta
@require_safe
def detalle(request, pk):
    # Un registro ajeno responde 404 para no revelar que existe.
    calificacion = get_object_or_404(
        calificaciones_visibles(request.user), pk=pk)
    detalles = list(calificacion.detalles.order_by('columna'))
    # D-18: se distinguen los factores que no coinciden con sus montos.
    calculados = referencia_de_calculo({d.columna: d.monto for d in detalles})
    if calculados:
        ajustadas = set(columnas_ajustadas(
            calculados, {d.columna: d.factor for d in detalles}))
        for d in detalles:
            d.calculado = calculados[d.columna]
            d.origen_factor = (
                'Ajustado' if d.columna in ajustadas else 'Calculado')
    return render(request, 'calificaciones/detalle.html', {
        'calificacion': calificacion,
        'detalles': detalles,
        'con_calculo': calculados is not None,
        'proteccion': motivo_de_proteccion(calificacion),
    })
