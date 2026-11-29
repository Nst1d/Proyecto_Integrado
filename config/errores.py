"""Respuesta 503 cuando la base de datos no está disponible."""
import logging

from django.db import InterfaceError, OperationalError
from django.http import HttpResponse
from django.template.loader import render_to_string

REINTENTAR_EN = 60  # segundos
registro = logging.getLogger('django.request')


class BaseNoDisponibleMiddleware:
    """Convierte la pérdida de conexión en 503 en lugar de 500.

    La transacción en curso ya se revirtió al salir de atomic(). La página no
    consulta la base ni muestra el detalle del error.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, (OperationalError, InterfaceError)):
            return None
        # Solo la clase: el mensaje puede nombrar el servidor o el usuario.
        registro.error(
            'Base de datos no disponible (%s).', type(exception).__name__)
        respuesta = HttpResponse(render_to_string('503.html'), status=503)
        respuesta['Retry-After'] = str(REINTENTAR_EN)
        respuesta['Cache-Control'] = 'no-store'
        return respuesta
