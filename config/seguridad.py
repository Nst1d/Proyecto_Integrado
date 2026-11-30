"""Controles que se aplican a todas las peticiones y respuestas."""
from django.conf import settings
from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers


class TamanoDePeticionMiddleware:
    """Rechaza una petición demasiado grande antes de leer su contenido.

    Sin esto Django recibe el archivo completo, y lo deja en un temporal, antes
    de que el formulario lo rechace. No reemplaza el límite del proxy.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            largo = int(request.META.get('CONTENT_LENGTH') or 0)
        except ValueError:
            largo = 0
        if largo > settings.NUAM_PETICION_MAXIMA_BYTES:
            return HttpResponse(
                'La petición supera el tamaño máximo permitido.',
                status=413, content_type='text/plain; charset=utf-8')
        return self.get_response(request)


class SinCacheMiddleware:
    """Impide que el navegador guarde las pantallas (HU-08, criterio 4).

    Así «Atrás» no muestra datos después de cerrar la sesión. No consulta la
    base. Los archivos estáticos de producción los entrega WhiteNoise antes.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if not respuesta.has_header('Cache-Control'):
            add_never_cache_headers(respuesta)
        return respuesta
