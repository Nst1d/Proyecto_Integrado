"""Controles de acceso que django-axes no cubre (D-29, provisional).

1. Intentos simultáneos: axes comprueba el contador antes de verificar la
   contraseña y lo aumenta después, así que varias peticiones a la vez pasan la
   comprobación. Aquí cada ingreso toma un turno por usuario y por dirección,
   que dura hasta que su resultado queda grabado.
2. Intentos distribuidos: además del límite por usuario + IP, se limita el
   total de fallos de un usuario (desde cualquier IP) y de una IP (contra
   cualquier usuario) dentro de la misma ventana.
"""
import hashlib
from functools import wraps

from axes.helpers import get_client_username
from axes.models import AccessFailureLog
from django.conf import settings
from django.contrib.auth.forms import UsernameField
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connection, transaction
from django.shortcuts import render
from django.utils import timezone

from .seguridad import ip_del_cliente, nombre_para_bloqueo

# Código de PostgreSQL cuando vence lock_timeout.
TURNO_NO_DISPONIBLE = '55P03'
REINTENTAR_OCUPADO = 5  # segundos


class LimiteDistribuidoBackend:
    """Rechaza sin evaluar la contraseña si se superó un total de fallos.

    No autentica a nadie: va entre el backend de axes y el de Django. Igual que
    axes, un rechazo no se registra, de modo que insistir no alarga la espera.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if request is None or not settings.AXES_ENABLED:
            return None
        credenciales = {'username': username}
        recientes = AccessFailureLog.objects.filter(
            attempt_time__gte=timezone.now() - settings.AXES_COOLOFF_TIME)
        criterios = (
            (settings.NUAM_LIMITE_FALLOS_USUARIO, 'username',
             get_client_username(request, credenciales)),
            (settings.NUAM_LIMITE_FALLOS_IP, 'ip_address',
             getattr(request, 'axes_ip_address', None)),
        )
        for limite, campo, valor in criterios:
            if limite and valor and recientes.filter(
                    **{campo: valor}).count() >= limite:
                request.axes_locked_out = True
                request.axes_credentials = credenciales
                raise PermissionDenied
        return None


def _claves_de_turno(request):
    """Claves de bloqueo, siempre en el mismo orden para no cruzarse."""
    # La misma normalización que aplica el formulario de ingreso.
    escrito = request.POST.get('username', '').strip()
    nombre = UsernameField(max_length=150).to_python(escrito)
    textos = []
    if nombre:
        textos.append('usuario:' + nombre_para_bloqueo(
            request, {'username': nombre}))
    ip = ip_del_cliente(request)
    if ip:
        textos.append('ip:' + ip)
    return sorted(
        int.from_bytes(hashlib.sha256(
            f'nuam.ingreso:{texto}'.encode('utf-8', 'surrogatepass')
        ).digest()[:8], 'big', signed=True)
        for texto in textos)


def _tomar_turno(request):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config('lock_timeout', %s, true)",
            [f'{settings.NUAM_ESPERA_INGRESO_MS}ms'])
        for clave in _claves_de_turno(request):
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [clave])


def _respuesta_ocupado(request):
    respuesta = render(
        request, 'cuentas/bloqueado.html', {'ocupado': True}, status=429)
    respuesta['Retry-After'] = str(REINTENTAR_OCUPADO)
    respuesta['Cache-Control'] = 'no-store'
    return respuesta


def serializar_intentos(vista):
    """Un ingreso a la vez por usuario y por dirección."""

    @wraps(vista)
    def envuelta(request, *args, **kwargs):
        if request.method != 'POST':
            return vista(request, *args, **kwargs)
        try:
            with transaction.atomic():
                _tomar_turno(request)
                return vista(request, *args, **kwargs)
        except OperationalError as error:
            causa = error.__cause__
            if getattr(causa, 'sqlstate', None) != TURNO_NO_DISPONIBLE:
                raise
            return _respuesta_ocupado(request)

    return envuelta
