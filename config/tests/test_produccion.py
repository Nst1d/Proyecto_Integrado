"""Ajustes de producción y script del rol de ejecución. Sin base de datos.

El script docs/sql/nuam_app.sql no se ejecuta aquí: solo se revisa su texto.
"""
import os
import subprocess
import sys
import tempfile

from django.apps import apps
from django.conf import settings
from django.test import SimpleTestCase, tag

from cuentas.management.commands.comprobar_rol import usuario_de_conexion
from cuentas.permisos_bd import esperados, sentencias

AJUSTES = (
    'SECURE_SSL_REDIRECT', 'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE',
    'SECURE_HSTS_SECONDS', 'SECURE_PROXY_SSL_HEADER', 'CSRF_TRUSTED_ORIGINS')


def ajustes_con(usuario=False, **entorno):
    """Carga config.settings en otro proceso con esas variables."""
    mostrar = ("s.DATABASES['default']['USER']" if usuario
               else f'[getattr(s, n, None) for n in {AJUSTES!r}]')
    codigo = f'from config import settings as s\nprint({mostrar})'
    base = {
        **os.environ, 'DJANGO_DEBUG': 'False', 'NUAM_PRODUCCION': 'False',
        'NUAM_HSTS_SEGUNDOS': '0', 'NUAM_PROXY_HTTPS': 'False',
        'NUAM_ORIGENES_CSRF': '', 'NUAM_BD_ADMIN': 'False',
        'PYTHONUTF8': '1', **entorno}
    return subprocess.run(
        [sys.executable, '-c', codigo], cwd=settings.BASE_DIR, env=base,
        capture_output=True, text=True, encoding='utf-8', timeout=60)


@tag('sin_bd')
class AjustesDeProduccionTests(SimpleTestCase):
    def test_en_local_no_se_exige_https(self):
        salida = ajustes_con()
        self.assertEqual(
            salida.stdout.strip(),
            '[None, None, None, None, None, []]', salida.stderr)

    def test_produccion_activa_https_y_cookies_seguras(self):
        salida = ajustes_con(NUAM_PRODUCCION='True')
        self.assertEqual(
            salida.stdout.strip(),
            '[True, True, True, 0, None, []]', salida.stderr)

    def test_proxy_hsts_y_origenes_solo_si_se_piden(self):
        salida = ajustes_con(
            NUAM_PRODUCCION='True', NUAM_PROXY_HTTPS='True',
            NUAM_HSTS_SEGUNDOS='3600',
            NUAM_ORIGENES_CSRF='https://nuam.example')
        self.assertEqual(
            salida.stdout.strip(),
            "[True, True, True, 3600, ('HTTP_X_FORWARDED_PROTO', 'https'),"
            " ['https://nuam.example']]", salida.stderr)

    def test_credenciales_de_administracion_solo_si_se_piden(self):
        entorno = {
            'DB_USER': 'ejecucion', 'DB_PASSWORD': 'x',
            'DB_ADMIN_USER': 'duenio', 'DB_ADMIN_PASSWORD': 'y'}
        for bandera, usuario in (('False', 'ejecucion'), ('True', 'duenio')):
            salida = ajustes_con(
                usuario=True, NUAM_BD_ADMIN=bandera, **entorno)
            self.assertEqual(salida.stdout.strip(), usuario, salida.stderr)

    def test_pedir_administracion_sin_credenciales_no_arranca(self):
        salida = ajustes_con(
            NUAM_BD_ADMIN='True', DB_ADMIN_USER='', DB_ADMIN_PASSWORD='')
        self.assertNotEqual(salida.returncode, 0)
        self.assertIn('DB_ADMIN_USER', salida.stderr)

    def test_produccion_con_debug_no_arranca(self):
        salida = ajustes_con(NUAM_PRODUCCION='True', DJANGO_DEBUG='True')
        self.assertNotEqual(salida.returncode, 0)
        self.assertIn('ImproperlyConfigured', salida.stderr)


ESTATICOS = """
import sys, django
from django.conf import settings
django.setup()
settings.STATIC_ROOT = sys.argv[1]
from django.core.management import call_command
from django.templatetags.static import static
from django.test import Client
call_command('collectstatic', interactive=False, verbosity=0)
for nombre in ('css/nuam.css', 'js/ingreso.js', 'admin/css/base.css'):
    url = static(nombre)
    r = Client().get(url, HTTP_HOST='localhost', HTTP_X_FORWARDED_PROTO='https',
                     HTTP_ACCEPT_ENCODING='gzip')
    print(url != '/static/' + nombre, r.status_code,
          r.get('Content-Encoding'), 'immutable' in r.get('Cache-Control', ''))
r = Client().get(static('css/nuam.css'), HTTP_HOST='localhost')
print(r.status_code)
"""


@tag('sin_bd')
class EstaticosDeProduccionTests(SimpleTestCase):
    def test_collectstatic_y_distribucion_con_whitenoise(self):
        entorno = {
            **os.environ, 'DJANGO_SETTINGS_MODULE': 'config.settings',
            'DJANGO_DEBUG': 'False', 'NUAM_PRODUCCION': 'True',
            'NUAM_PROXY_HTTPS': 'True', 'DJANGO_ALLOWED_HOSTS': 'localhost',
            'PYTHONUTF8': '1'}
        with tempfile.TemporaryDirectory() as destino:
            salida = subprocess.run(
                [sys.executable, '-c', ESTATICOS, destino],
                cwd=settings.BASE_DIR, env=entorno, capture_output=True,
                text=True, encoding='utf-8', timeout=180)
        self.assertEqual(
            salida.stdout.splitlines(),
            ['True 200 gzip True'] * 3 + ['301'], salida.stderr)


@tag('sin_bd')
class ScriptDelRolTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sql = sentencias()
        cls.permisos = esperados()

    def test_cubre_todas_las_tablas_de_la_aplicacion(self):
        tablas = {
            m._meta.db_table
            for m in apps.get_models(include_auto_created=True)}
        self.assertEqual(set(self.permisos), tablas | {'django_migrations'})

    def test_la_auditoria_solo_admite_insertar_y_leer(self):
        self.assertEqual(
            self.permisos['auditoria_auditoria'], {'SELECT', 'INSERT'})

    def test_las_calificaciones_no_se_borran(self):
        for tabla in self.permisos:
            if tabla.startswith(('calificaciones_', 'cargas_', 'auditoria_')):
                self.assertNotIn('DELETE', self.permisos[tabla], tabla)

    def test_usuario_para_el_pooler(self):
        for configurado, esperado in (
                ('postgres.abc', 'nuam_app.abc'), ('postgres', 'nuam_app')):
            self.assertEqual(usuario_de_conexion(configurado), esperado)

    def test_sin_privilegios_amplios_ni_contrasena(self):
        for prohibido in ('ALL', 'TRUNCATE', 'PASSWORD', ' SUPERUSER',
                          ' BYPASSRLS'):
            self.assertNotIn(prohibido, self.sql)
