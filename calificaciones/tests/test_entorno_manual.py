"""Protecciones del comando de pruebas manuales. Sin base de datos."""
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import SimpleTestCase, override_settings, tag


@tag('sin_bd')
class ProteccionTests(SimpleTestCase):
    @override_settings(DEBUG=True)
    def test_solo_bases_temporales_propias(self):
        for nombre in ('postgres', 'nuam', 'test_postgres', 'test_a-b',
                       'test_x"; DROP DATABASE postgres; --',
                       connection.settings_dict['NAME']):
            for eliminar in (False, True):
                with self.subTest(nombre=nombre, eliminar=eliminar):
                    with self.assertRaisesMessage(
                            CommandError, 'empiece por test_'):
                        call_command(
                            'entorno_manual', nombre=nombre,
                            eliminar=eliminar)

    @override_settings(DEBUG=False)
    def test_solo_en_desarrollo(self):
        with self.assertRaisesMessage(CommandError, 'desarrollo'):
            call_command('entorno_manual')
