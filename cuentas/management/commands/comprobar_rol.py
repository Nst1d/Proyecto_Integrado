"""Comprueba el rol nuam_app antes de usarlo en la aplicación (docs/12).

Pide su contraseña, se conecta con él y compara sus permisos. Solo lee: no
guarda la contraseña ni cambia la configuración.
"""
from getpass import getpass

import psycopg
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from cuentas.permisos_bd import diferencias

ROL = 'nuam_app'


def usuario_de_conexion(configurado):
    """Algunos servidores exigen un sufijo en el usuario."""
    _, punto, referencia = configurado.partition('.')
    return f'{ROL}{punto}{referencia}'


class Command(BaseCommand):
    help = 'Verifica la conexión y los permisos del rol nuam_app.'

    def handle(self, *args, **opciones):
        bd = settings.DATABASES['default']
        clave = getpass(f'Contraseña de {ROL} (no se muestra): ')
        if not clave:
            raise CommandError('Sin contraseña no se comprueba nada.')
        try:
            conexion = psycopg.connect(
                host=bd['HOST'], port=bd['PORT'], dbname=bd['NAME'],
                user=usuario_de_conexion(bd['USER']), password=clave,
                sslmode=bd['OPTIONS']['sslmode'], connect_timeout=10)
        except psycopg.OperationalError:
            # El mensaje original nombra el servidor y el usuario.
            raise CommandError(
                'No se pudo conectar. Revise que el rol tenga LOGIN y la'
                ' contraseña.')
        with conexion, conexion.cursor() as cursor:
            cursor.execute('set transaction read only')
            cursor.execute('select current_user')
            if cursor.fetchone()[0] != ROL:
                raise CommandError(f'La sesión no es de {ROL}.')
            tablas, problemas = diferencias(cursor, ROL)
        if problemas:
            raise CommandError('\n'.join(problemas))
        self.stdout.write(self.style.SUCCESS(
            f'{ROL} conecta y sus permisos coinciden en {tablas} tablas.'))
