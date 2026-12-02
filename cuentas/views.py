"""Pantallas de cuentas."""
from django.conf import settings
from django.http import Http404, HttpResponse

from .permisos import requiere_administrador
from .seguridad import ip_del_cliente

CABECERAS = (
    'REMOTE_ADDR', 'HTTP_X_FORWARDED_FOR', 'HTTP_CF_CONNECTING_IP',
    'HTTP_TRUE_CLIENT_IP')


@requiere_administrador
def diagnostico_de_red(request):
    """Muestra al Administrador cómo llega su propia dirección (D-29).

    Sirve para fijar NUAM_PROXIES_CONFIABLES. Apagado salvo que se active
    NUAM_DIAGNOSTICO_RED; no guarda ni registra nada.
    """
    if not settings.NUAM_DIAGNOSTICO_RED:
        raise Http404
    lineas = [f'{n}: {request.META.get(n, "(ausente)")}' for n in CABECERAS]
    lineas += [
        f'NUAM_PROXIES_CONFIABLES: {settings.NUAM_PROXIES_CONFIABLES}',
        f'Dirección que usa el bloqueo: {ip_del_cliente(request)}']
    return HttpResponse(
        '\n'.join(lineas), content_type='text/plain; charset=utf-8')
