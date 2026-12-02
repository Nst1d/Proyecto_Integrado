"""La copia grupal solo usa PostgreSQL local. Pruebas sin base de datos."""
import os
import subprocess
import sys

from django.apps import apps
from django.conf import settings
from django.test import SimpleTestCase, tag

from cuentas.permisos_bd import esperados, sentencias


def ajustes_con(mostrar, **entorno):
    """Carga config.settings en otro proceso con esas variables."""
    codigo = f'from config import settings as s\nprint({mostrar})'
    base = {
        **os.environ, 'DB_HOST': '127.0.0.1', 'NUAM_BD_ADMIN': 'False',
        'PYTHONUTF8': '1', **entorno}
    return subprocess.run(
        [sys.executable, '-c', codigo], cwd=settings.BASE_DIR, env=base,
        capture_output=True, text=True, encoding='utf-8', timeout=60)


@tag('sin_bd')
class SoloBaseLocalTests(SimpleTestCase):
    def test_la_conexion_activa_es_local_y_sin_ssl(self):
        base = settings.DATABASES['default']
        self.assertIn(base['HOST'].lower(), ('localhost', '127.0.0.1'))
        self.assertEqual(base['OPTIONS']['hostaddr'], '127.0.0.1')
        self.assertEqual(base['OPTIONS']['sslmode'], 'disable')

    def test_acepta_localhost_y_loopback(self):
        for host in ('localhost', '127.0.0.1', 'LOCALHOST'):
            salida = ajustes_con(
                "s.DATABASES['default']['OPTIONS']['hostaddr']", DB_HOST=host)
            self.assertEqual(salida.stdout.strip(), '127.0.0.1', salida.stderr)

    def test_rechaza_servidores_remotos(self):
        for host in ('db.example.com', 'aws-0-region.pooler.supabase.com',
                     '10.0.0.5', '192.168.1.20', 'localhost.example.com',
                     '127.0.0.1,db.example.com', ''):
            salida = ajustes_con('s.DB_HOST', DB_HOST=host)
            self.assertNotEqual(salida.returncode, 0, host)
            self.assertIn('ImproperlyConfigured', salida.stderr, host)

    def test_una_variable_de_libpq_no_cambia_el_destino(self):
        salida = ajustes_con(
            "s.DATABASES['default']['OPTIONS']['hostaddr']",
            PGHOSTADDR='203.0.113.10')
        self.assertEqual(salida.stdout.strip(), '127.0.0.1', salida.stderr)

    def test_base_por_defecto(self):
        salida = ajustes_con(
            "s.DATABASES['default']['NAME']", DB_NAME='nuam_grupal')
        self.assertEqual(salida.stdout.strip(), 'nuam_grupal', salida.stderr)

    def test_credenciales_de_administracion_solo_si_se_piden(self):
        entorno = {
            'DB_USER': 'ejecucion', 'DB_PASSWORD': 'x',
            'DB_ADMIN_USER': 'duenio', 'DB_ADMIN_PASSWORD': 'y'}
        for bandera, usuario in (('False', 'ejecucion'), ('True', 'duenio')):
            salida = ajustes_con(
                "s.DATABASES['default']['USER']", NUAM_BD_ADMIN=bandera,
                **entorno)
            self.assertEqual(salida.stdout.strip(), usuario, salida.stderr)

    def test_pedir_administracion_sin_credenciales_no_arranca(self):
        salida = ajustes_con(
            's.DB_HOST', NUAM_BD_ADMIN='True', DB_ADMIN_USER='',
            DB_ADMIN_PASSWORD='')
        self.assertNotEqual(salida.returncode, 0)
        self.assertIn('DB_ADMIN_USER', salida.stderr)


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

    def test_sin_privilegios_amplios_ni_contrasena(self):
        for prohibido in ('ALL', 'TRUNCATE', 'PASSWORD', ' SUPERUSER',
                          ' BYPASSRLS'):
            self.assertNotIn(prohibido, self.sql)
