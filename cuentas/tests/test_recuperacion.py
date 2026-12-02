"""Recuperación de contraseña (HU-10, criterios 1 a 8). Datos ficticios."""
import re
import secrets
import threading
import time
from datetime import datetime, timedelta
from logging import LogRecord
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.core.mail.backends.locmem import EmailBackend
from django.db import connection
from django.test import (
    Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings,
    tag)
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from cuentas import envios
from cuentas.roles import ADMINISTRADOR

from .test_acceso import CLAVE, INGRESAR, crear_usuario

SOLICITAR = reverse('cuentas:recuperar')
ENVIADO = reverse('cuentas:recuperar_enviado')
COMPLETO = reverse('cuentas:recuperar_completo')
CORREO = 'persona@ejemplo.test'
NUEVA = secrets.token_urlsafe(16)


@tag('bd')
@override_settings(NUAM_RECUPERACION_ACTIVA=True)
class RecuperacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = crear_usuario(
            'persona', ADMINISTRADOR, email=CORREO)

    def setUp(self):
        cache.clear()
        # En el mismo hilo: los datos de esta prueba no se confirman en la base.
        # El hilo real se prueba en SegundoPlanoTests.
        parche = mock.patch(
            'cuentas.recuperacion.en_segundo_plano', lambda tarea: tarea())
        parche.start()
        self.addCleanup(parche.stop)

    def pedir(self, correo=CORREO, **extra):
        return self.client.post(SOLICITAR, {'email': correo}, **extra)

    def enlace(self):
        self.pedir()
        return re.search(
            r'https?://testserver(\S+)', mail.outbox[-1].body)[1]

    def abrir(self, enlace):
        """Como el navegador: Django redirige para sacar el token de la URL."""
        respuesta = self.client.get(enlace, follow=True)
        destino = (respuesta.redirect_chain or [(enlace, 200)])[-1][0]
        return destino, respuesta

    def cambiar(self, destino, clave=NUEVA):
        return self.client.post(
            destino, {'new_password1': clave, 'new_password2': clave})

    def test_se_llega_desde_el_ingreso(self):
        self.assertContains(self.client.get(INGRESAR), f'href="{SOLICITAR}"')
        self.assertContains(self.client.get(SOLICITAR), 'Enviar enlace')

    def test_envia_un_enlace_sin_contrasenas(self):
        self.assertRedirects(self.pedir(), ENVIADO)
        correo, = mail.outbox
        self.assertEqual(correo.to, [CORREO])
        self.assertIn('/cuentas/restablecer/', correo.body)
        self.assertIn('30 minutos', correo.body)
        for secreto in (CLAVE, self.usuario.password):
            self.assertNotIn(secreto, correo.body)

    def test_correo_desconocido_o_cuenta_inactiva_responden_igual(self):
        crear_usuario(
            'baja', ADMINISTRADOR, email='baja@ejemplo.test', is_active=False)
        paginas = []
        for correo in (CORREO, 'nadie@ejemplo.test', 'baja@ejemplo.test'):
            respuesta = self.pedir(correo)
            self.assertRedirects(
                respuesta, ENVIADO, fetch_redirect_response=False)
            paginas.append(self.client.get(ENVIADO).content)
        self.assertEqual(len(set(paginas)), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_flujo_completo_y_el_enlace_no_se_reutiliza(self):
        enlace = self.enlace()
        destino, pagina = self.abrir(enlace)
        self.assertContains(pagina, 'Nueva contraseña')
        self.assertRedirects(self.cambiar(destino), COMPLETO)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(NUEVA))
        self.assertNotIn('_auth_user_id', self.client.session)
        self.client = Client()
        destino, pagina = self.abrir(enlace)
        self.assertContains(pagina, 'venció o ya fue utilizado')
        self.cambiar(destino, secrets.token_urlsafe(16))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(NUEVA))

    def test_enlace_vencido(self):
        enlace = self.enlace()
        despues = datetime.now() + timedelta(
            seconds=settings.PASSWORD_RESET_TIMEOUT + 60)
        with mock.patch.object(
                default_token_generator, '_now', return_value=despues):
            _, pagina = self.abrir(enlace)
        self.assertContains(pagina, 'venció o ya fue utilizado')

    def test_enlace_alterado(self):
        enlace = self.enlace().rstrip('/')[:-4] + 'zzzz/'
        _, pagina = self.abrir(enlace)
        self.assertContains(pagina, 'venció o ya fue utilizado')

    def test_exige_una_contrasena_valida(self):
        destino, _ = self.abrir(self.enlace())
        for clave in ('123', '12345678', 'password', 'persona'):
            with self.subTest(clave=clave):
                respuesta = self.cambiar(destino, clave)
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'role="alert"')
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(CLAVE))

    def test_libera_el_bloqueo_por_intentos(self):
        for _ in range(5):
            self.client.post(
                INGRESAR, {'username': 'persona', 'password': 'mala'})
        destino, _ = self.abrir(self.enlace())
        self.cambiar(destino)
        self.assertEqual(self.client.post(
            INGRESAR, {'username': 'persona', 'password': NUEVA},
        ).status_code, 302)

    def test_limite_de_solicitudes_por_correo(self):
        for numero in range(6):
            self.assertRedirects(
                self.pedir(REMOTE_ADDR=f'203.0.113.{numero}'), ENVIADO,
                fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 3)

    @override_settings(NUAM_RECUPERACION_POR_CORREO=100)
    def test_limite_de_solicitudes_por_direccion(self):
        for _ in range(8):
            self.pedir()
        self.assertEqual(len(mail.outbox), 5)

    def test_la_peticion_no_consulta_la_cuenta_ni_envia(self):
        """Mismo trabajo exista o no el correo: contra la enumeración."""
        pendientes = []
        consultas = []
        with mock.patch(
                'cuentas.recuperacion.en_segundo_plano', pendientes.append):
            for correo in (CORREO, 'nadie@ejemplo.test'):
                with CaptureQueriesContext(connection) as hechas:
                    self.pedir(correo)
                consultas.append([c['sql'] for c in hechas])
        for sql in consultas[0] + consultas[1]:
            self.assertNotIn('auth_user', sql)
        self.assertEqual(len(consultas[0]), len(consultas[1]))
        self.assertEqual(len(pendientes), 2)
        self.assertEqual(mail.outbox, [])
        for tarea in pendientes:
            tarea()
        self.assertEqual([c.to for c in mail.outbox], [[CORREO]])

    def test_el_enlace_usa_https_y_el_dominio_de_la_peticion(self):
        self.pedir(secure=True)
        self.assertIn(
            'https://testserver/cuentas/restablecer/', mail.outbox[0].body)

    def test_exige_csrf(self):
        estricto = Client(enforce_csrf_checks=True)
        self.assertEqual(estricto.post(
            SOLICITAR, {'email': CORREO}).status_code, 403)
        self.assertEqual(mail.outbox, [])

    @override_settings(NUAM_RECUPERACION_ACTIVA=False)
    def test_sin_correo_configurado_no_existe(self):
        self.assertNotContains(self.client.get(INGRESAR), SOLICITAR)
        for ruta in (SOLICITAR, ENVIADO, COMPLETO):
            self.assertEqual(self.client.get(ruta).status_code, 404)
        self.assertEqual(self.pedir().status_code, 404)
        self.assertEqual(mail.outbox, [])


