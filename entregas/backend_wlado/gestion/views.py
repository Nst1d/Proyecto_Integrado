from venv import create

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.views.decorators.cache import never_cache
from .models import Corredora, Instrumento, EventoCapital, Calificacion, Auditoria
from .forms import CalificacionForm
from django.db import transaction

def autorizado(user):
    return user.is_authenticated and user.is_active and user.is_superuser

def inicio(request):
    return redirect('panel' if autorizado(request.user) else 'login')

@never_cache
def acceso(request):
    if autorizado(request.user):
        return redirect('panel')
    if request.method=='POST':
        username=request.POST.get('username','')
        password=request.POST.get('password','')
        user=authenticate(request,username=username,password=password)
        if user is not None and autorizado(user):
            login(request,user)
            return redirect('panel')
        messages.error(request,'No fue posible iniciar sesión. Verifica tus credenciales.')
    return render(request,'gestion/acceso.html')

@login_required
@user_passes_test(autorizado,login_url='login')
@never_cache
def panel(request):
    return render(request,'gestion/panel.html',{
    'corredoras':Corredora.objects.count(),
    'instrumentos':Instrumento.objects.count(),
    'eventos':EventoCapital.objects.count(),
    'calificaciones':Calificacion.objects.count(),
    }
    )


@login_required
@user_passes_test(autorizado, login_url='login')
@never_cache


def consultar_calificaciones(request):
    calificaciones = Calificacion.objects.select_related(
        'corredor',
        'evento',
        'evento__instrumento'
    ).all()

    corredor_id = request.GET.get('corredor', '')
    mercado = request.GET.get('mercado', '')
    ejercicio = request.GET.get('ejercicio', '')
    origen = request.GET.get('origen', '')
    estado = request.GET.get('estado', '')

    if corredor_id:
        if corredor_id.isascii() and corredor_id.isdecimal():
            calificaciones = calificaciones.filter(
                corredor_id=int(corredor_id)
            )
        else:
            calificaciones = calificaciones.none()

    if mercado:
        if mercado in ['ACN', 'CFI', 'FM']:
            calificaciones = calificaciones.filter(
                evento__instrumento__mercado=mercado
            )
        else:
            calificaciones = calificaciones.none()

    if ejercicio:
        if ejercicio.isascii() and ejercicio.isdecimal():
            calificaciones = calificaciones.filter(
                evento__ejercicio=int(ejercicio)
            )
        else:
            calificaciones = calificaciones.none()

    if origen:
        if origen in ['BOLSA', 'AJUSTE']:
            calificaciones = calificaciones.filter(
                origen=origen
            )
        else:
            calificaciones = calificaciones.none()

    if estado:
        calificaciones = calificaciones.filter(
            estado=estado
        )

    calificaciones = calificaciones.order_by('-creada_en')

    return render(
        request,
        'gestion/consultar_calificaciones.html',
        {
            'calificaciones': calificaciones,
            'corredor_seleccionado': corredor_id,
            'mercado_seleccionado': mercado,
            'ejercicio_seleccionado': ejercicio,
            'origen_seleccionado': origen,
            'estado_seleccionado': estado,
        }
    )



@require_POST
def salir(request):
    logout(request)
    return redirect('login')


@login_required
@user_passes_test(autorizado, login_url='login')
@never_cache

def registrar_calificacion(request):
    if request.method == 'POST':
        formulario = CalificacionForm(request.POST)

        if formulario.is_valid():
            with transaction.atomic():
                calificacion = formulario.save()

                Auditoria.objects.create(
                    administrador=request.user,
                    calificacion=calificacion,
                    accion='CREAR_CALIFICACION',
                    detalle_cambio={
                        'corredor_id': calificacion.corredor_id,
                        'evento_id': calificacion.evento_id,
                        'origen': calificacion.origen,
                        'estado': calificacion.estado,
                    }
                )

            messages.success(
                request,
                'Calificación registrada correctamente.'
            )
            return redirect('consultar_calificaciones')

    else:
        formulario = CalificacionForm()

    return render(
        request,
        'gestion/registrar_calificacion.html',
        {'formulario': formulario}
    )
@login_required
@user_passes_test(autorizado, login_url='login')
@never_cache
def editar_calificacion(request, calificacion_id):
    calificacion = get_object_or_404(
        Calificacion,
        pk=calificacion_id
    )


    if request.method == 'POST':

        datos_anteriores = {
            'corredor_id': calificacion.corredor_id,
            'evento_id': calificacion.evento_id,
            'origen': calificacion.origen,
            'estado': calificacion.estado,
        }

        formulario = CalificacionForm(
            request.POST,
            instance=calificacion
        )

        if formulario.is_valid():

            with transaction.atomic():
                calificacion = formulario.save()

                datos_nuevos = {
                    'corredor_id': calificacion.corredor_id,
                    'evento_id': calificacion.evento_id,
                    'origen': calificacion.origen,
                    'estado': calificacion.estado,
                }

                if datos_anteriores != datos_nuevos:
                    Auditoria.objects.create(
                        administrador=request.user,
                        calificacion=calificacion,
                        accion='EDITAR_CALIFICACION',
                        detalle_cambio={
                            'antes': datos_anteriores,
                            'despues' : datos_nuevos
                        }
                    )

                    messages.success(
                request,
                'Calificación actualizada correctamente.'
            )

            return redirect('consultar_calificaciones')

    else:
        formulario = CalificacionForm(
            instance=calificacion
        )

    return render(
        request,
        'gestion/editar_calificacion.html',
        {
            'formulario': formulario,
            'calificacion': calificacion,
        }
    )
