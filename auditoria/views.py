"""Consulta de auditoría: solo Administrador y solo lectura (AUD-08, D-12)."""
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from cuentas.permisos import requiere_administrador

from .consultas import FiltroAuditoriaForm, carga_de, comparar, filtrar
from .models import Auditoria

POR_PAGINA = 25


@requiere_administrador
@require_safe
def lista(request):
    filtros = FiltroAuditoriaForm(request.GET)
    contexto = {'filtros': filtros, 'valida': filtros.is_valid()}
    if contexto['valida']:
        pagina = Paginator(
            filtrar(filtros.cleaned_data), POR_PAGINA
        ).get_page(request.GET.get('pagina'))
        contexto.update(
            pagina=pagina,
            consulta=urlencode({
                campo: request.GET[campo] for campo in filtros.fields
                if request.GET.get(campo)}))
    return render(request, 'auditoria/lista.html', contexto)


@requiere_administrador
@require_safe
def registro(request, pk):
    entrada = get_object_or_404(Auditoria, pk=pk)
    campos, columnas = comparar(
        entrada.valores_anteriores, entrada.valores_nuevos)
    return render(request, 'auditoria/registro.html', {
        'registro': entrada, 'campos': campos, 'columnas': columnas,
        'comparacion': entrada.valores_anteriores is not None,
        'carga': carga_de(entrada),
    })
