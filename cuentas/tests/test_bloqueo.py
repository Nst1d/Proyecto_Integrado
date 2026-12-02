"""Bloqueo de accesos y caducidad de sesión. SEC-17 y SEC-18.

Las pruebas 'bd' usan la base temporal. Datos y direcciones ficticios.
"""
import json
import secrets
from contextlib import contextmanager
from datetime import timedelta
from importlib.metadata import version
from io import StringIO
from unittest import mock

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.conf import settings
from django.core.management import call_command
from django.test import (
    RequestFactory, SimpleTestCase, TestCase, override_settings, tag)
from django.urls import reverse
from django.utils import timezone

from auditoria.models import Auditoria
from cuentas.roles import ADMINISTRADOR, CORREDOR
from cuentas.models import Corredora
from cuentas.seguridad import ip_del_cliente

from .test_acceso import (
    CLAVE, INGRESAR, LISTA, PANEL, SALIR, crear_usuario)

ADMIN = reverse('admin:login')
LIMITE = 5
IP_A = '198.51.100.10'
IP_B = '198.51.100.20'
MAL = 'clave-incorrecta-ficticia'


@tag('sin_bd')
class ConfiguracionTests(SimpleTestCase):
    def test_backend_y_middleware(self):
        self.assertEqual(
            settings.AUTHENTICATION_BACKENDS[0],
            'axes.backends.AxesStandaloneBackend')
        self.assertEqual(
            settings.MIDDLEWARE[-1], 'axes.middleware.AxesMiddleware')

    def test_bloqueo_activo_temporal_y_por_usuario_e_ip(self):
        self.assertTrue(settings.AXES_ENABLED)
        self.assertEqual(settings.AXES_FAILURE_LIMIT, LIMITE)
        self.assertEqual(settings.AXES_COOLOFF_TIME, timedelta(minutes=15))
        self.assertEqual(
            settings.AXES_LOCKOUT_PARAMETERS, [['username', 'ip_address']])
        self.assertFalse(settings.AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT)

    def test_version_instalada_igual_a_la_fijada(self):
        fijadas = (settings.BASE_DIR / 'requirements.txt').read_text('utf-8')
        self.assertIn(
            f'django-axes=={version("django-axes")}', fijadas.splitlines())


