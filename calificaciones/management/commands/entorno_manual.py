"""Aplicación local sobre una base DESECHABLE, para probar a mano.

    manage.py entorno_manual              # crea la base si falta y la sirve
    manage.py entorno_manual --eliminar   # la borra

Crea `test_manual` en el mismo servidor, le aplica las migraciones, carga los
datos de demostración y levanta el servidor en http://localhost:8001/. La base
principal no se escribe.
"""
import os
import subprocess
import sys

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

BASE = 'test_manual'
PUERTO = '8001'


class Command(BaseCommand):
    help = 'Servidor local sobre una base temporal para pruebas manuales.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--nombre', default=BASE,
            help='Nombre de la base temporal; debe empezar por test_.')
        parser.add_argument('--puerto', default=PUERTO)
        parser.add_argument(
            '--eliminar', action='store_true',
            help='Borra la base temporal.')

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                'Solo se permite en desarrollo (DJANGO_DEBUG=True).')
        nombre = options['nombre']
        # Nunca la base configurada ni la que usan las pruebas automáticas.
        if (not nombre.startswith('test_') or nombre == 'test_postgres'
                or not nombre.replace('_', '').isalnum()
                or nombre == connection.settings_dict['NAME']):
            raise CommandError(
                'Use un nombre propio que empiece por test_, por ejemplo '
                f'{BASE}.')

        existe = self._existe(nombre)
        if options['eliminar']:
            if existe:
                self._sql(f'DROP DATABASE {self._citar(nombre)} WITH (FORCE)')
            self.stdout.write(self.style.SUCCESS(
                f'Base temporal {nombre} eliminada.'))
            return

        if not existe:
            self._sql(f'CREATE DATABASE {self._citar(nombre)}')
        entorno = {
            **os.environ, 'DB_NAME': nombre, 'DJANGO_DEBUG': 'True',
            'DJANGO_ALLOWED_HOSTS': 'localhost,127.0.0.1'}
        connection.close()
        self.stdout.write(f'Preparando la base temporal {nombre}…')
        self._manage(entorno, 'migrate', '--verbosity', '0')
        self._manage(entorno, 'cargar_demo', '--confirmar')
        self.stdout.write(self.style.SUCCESS(
            f'Abra http://localhost:{options["puerto"]}/ (Ctrl+C detiene). '
            'Al terminar: manage.py entorno_manual --eliminar'))
        try:
            self._manage(
                entorno, 'runserver', f'127.0.0.1:{options["puerto"]}')
        except KeyboardInterrupt:
            pass

    def _citar(self, nombre):
        return connection.ops.quote_name(nombre)

    def _existe(self, nombre):
        with connection._nodb_cursor() as cursor:
            cursor.execute(
                'SELECT 1 FROM pg_database WHERE datname = %s', [nombre])
            return cursor.fetchone() is not None

    def _sql(self, sentencia):
        with connection._nodb_cursor() as cursor:
            cursor.execute(sentencia)

    def _manage(self, entorno, *argumentos):
        proceso = subprocess.run(
            [sys.executable, '-X', 'utf8', 'manage.py', *argumentos],
            cwd=settings.BASE_DIR, env=entorno)
        if proceso.returncode:
            raise CommandError(f'Falló «{argumentos[0]}». Revise el mensaje.')
