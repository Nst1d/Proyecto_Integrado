"""Carga masiva: subir, revisar y confirmar.

El Corredor solo ve y graba cargas de su corredora (D-30).
"""
from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from calificaciones.models import Instrumento
from cuentas.permisos import (
    corredoras_gestionables, puede_administrar, requiere_gestion)

from .formularios import CargaForm
from .lectura import TIPOS, ArchivoRechazado
from .models import CargaCSV, FilaCarga
from .plantillas import ejemplo
from .servicios import (
    CargaNoDisponible, CargaNoGrabable, CargaYaGrabada, DemasiadasCargas,
    confirmar_carga, preparar_carga)

RECIENTES = 20


def _visibles(usuario):
    """El Administrador ve todas; el Corredor, las de su corredora."""
    if puede_administrar(usuario):
        return CargaCSV.objects.all()
    return CargaCSV.objects.filter(
        corredora__in=corredoras_gestionables(usuario))


def _cargas(usuario):
    return (_visibles(usuario).select_related('corredora', 'usuario')
            .defer('contenido'))


@requiere_gestion
@require_http_methods(['GET', 'POST'])
def inicio(request):
    enviado = request.method == 'POST'
    formulario = CargaForm(
        request.POST if enviado else None,
        request.FILES if enviado else None, usuario=request.user)
    espera = None
    if enviado and formulario.is_valid():
        archivo = formulario.cleaned_data['archivo']
        try:
            carga = preparar_carga(
                usuario=request.user,
                corredora_id=formulario.cleaned_data['corredora'].pk,
                tipo=formulario.cleaned_data['tipo'], nombre=archivo.name,
                contenido=archivo.read())
        except (ArchivoRechazado, CargaNoGrabable) as error:
            formulario.add_error('archivo', str(error))
        except DemasiadasCargas as error:
            formulario.add_error('archivo', str(error))
            espera = error.segundos
        else:
            return redirect('cargas:carga', carga.pk)
    respuesta = render(request, 'cargas/inicio.html', {
        'formulario': formulario,
        'cargas': _cargas(request.user)[:RECIENTES],
        'tipos': CargaCSV.Tipo.choices,
        'maximo_filas': settings.NUAM_CSV_MAXIMO_FILAS,
        'maximo_kb': settings.NUAM_CSV_MAXIMO_BYTES // 1024})
    if espera:
        respuesta.status_code = 429
        respuesta['Retry-After'] = str(espera)
    return respuesta


def _mostrar(request, carga, error=None, estado=200):
    filas = list(carga.filas.all())
    conteo = dict.fromkeys(FilaCarga.Accion.values, 0)
    for fila in filas:
        conteo[fila.accion] += 1
    validas = len(filas) - conteo[FilaCarga.Accion.ERROR]
    pendiente = carga.estado == CargaCSV.Estado.PENDIENTE
    anterior = None
    if pendiente:
        anterior = _cargas(request.user).filter(
            sha256=carga.sha256, corredora=carga.corredora,
            estado=CargaCSV.Estado.GRABADA).exclude(pk=carga.pk).first()
    return render(request, 'cargas/carga.html', {
        'carga': carga, 'filas': filas, 'conteo': conteo, 'validas': validas,
        'pendiente': pendiente, 'error': error, 'anterior': anterior,
        'confirmable': (pendiente and validas > 0
                        and carga.usuario_id == request.user.pk)},
        status=estado)


@requiere_gestion
@require_GET
def carga(request, pk):
    return _mostrar(
        request, get_object_or_404(_cargas(request.user), pk=pk))


@requiere_gestion
@require_http_methods(['POST'])
def confirmar(request, pk):
    # Solo quien subió el archivo puede grabarlo.
    actual = get_object_or_404(
        _cargas(request.user), pk=pk, usuario=request.user)
    if request.POST.get('confirmo') != 'si':
        return _mostrar(
            request, actual,
            'Marque la casilla para confirmar. No se grabó nada.', 400)
    try:
        confirmar_carga(usuario=request.user, carga_id=actual.pk)
    except CargaNoDisponible:
        raise Http404
    except (CargaYaGrabada, CargaNoGrabable) as error:
        return _mostrar(
            request, get_object_or_404(_cargas(request.user), pk=pk),
            str(error), 409)
    messages.success(
        request, 'Carga grabada. Cada cambio quedó en la auditoría.')
    return redirect('cargas:carga', actual.pk)


def _descarga(contenido, nombre):
    respuesta = HttpResponse(contenido, content_type='text/csv; charset=utf-8')
    respuesta['Content-Disposition'] = f'attachment; filename="{nombre}"'
    respuesta['X-Content-Type-Options'] = 'nosniff'
    return respuesta


@requiere_gestion
@require_GET
def plantilla(request, tipo):
    tipo = tipo.upper()
    if tipo not in TIPOS:
        raise Http404
    instrumento = (Instrumento.objects.filter(activo=True)
                   .order_by('mercado', 'codigo').first())
    texto = ejemplo(
        tipo, instrumento.mercado if instrumento else 'MERCADO',
        instrumento.codigo if instrumento else 'INSTRUMENTO')
    # Con BOM para que las planillas lean bien las tildes.
    return _descarga(
        texto.encode('utf-8-sig'), f'ejemplo_{tipo.lower()}.csv')


@requiere_gestion
@require_GET
def original(request, pk):
    """El archivo tal como se subió (CSV-10), solo como descarga."""
    actual = get_object_or_404(_visibles(request.user), pk=pk)
    return _descarga(
        bytes(actual.contenido), f'carga_{actual.sha256[:12]}.csv')