@tag('sin_bd')
class DireccionDelClienteTests(SimpleTestCase):
    def ip(self, **meta):
        meta.setdefault('REMOTE_ADDR', '10.0.0.1')
        return ip_del_cliente(RequestFactory().get('/', **meta))

    def test_por_defecto_ignora_las_cabeceras(self):
        self.assertEqual(settings.NUAM_PROXIES_CONFIABLES, 0)
        self.assertEqual(self.ip(
            HTTP_X_FORWARDED_FOR=IP_A, HTTP_X_REAL_IP=IP_A,
            HTTP_FORWARDED=f'for={IP_A}', HTTP_CLIENT_IP=IP_A,
            HTTP_TRUE_CLIENT_IP=IP_A, HTTP_CF_CONNECTING_IP=IP_A), '10.0.0.1')

    @override_settings(NUAM_PROXIES_CONFIABLES=1)
    def test_un_proxy_toma_la_ultima_entrada(self):
        self.assertEqual(
            self.ip(HTTP_X_FORWARDED_FOR=f'{IP_B}, {IP_A}'), IP_A)

    @override_settings(NUAM_PROXIES_CONFIABLES=2)
    def test_dos_proxies(self):
        self.assertEqual(self.ip(
            HTTP_X_FORWARDED_FOR=f'1.2.3.4, {IP_A}, 10.0.0.9'), IP_A)

    @override_settings(NUAM_PROXIES_CONFIABLES=2)
    def test_cadena_corta_o_invalida_usa_la_conexion(self):
        for cadena in ('', IP_A, 'no-es-ip, 10.0.0.9', f"' OR 1=1, {IP_A}"):
            with self.subTest(cadena=cadena):
                self.assertEqual(
                    self.ip(HTTP_X_FORWARDED_FOR=cadena), '10.0.0.1')

    def test_sin_direccion(self):
        self.assertIsNone(self.ip(REMOTE_ADDR=''))


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corredora = Corredora.objects.create(nombre='Corredora A')
        cls.admin = crear_usuario('admin_prueba', ADMINISTRADOR, is_staff=True)
        cls.corredor = crear_usuario('corredor_a', CORREDOR, cls.corredora)

    def intentar(self, usuario='corredor_a', clave=MAL, ip=IP_A,
                 url=INGRESAR, datos=None, **meta):
        cliente = self.client_class()
        respuesta = cliente.post(
            url, {'username': usuario, 'password': clave, **(datos or {})},
            REMOTE_ADDR=ip, **meta)
        respuesta.ingreso = '_auth_user_id' in cliente.session
        return respuesta

    def fallar(self, veces=LIMITE, **opciones):
        return [self.intentar(**opciones).status_code for _ in range(veces)]

    def bloqueado(self, **opciones):
        respuesta = self.intentar(clave=CLAVE, **opciones)
        self.assertEqual(respuesta.status_code, 429)
        self.assertFalse(respuesta.ingreso)

    def permitido(self, **opciones):
        respuesta = self.intentar(clave=CLAVE, **opciones)
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(respuesta.ingreso)

    @contextmanager
    def despues_de(self, minutos):
        """Adelanta el reloj de axes y el de los campos de fecha."""
        futuro = timezone.now() + timedelta(minutes=minutos)
        with mock.patch('axes.handlers.proxy.now', return_value=futuro):
            with mock.patch(
                    'django.utils.timezone.now', return_value=futuro):
                yield


