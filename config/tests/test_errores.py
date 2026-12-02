"""Páginas de error: código HTTP, identidad y redirección. DEBUG=False."""
from django.conf import settings
from django.db import OperationalError
from django.test import (
    Client, RequestFactory, SimpleTestCase, override_settings, tag)
from django.urls import path, reverse
from django.views.defaults import bad_request, server_error

from config import urls


def sin_base(request):
    raise OperationalError('servidor.ejemplo.invalid usuario secreto')


def otro_fallo(request):
    raise ValueError('detalle interno')


urlpatterns = [
    path('sin-base/', sin_base), path('otro-fallo/', otro_fallo),
    *urls.urlpatterns]


@tag('sin_bd')
@override_settings(DEBUG=False)
class ErroresAutonomosTests(SimpleTestCase):
    """Ninguna de estas páginas puede depender de la base."""

    def test_400_y_500(self):
        pedido = RequestFactory().get('/')
        for respuesta, codigo, texto in (
                (bad_request(pedido, Exception()), 400,
                 'Solicitud no válida'),
                (server_error(pedido), 500, 'Error interno')):
            self.assertContains(respuesta, texto, status_code=codigo)
            self.assertContains(
                respuesta, 'nuam.css', status_code=codigo)
            self.assertNotContains(
                respuesta, 'redireccion', status_code=codigo)

    def test_csrf_sin_redireccion_y_sin_detalles(self):
        cliente = Client(enforce_csrf_checks=True)
        respuesta = cliente.post(reverse('cuentas:ingresar'), {})
        self.assertContains(
            respuesta, 'No se pudo verificar el envío', status_code=403)
        self.assertNotContains(
            respuesta, 'redireccion', status_code=403)
        self.assertNotContains(respuesta, 'token', status_code=403)

    def test_404_con_cuenta_regresiva_y_destino_fijo(self):
        respuesta = self.client.get(
            '/no-existe/?next=https://malo.invalid/')
        self.assertContains(
            respuesta, 'Página no encontrada', status_code=404)
        for texto in ('<strong data-segundos>5</strong>',
                      'Cancelar redirección', 'redireccion.js',
                      'id="volver" class="boton" href="/"'):
            self.assertContains(respuesta, texto, status_code=404)
        self.assertNotContains(
            respuesta, 'malo.invalid', status_code=404)

    def test_el_script_no_toma_el_destino_de_la_direccion(self):
        codigo = (settings.BASE_DIR / 'static/js/redireccion.js').read_text(
            encoding='utf-8')
        self.assertIn('location.assign(enlace.href)', codigo)
        for prohibido in ('location.search', 'location.hash',
                          'URLSearchParams', 'referrer', 'innerHTML'):
            self.assertNotIn(prohibido, codigo)

    @override_settings(ROOT_URLCONF=__name__)
    def test_503_sin_detalle(self):
        with self.assertLogs('django.request', 'ERROR') as registros:
            respuesta = self.client.get('/sin-base/')
        self.assertContains(
            respuesta, 'Servicio no disponible', status_code=503)
        self.assertEqual(respuesta['Retry-After'], '60')
        self.assertEqual(respuesta['Cache-Control'], 'no-store')
        self.assertNotContains(respuesta, 'secreto', status_code=503)
        self.assertNotIn('secreto', ' '.join(registros.output))

    @override_settings(ROOT_URLCONF=__name__)
    def test_otros_errores_siguen_siendo_500(self):
        cliente = Client(raise_request_exception=False)
        with self.assertLogs('django.request', 'ERROR'):
            respuesta = cliente.get('/otro-fallo/')
        self.assertContains(
            respuesta, 'Error interno', status_code=500)
        self.assertNotContains(
            respuesta, 'detalle interno', status_code=500)
