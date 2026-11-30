"""Tamaño de petición y caché de las pantallas. Sin base de datos."""
from unittest import mock

from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware
from django.db import OperationalError
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings, tag

from config.errores import SesionMiddleware
from config.seguridad import SinCacheMiddleware, TamanoDePeticionMiddleware


@tag('sin_bd')
class TamanoDePeticionTests(SimpleTestCase):
    def responder(self, largo):
        leidas = []

        def vista(peticion):
            leidas.append(peticion)
            return HttpResponse('ok')

        peticion = RequestFactory().post('/cargas/')
        peticion.META['CONTENT_LENGTH'] = largo
        return TamanoDePeticionMiddleware(vista)(peticion), len(leidas)

    @override_settings(NUAM_PETICION_MAXIMA_BYTES=100)
    def test_rechaza_sin_llegar_a_la_vista(self):
        respuesta, llamadas = self.responder('101')
        self.assertEqual((respuesta.status_code, llamadas), (413, 0))

    @override_settings(NUAM_PETICION_MAXIMA_BYTES=100)
    def test_admite_hasta_el_limite_y_largos_ilegibles(self):
        for largo in ('100', '', 'abc'):
            with self.subTest(largo=largo):
                self.assertEqual(self.responder(largo)[0].status_code, 200)


@tag('sin_bd')
class SesionSinBaseTests(SimpleTestCase):
    def test_fallo_al_renovar_la_sesion_responde_503(self):
        """El fallo ocurre fuera de la vista (visto con Gunicorn)."""
        middleware = SesionMiddleware(lambda peticion: HttpResponse('ok'))
        with mock.patch.object(
                SessionMiddleware, 'process_response',
                side_effect=OperationalError('servidor-secreto')), \
                self.assertLogs('django.request', 'ERROR') as registros:
            respuesta = middleware(RequestFactory().get('/'))
        self.assertEqual(respuesta.status_code, 503)
        self.assertEqual(respuesta['Retry-After'], '60')
        self.assertNotIn('servidor-secreto', respuesta.content.decode())
        self.assertNotIn('servidor-secreto', ' '.join(registros.output))

    def test_esta_activo_en_la_aplicacion(self):
        self.assertIn('config.errores.SesionMiddleware', settings.MIDDLEWARE)


@tag('sin_bd')
class SinCacheTests(SimpleTestCase):
    def cabecera(self, respuesta):
        aplicada = SinCacheMiddleware(lambda peticion: respuesta)(
            RequestFactory().get('/'))
        return aplicada['Cache-Control']

    def test_pantallas_no_se_guardan(self):
        valor = self.cabecera(HttpResponse('datos'))
        for parte in ('no-store', 'no-cache', 'private', 'max-age=0'):
            self.assertIn(parte, valor)

    def test_respeta_una_politica_ya_definida(self):
        respuesta = HttpResponse('x')
        respuesta['Cache-Control'] = 'no-store'
        self.assertEqual(self.cabecera(respuesta), 'no-store')

    def test_esta_activo_en_la_aplicacion(self):
        respuesta = self.client.get('/cuentas/no-existe/')
        self.assertIn('no-store', respuesta['Cache-Control'])
