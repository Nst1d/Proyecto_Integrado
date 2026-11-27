from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from cuentas.permisos import requiere_consulta

from .selectores import calificaciones_visibles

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
    return render(request, 'calificaciones/detalle.html', {
        'calificacion': calificacion,
        'detalles': calificacion.detalles.order_by('columna'),
    })
