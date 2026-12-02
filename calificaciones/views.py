from decimal import Decimal

from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from cuentas.permisos import puede_gestionar, requiere_consulta, rol_de

from .calculo import columnas_ajustadas, referencia_de_calculo
from .filtros import CAMPOS, FiltroForm, recordar_consulta
from .selectores import buscar_calificaciones, calificaciones_visibles
from .servicios import motivo_de_proteccion
from .validaciones import COLUMNAS

POR_PAGINA = 25


@requiere_consulta
@require_safe
def lista(request):
    """Mantenedor: sin los filtros obligatorios no se muestran registros."""
    rol = rol_de(request.user)
    buscando = any(campo in request.GET for campo in CAMPOS)
    filtros = FiltroForm(rol, request.GET if buscando else None)
    contexto = {'filtros': filtros, 'columnas': COLUMNAS}
    if buscando and filtros.is_valid():
        paginas = Paginator(
            buscar_calificaciones(request.user, **filtros.cleaned_data),
            POR_PAGINA)
        pagina = paginas.get_page(request.GET.get('pagina'))
        gestiona = puede_gestionar(request.user)
        contexto.update(
            pagina=pagina, consulta=filtros.consulta(),
            filas=[_fila(c, gestiona) for c in pagina.object_list])
        recordar_consulta(request, contexto['consulta'], pagina.number)
    return render(request, 'calificaciones/lista.html', contexto)


def _fila(calificacion, gestiona):
    # Detalles precargados: ninguna consulta por fila.
    factores = {d.columna: d.factor for d in calificacion.detalles.all()}
    return {
        'calificacion': calificacion,
        # Una columna sin registro vale 0 (C11 p.12).
        'factores': [factores.get(c, Decimal('0')) for c in COLUMNAS],
        # Solo se ven las propias y las de la Bolsa (o todas, si administra),
        # así que basta con que el registro no esté protegido.
        'editable': gestiona and motivo_de_proteccion(calificacion) is None,
    }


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
