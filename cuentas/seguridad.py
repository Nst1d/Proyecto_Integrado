"""Ajustes propios del bloqueo de accesos (django-axes). SEC-17 y SEC-18.

Los intentos fallidos son registros técnicos de seguridad: se guardan en las
tablas de axes, nunca en la auditoría de negocio.
"""
import ipaddress

from django.conf import settings
from django.contrib.auth import get_user_model
from django.shortcuts import render
from django.utils.crypto import salted_hmac

PREFIJO_DESCONOCIDO = 'desconocido:'


def _ip_valida(texto):
    try:
        return str(ipaddress.ip_address(texto.strip()))
    except (AttributeError, ValueError):
        return None


def ip_del_cliente(request):
    """Dirección usada para bloquear. No confía en cabeceras por defecto.

    Con NUAM_PROXIES_CONFIABLES = n, toma la entrada n contando desde la
    derecha de X-Forwarded-For: la que agregó el proxy más externo de los
    propios. Lo que el cliente escriba queda a la izquierda y se ignora.
    Solo es seguro si toda petición pasa por esos proxies.
    """
    directa = _ip_valida(request.META.get('REMOTE_ADDR'))
    saltos = settings.NUAM_PROXIES_CONFIABLES
    if saltos < 1:
        return directa
    cadena = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')
    if len(cadena) < saltos:
        return directa
    return _ip_valida(cadena[-saltos]) or directa


def nombre_para_bloqueo(request, credentials):
    """Nombre que axes guarda y usa para contar.

    Si no corresponde a un usuario, se reemplaza por una huella: así una
    contraseña escrita por error en el campo de usuario no queda almacenada.
    """
    modelo = get_user_model()
    campo = modelo.USERNAME_FIELD
    datos = credentials or getattr(request, 'POST', {})
    nombre = datos.get('username') or datos.get(campo)
    if not nombre:
        return nombre
    if modelo.objects.filter(**{campo: nombre}).exists():
        return nombre
    huella = salted_hmac(
        'nuam.bloqueo', nombre, algorithm='sha256').hexdigest()
    return PREFIJO_DESCONOCIDO + huella[:32]


def respuesta_bloqueo(request, respuesta_original=None, credentials=None):
    """Misma respuesta exista o no el usuario, sin datos del intento."""
    respuesta = render(request, 'cuentas/bloqueado.html', status=429)
    respuesta['Retry-After'] = str(
        int(settings.AXES_COOLOFF_TIME.total_seconds()))
    respuesta['Cache-Control'] = 'no-store'
    return respuesta


def descartar_datos_de_la_peticion(sender, instance, **kwargs):
    """axes copia GET y POST en cada intento; no se guardan.

    Podrían contener tokens u otros secretos.
    """
    instance.get_data = ''
    instance.post_data = ''
