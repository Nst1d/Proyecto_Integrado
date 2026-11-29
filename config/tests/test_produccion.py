"""Ajustes de producción y script del rol de ejecución. Sin base de datos.

El script docs/sql/nuam_app.sql no se ejecuta aquí: solo se revisa su texto.
"""
import os
import re
import subprocess
import sys

from django.apps import apps
from django.conf import settings
from django.test import SimpleTestCase, tag

AJUSTES = (
    'SECURE_SSL_REDIRECT', 'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE',
    'SECURE_HSTS_SECONDS', 'SECURE_PROXY_SSL_HEADER', 'CSRF_TRUSTED_ORIGINS')


def ajustes_con(**entorno):
    """Carga config.settings en otro proceso con esas variables."""
    codigo = (
        'from config import settings as s\n'
        f'print([getattr(s, n, None) for n in {AJUSTES!r}])')
    base = {
        **os.environ, 'DJANGO_DEBUG': 'False', 'NUAM_PRODUCCION': 'False',
        'NUAM_HSTS_SEGUNDOS': '0', 'NUAM_PROXY_HTTPS': 'False',
        'NUAM_ORIGENES_CSRF': '', 'PYTHONUTF8': '1', **entorno}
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

    def test_produccion_con_debug_no_arranca(self):
        salida = ajustes_con(NUAM_PRODUCCION='True', DJANGO_DEBUG='True')
        self.assertNotEqual(salida.returncode, 0)
        self.assertIn('ImproperlyConfigured', salida.stderr)


@tag('sin_bd')
class ScriptDelRolTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        texto = (settings.BASE_DIR / 'docs/sql/nuam_app.sql').read_text(
            encoding='utf-8')
        sql = re.sub(r'--[^\n]*', '', texto)
        cls.sql = sql
        cls.permisos = {}
        for privilegios, tablas in re.findall(
                r'GRANT ([A-Z, ]+?) ON\s+([a-z_,\s]+?)\s+TO nuam_app', sql):
            for tabla in re.findall(r'[a-z_]+', tablas):
                cls.permisos.setdefault(tabla, set()).update(
                    re.findall(r'[A-Z]+', privilegios))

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

    def test_sin_privilegios_amplios_ni_contrasena(self):
        for prohibido in ('ALL', 'TRUNCATE', 'PASSWORD', ' SUPERUSER',
                          ' BYPASSRLS'):
            self.assertNotIn(prohibido, self.sql)
