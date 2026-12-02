"""Respuesta 503 cuando la base de datos no está disponible."""
import logging

from django.contrib.sessions.middleware import SessionMiddleware
from django.db import InterfaceError, OperationalError
from django.http import HttpResponse
from django.template.loader import render_to_string

REINTENTAR_EN = 60  # segundos
registro = logging.getLogger('django.request')


SIN_CONEXION = (OperationalError, InterfaceError)


def respuesta_503(error):
    # Solo la clase: el mensaje puede nombrar el servidor o el usuario.
    registro.error('Base de datos no disponible (%s).', type(error).__name__)
    respuesta = HttpResponse(render_to_string('503.html'), status=503)
    respuesta['Retry-After'] = str(REINTENTAR_EN)
    respuesta['Cache-Control'] = 'no-store'
    return respuesta


class SesionMiddleware(SessionMiddleware):
    """La sesión se lee y renueva después de la vista: ahí también hay 503."""

    def process_response(self, request, response):
        try:
            return super().process_response(request, response)
        except SIN_CONEXION as error:
            return respuesta_503(error)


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
        if not isinstance(exception, SIN_CONEXION):
            return None
        return respuesta_503(exception)
