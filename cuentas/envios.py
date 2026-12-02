"""Recuperación de contraseña fuera de la petición (HU-10).

Buscar la cuenta y enviar el correo tarda mucho más si la cuenta existe. Al
hacerlo después de responder, la respuesta tarda lo mismo en ambos casos y no
permite deducir qué correos están registrados.

Usa un hilo por proceso, sin servicios adicionales. La cola vive en memoria: si
el proceso se detiene de golpe, la solicitud se pierde y hay que repetirla.
"""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from django.db import connections

MAXIMO_EN_ESPERA = 20

# El registro que producción ya muestra para los fallos de envío.
registro = logging.getLogger('django.contrib.auth')

_ejecutor = ThreadPoolExecutor(
    max_workers=1, thread_name_prefix='recuperacion')
_cupos = threading.BoundedSemaphore(MAXIMO_EN_ESPERA)


def _ejecutar(tarea):
    try:
        tarea()
    except Exception as fallo:
        # Solo el tipo: el mensaje podría incluir el correo.
        registro.error(
            'No se procesó una recuperación de contraseña (%s).',
            type(fallo).__name__)
    finally:
        # Las conexiones son de este hilo y nadie más las cierra. El cupo se
        # libera aunque el cierre falle.
        try:
            connections.close_all()
        except Exception as fallo:
            registro.error(
                'No se cerró la conexión del envío (%s).',
                type(fallo).__name__)
        finally:
            _cupos.release()


def en_segundo_plano(tarea):
    """Encola la tarea sin esperar. Con la cola llena, la descarta."""
    if not _cupos.acquire(blocking=False):
        registro.error('Recuperación descartada: la cola de envío está llena.')
        return
    try:
        _ejecutor.submit(_ejecutar, tarea)
    except RuntimeError:  # El proceso se está cerrando.
        _cupos.release()
        registro.error('Recuperación descartada: el servidor se está cerrando.')


def esperar(segundos=30):
    """Espera a que termine lo encolado hasta ahora (pruebas)."""
    _ejecutor.submit(lambda: None).result(segundos)
