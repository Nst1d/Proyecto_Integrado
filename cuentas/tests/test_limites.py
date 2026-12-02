"""Intentos simultáneos y distribuidos (D-29). Datos ficticios."""
from axes.models import AccessAttempt, AccessFailureLog
from django.conf import settings
from django.contrib.auth.models import User
from django.db import connection, connections
from django.test import (
    RequestFactory, SimpleTestCase, TransactionTestCase, override_settings, tag)

from calificaciones.tests.test_ingreso_concurrencia import en_paralelo
from cuentas.limites import _claves_de_turno
from cuentas.roles import ADMINISTRADOR

from .test_acceso import CLAVE, INGRESAR, crear_usuario
from .test_bloqueo import ADMIN, IP_A, LIMITE, MAL, Base

SIMULTANEOS = 10


def ip(numero):
    return f'203.0.113.{numero}'


@tag('bd')
@override_settings(NUAM_LIMITE_FALLOS_USUARIO=8, NUAM_LIMITE_FALLOS_IP=12)
class DistribuidosTests(Base):
    def test_un_usuario_atacado_desde_muchas_direcciones(self):
        for numero in range(8):
            self.assertEqual(self.intentar(ip=ip(numero)).status_code, 200)
        # Ni la clave correcta desde una dirección nueva.
        self.bloqueado(ip=ip(99))
        self.bloqueado(ip=ip(98), url=ADMIN)
        self.assertEqual(AccessFailureLog.objects.count(), 8)
        self.permitido(usuario='admin_prueba', ip=ip(99))

    def test_una_direccion_contra_muchos_usuarios(self):
        for numero in range(12):
            self.assertEqual(
                self.intentar(usuario=f'inexistente{numero}').status_code, 200)
        self.bloqueado()
        self.bloqueado(usuario='admin_prueba')
        self.permitido(ip=ip(1))

    def test_se_libera_al_pasar_la_ventana_aunque_insistan(self):
        for numero in range(8):
            self.intentar(ip=ip(numero))
        with self.despues_de(10):
            for numero in range(5):
                self.bloqueado(ip=ip(50 + numero))
        with self.despues_de(16):
            self.permitido(ip=ip(99))

    def test_bajo_el_limite_no_afecta(self):
        for numero in range(7):
            self.intentar(ip=ip(numero))
        self.permitido(ip=ip(99))

    @override_settings(NUAM_LIMITE_FALLOS_USUARIO=0, NUAM_LIMITE_FALLOS_IP=0)
    def test_cero_desactiva(self):
        for numero in range(15):
            self.intentar(ip=ip(numero))
        self.permitido(ip=ip(99))

    def test_la_respuesta_no_revela_si_el_usuario_existe(self):
        respuestas = []
        for usuario in ('corredor_a', 'no_existe'):
            for numero in range(8):
                self.intentar(usuario=usuario, ip=ip(numero))
            respuestas.append(self.intentar(usuario=usuario, ip=ip(99)))
        self.assertEqual({r.status_code for r in respuestas}, {429})
        self.assertEqual(respuestas[0].content, respuestas[1].content)


@tag('sin_bd')
class ValoresTests(SimpleTestCase):
    def test_valores_configurados(self):
        self.assertEqual(settings.NUAM_LIMITE_FALLOS_USUARIO, 20)
        self.assertEqual(settings.NUAM_LIMITE_FALLOS_IP, 50)

    def test_orden_de_los_backends(self):
        self.assertEqual(settings.AUTHENTICATION_BACKENDS[:2], [
            'axes.backends.AxesStandaloneBackend',
            'cuentas.limites.LimiteDistribuidoBackend'])


@tag('bd', 'concurrencia')
@override_settings(NUAM_ESPERA_INGRESO_MS=30_000)  # Equipos lentos.
class SimultaneosTests(TransactionTestCase):
    """Peticiones reales a la vez, cada una con su conexión."""

    def _fixture_teardown(self):
        """Sin vaciado (la auditoría impide TRUNCATE): se limpia a mano."""
        AccessAttempt.objects.all().delete()
        AccessFailureLog.objects.all().delete()
        User.objects.filter(username__startswith='sim_').delete()

    def setUp(self):
        crear_usuario('sim_admin', ADMINISTRADOR, is_staff=True)

    def lanzar(self, url=INGRESAR, clave=MAL, direccion=lambda n: IP_A):
        def intentar(numero):
            return lambda: self.client_class().post(
                url, {'username': 'sim_admin', 'password': clave},
                REMOTE_ADDR=direccion(numero)).status_code

        estados = en_paralelo(*(intentar(n) for n in range(SIMULTANEOS)))
        self.assertTrue(set(estados) <= {200, 429}, estados)
        return estados

    def test_no_se_evaluan_mas_claves_que_el_limite(self):
        for url in (INGRESAR, ADMIN):
            with self.subTest(url=url):
                AccessAttempt.objects.all().delete()
                AccessFailureLog.objects.all().delete()
                estados = self.lanzar(url)
                # Solo los fallos anteriores al bloqueo responden 200.
                self.assertLess(estados.count(200), LIMITE, estados)
                self.assertEqual(AccessFailureLog.objects.count(), LIMITE)

    @override_settings(NUAM_LIMITE_FALLOS_USUARIO=7)
    def test_desde_direcciones_distintas_respeta_el_total_del_usuario(self):
        estados = self.lanzar(direccion=ip)
        self.assertEqual(estados.count(200), 7, estados)
        self.assertEqual(AccessFailureLog.objects.count(), 7)

    @override_settings(NUAM_ESPERA_INGRESO_MS=200)
    def test_sin_turno_responde_429_sin_evaluar(self):
        peticion = RequestFactory().post(
            INGRESAR, {'username': 'sim_admin'}, REMOTE_ADDR=IP_A)
        otra = connections.create_connection('default')
        try:
            with otra.cursor() as cursor:
                for clave in _claves_de_turno(peticion):
                    cursor.execute('SELECT pg_advisory_lock(%s)', [clave])
            respuesta = self.client.post(
                INGRESAR, {'username': 'sim_admin', 'password': CLAVE},
                REMOTE_ADDR=IP_A)
        finally:
            otra.close()
        self.assertEqual(respuesta.status_code, 429)
        self.assertEqual(respuesta['Retry-After'], '5')
        self.assertContains(
            respuesta, 'otro intento en curso', status_code=429)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertFalse(AccessFailureLog.objects.exists())
        # Liberado el turno, se puede ingresar.
        connection.close()
        self.assertEqual(self.client.post(
            INGRESAR, {'username': 'sim_admin', 'password': CLAVE},
            REMOTE_ADDR=IP_A).status_code, 302)