class Retenido(EmailBackend):
    """No envía hasta que la prueba lo libere: imita una red lenta."""

    liberar = threading.Event()
    hilos = []
    sesiones = []  # Identificador en PostgreSQL de la conexión del hilo.

    def send_messages(self, mensajes):
        self.hilos.append(threading.current_thread().name)
        self.sesiones.append(connection.connection.info.backend_pid)
        if not self.liberar.wait(20):
            raise TimeoutError
        return super().send_messages(mensajes)


@tag('bd', 'concurrencia')
@override_settings(
    NUAM_RECUPERACION_ACTIVA=True,
    EMAIL_BACKEND=f'{__name__}.Retenido')
class SegundoPlanoTests(TransactionTestCase):
    """Con el hilo real, que usa su propia conexión a la base."""

    def _fixture_teardown(self):
        """Sin vaciado (la auditoría impide TRUNCATE): se limpia a mano."""
        User.objects.filter(username='sp_persona').delete()

    def setUp(self):
        cache.clear()
        mail.outbox = []
        Retenido.liberar.clear()
        Retenido.hilos.clear()
        self.addCleanup(Retenido.liberar.set)
        self.usuario = crear_usuario(
            'sp_persona', ADMINISTRADOR, email=CORREO)

    def pedir(self, **extra):
        self.assertRedirects(
            self.client.post(SOLICITAR, {'email': CORREO}, **extra), ENVIADO,
            fetch_redirect_response=False)

    def test_responde_antes_de_enviar_y_el_enlace_funciona(self):
        self.pedir()
        # Ya respondió y el envío sigue retenido.
        self.assertEqual(mail.outbox, [])
        Retenido.liberar.set()
        envios.esperar()
        self.assertTrue(Retenido.hilos[0].startswith('recuperacion'))
        correo, = mail.outbox
        enlace = re.search(r'https?://testserver(\S+)', correo.body)[1]
        destino = self.client.get(enlace).url
        self.assertRedirects(self.client.post(
            destino, {'new_password1': NUEVA, 'new_password2': NUEVA}),
            COMPLETO)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(NUEVA))

    def test_el_hilo_cierra_su_conexion(self):
        Retenido.liberar.set()
        Retenido.sesiones.clear()
        self.pedir()
        self.pedir()
        envios.esperar()
        self.assertEqual(len(set(Retenido.sesiones)), 2)  # Una por envío.
        with connection.cursor() as cursor:
            self.assertNotIn(
                cursor.connection.info.backend_pid, Retenido.sesiones)
            for _ in range(100):  # El servidor tarda un instante en cerrar.
                cursor.execute(
                    'SELECT count(*) FROM pg_stat_activity'
                    ' WHERE pid = ANY(%s)', [Retenido.sesiones])
                abiertas = cursor.fetchone()[0]
                if not abiertas:
                    break
                time.sleep(0.05)
        self.assertEqual(abiertas, 0)

    def test_los_limites_siguen_vigentes(self):
        Retenido.liberar.set()
        for numero in range(6):
            self.pedir(REMOTE_ADDR=f'203.0.113.{numero}')
        envios.esperar()
        self.assertEqual(len(mail.outbox), 3)

    def test_un_fallo_de_envio_no_cambia_la_respuesta_ni_detiene_la_cola(self):
        Retenido.liberar.set()
        with mock.patch.object(
                Retenido, 'send_messages', side_effect=OSError('red')):
            with self.assertLogs('django.contrib.auth', 'ERROR') as anotado:
                self.pedir()
                envios.esperar()
        self.assertNotIn(CORREO, anotado.records[0].getMessage())
        self.pedir()
        envios.esperar()
        self.assertEqual(len(mail.outbox), 1)