@tag('bd')
class BloqueoTests(Base):
    def test_pantalla_propia_bloquea_al_quinto_fallo(self):
        self.assertEqual(self.fallar(), [200, 200, 200, 200, 429])
        self.bloqueado()

    def test_admin_bloquea_al_quinto_fallo(self):
        opciones = {'usuario': 'admin_prueba', 'url': ADMIN}
        self.assertEqual(self.fallar(**opciones), [200, 200, 200, 200, 429])
        self.bloqueado(**opciones)

    def test_admin_acepta_la_clave_correcta_sin_bloqueo(self):
        self.permitido(usuario='admin_prueba', url=ADMIN)

    def test_el_contador_es_comun_a_ambos_accesos(self):
        self.fallar(3, usuario='admin_prueba')
        self.fallar(2, usuario='admin_prueba', url=ADMIN)
        for url in (INGRESAR, ADMIN):
            with self.subTest(url=url):
                self.bloqueado(usuario='admin_prueba', url=url)

    def test_cuatro_fallos_no_bloquean(self):
        self.fallar(LIMITE - 1)
        self.permitido()

    def test_un_ingreso_correcto_reinicia_el_contador(self):
        self.fallar(LIMITE - 1)
        self.permitido()
        self.assertEqual(self.fallar(LIMITE - 1), [200] * (LIMITE - 1))
        self.permitido()

    def test_usuario_inexistente_recibe_la_misma_respuesta(self):
        existente = self.fallar(LIMITE - 1) and self.intentar()
        inexistente = (self.fallar(LIMITE - 1, usuario='no_existe')
                       and self.intentar(usuario='no_existe'))
        for respuesta in (existente, inexistente):
            self.assertEqual(respuesta.status_code, 429)
            self.assertEqual(respuesta['Retry-After'], '900')
        self.assertEqual(existente.content, inexistente.content)
        self.assertNotIn(b'corredor_a', existente.content)

    def test_la_peticion_ajax_no_revela_si_el_usuario_existe(self):
        self.fallar()
        respuesta = self.intentar(HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(respuesta.status_code, 429)
        self.assertTrue(respuesta['Content-Type'].startswith('text/html'))
        self.assertNotIn(b'corredor_a', respuesta.content)


@tag('bd')
class TemporalidadTests(Base):
    def test_se_libera_a_los_15_minutos(self):
        self.fallar()
        with self.despues_de(14):
            self.bloqueado()
        with self.despues_de(16):
            self.permitido()

    def test_insistir_no_alarga_el_bloqueo(self):
        self.fallar()
        with self.despues_de(10):
            self.assertEqual(self.fallar(10), [429] * 10)
        with self.despues_de(16):
            self.permitido()

    def test_tras_liberarse_vuelve_a_tener_cinco_intentos(self):
        self.fallar()
        with self.despues_de(16):
            self.assertEqual(self.fallar(), [200, 200, 200, 200, 429])

    def test_desbloqueo_manual(self):
        self.fallar()
        call_command('axes_reset_username', 'corredor_a', stdout=StringIO())
        self.permitido()


@tag('bd')
class AbusoTests(Base):
    def test_otra_ip_no_queda_afectada(self):
        """Un atacante no deja fuera a la persona legítima desde otra red."""
        self.fallar(ip=IP_B)
        self.bloqueado(ip=IP_B)
        self.permitido(ip=IP_A)
        # El ingreso legítimo no libera al atacante.
        self.bloqueado(ip=IP_B)

    def test_otro_usuario_en_la_misma_ip_no_queda_afectado(self):
        self.fallar()
        self.permitido(usuario='admin_prueba')

    def test_cambiar_el_navegador_no_evita_el_bloqueo(self):
        for numero in range(LIMITE):
            self.intentar(HTTP_USER_AGENT=f'navegador-{numero}')
        self.bloqueado(HTTP_USER_AGENT='navegador-nuevo')

    def test_falsificar_cabeceras_no_evita_el_bloqueo(self):
        for numero in range(LIMITE):
            self.intentar(
                HTTP_X_FORWARDED_FOR=f'203.0.113.{numero}',
                HTTP_X_REAL_IP=f'203.0.113.{numero}')
        self.bloqueado(HTTP_X_FORWARDED_FOR='203.0.113.99')
        self.assertEqual(
            set(AccessAttempt.objects.values_list('ip_address', flat=True)),
            {IP_A})

    @override_settings(NUAM_PROXIES_CONFIABLES=1)
    def test_detras_de_un_proxy_cuenta_la_ip_que_el_proxy_agrega(self):
        proxy = '10.0.0.1'
        for numero in range(LIMITE):
            self.intentar(
                ip=proxy,
                HTTP_X_FORWARDED_FOR=f'203.0.113.{numero}, {IP_B}')
        self.bloqueado(ip=proxy, HTTP_X_FORWARDED_FOR=IP_B)
        self.permitido(ip=proxy, HTTP_X_FORWARDED_FOR=IP_A)


@tag('bd')
class RegistroTests(Base):
    def todo_lo_guardado(self):
        return json.dumps(
            [*AccessAttempt.objects.values(),
             *AccessFailureLog.objects.values(),
             *AccessLog.objects.values()], default=str)

    def test_registra_los_fallos_y_marca_el_bloqueo(self):
        self.fallar()
        fallos = AccessFailureLog.objects.filter(
            username='corredor_a', ip_address=IP_A)
        self.assertEqual(fallos.count(), LIMITE)
        self.assertEqual(fallos.filter(locked_out=True).count(), 1)
        self.assertEqual(
            AccessAttempt.objects.get().failures_since_start, LIMITE)
        self.assertEqual(
            sorted(set(fallos.values_list('path_info', flat=True))),
            [INGRESAR])

    def test_sin_contrasenas_ni_tokens(self):
        secretos = {nombre: f'{nombre}-{secrets.token_hex(12)}' for nombre in (
            'clave', 'csrf', 'destino', 'otro', 'consulta')}
        for _ in range(3):  # Crea y actualiza el mismo registro.
            self.intentar(
                clave=secretos['clave'],
                url=f'{INGRESAR}?token={secretos["consulta"]}',
                datos={'csrfmiddlewaretoken': secretos['csrf'],
                       'next': f'/x?k={secretos["destino"]}',
                       'campo_ajeno': secretos['otro']})
        self.permitido(ip=IP_B)
        self.intentar(url=ADMIN, clave=secretos['clave'])
        guardado = self.todo_lo_guardado()
        self.assertIn('corredor_a', guardado)
        for secreto in (*secretos.values(), CLAVE, self.corredor.password):
            self.assertNotIn(secreto, guardado)
        for intento in AccessAttempt.objects.all():
            self.assertEqual((intento.get_data, intento.post_data), ('', ''))

    def test_clave_escrita_en_el_campo_de_usuario_no_se_guarda(self):
        equivocada = f'Secreta-{secrets.token_hex(12)}'
        self.assertEqual(
            self.fallar(usuario=equivocada), [200, 200, 200, 200, 429])
        guardado = self.todo_lo_guardado()
        self.assertNotIn(equivocada, guardado)
        self.assertIn('desconocido:', guardado)

    def test_los_ingresos_correctos_no_se_registran(self):
        self.permitido()
        self.assertFalse(AccessLog.objects.exists())
        self.assertFalse(AccessAttempt.objects.exists())

    def test_separado_de_la_auditoria_de_negocio(self):
        self.fallar()
        self.assertFalse(Auditoria.objects.exists())

    def test_limpieza_conserva_los_ultimos_30_dias(self):
        self.fallar(2)
        antiguo = AccessFailureLog.objects.first()
        AccessFailureLog.objects.filter(pk=antiguo.pk).update(
            attempt_time=timezone.now() - timedelta(days=31))
        call_command(
            'axes_reset_failure_logs', '--age', '30', stdout=StringIO())
        self.assertEqual(AccessFailureLog.objects.count(), 1)
        self.assertFalse(
            AccessFailureLog.objects.filter(pk=antiguo.pk).exists())

    def test_el_administrador_funcional_no_ve_ni_borra_los_intentos(self):
        self.fallar(1)
        self.client.force_login(self.admin)
        for modelo in ('accessattempt', 'accessfailurelog'):
            with self.subTest(modelo=modelo):
                url = reverse(f'admin:axes_{modelo}_changelist')
                self.assertEqual(self.client.get(url).status_code, 403)


@tag('bd')
class SesionCaducaTests(Base):
    def a_los(self, minutos, inicio):
        return mock.patch(
            'django.utils.timezone.now',
            return_value=inicio + timedelta(minutes=minutos))

    def test_caduca_tras_30_minutos_sin_actividad(self):
        inicio = timezone.now()
        self.permitido_en_este_cliente()
        with self.a_los(31, inicio):
            self.assertRedirects(
                self.client.get(LISTA), f'{INGRESAR}?next={LISTA}')

    def test_la_actividad_renueva_el_plazo(self):
        inicio = timezone.now()
        self.permitido_en_este_cliente()
        for minutos in (20, 45, 70):
            with self.a_los(minutos, inicio):
                self.assertEqual(self.client.get(LISTA).status_code, 200)
        with self.a_los(101, inicio):
            self.assertEqual(self.client.get(LISTA).status_code, 302)

    def test_cerrar_sesion_sigue_funcionando(self):
        self.permitido_en_este_cliente()
        self.assertRedirects(self.client.post(SALIR), INGRESAR)

    def permitido_en_este_cliente(self):
        respuesta = self.client.post(
            INGRESAR, {'username': 'corredor_a', 'password': CLAVE})
        self.assertRedirects(respuesta, PANEL)
        self.assertEqual(self.client.session.get_expiry_age(), 1800)