@tag('sin_bd')
class ColaDeEnvioTests(SimpleTestCase):
    def setUp(self):
        # Estas pruebas no usan la base; el cierre de conexiones se omite.
        parche = mock.patch.object(envios.connections, 'close_all')
        parche.start()  # Cada prueba puede cambiar su comportamiento.
        self.addCleanup(parche.stop)

    def test_un_error_no_registra_el_detalle(self):
        def fallar():
            raise ValueError(CORREO)

        with self.assertLogs('django.contrib.auth', 'ERROR') as anotado:
            envios.en_segundo_plano(fallar)
            envios.esperar()
        self.assertIn('ValueError', anotado.output[0])
        self.assertNotIn(CORREO, anotado.output[0])

    def test_con_la_cola_llena_descarta_sin_esperar(self):
        liberar = threading.Event()
        hechas = []

        def tarea():
            liberar.wait(20)
            hechas.append(1)

        with self.assertLogs('django.contrib.auth', 'ERROR') as anotado:
            for _ in range(envios.MAXIMO_EN_ESPERA + 3):
                envios.en_segundo_plano(tarea)
            liberar.set()
            envios.esperar()
        self.assertEqual(len(hechas), envios.MAXIMO_EN_ESPERA)
        self.assertEqual(len(anotado.output), 3)

    def test_muchas_solicitudes_usan_un_solo_hilo(self):
        nombres = set()
        for _ in range(10):
            for _ in range(envios.MAXIMO_EN_ESPERA):
                envios.en_segundo_plano(
                    lambda: nombres.add(threading.current_thread().name))
            envios.esperar()
        self.assertEqual(len(nombres), 1)
        self.assertEqual(sum(
            hilo.name.startswith('recuperacion')
            for hilo in threading.enumerate()), 1)

    def test_los_fallos_no_agotan_los_cupos(self):
        def fallar():
            raise OSError

        envios.connections.close_all.side_effect = OSError
        with self.assertLogs('django.contrib.auth', 'ERROR') as anotado:
            for _ in range(envios.MAXIMO_EN_ESPERA * 2):
                envios.en_segundo_plano(fallar)
                envios.esperar()
        self.assertNotIn('llena', ' '.join(anotado.output))
