"""Guardia que impide ejecutar pruebas sobre la base principal. Sin base."""
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.test import SimpleTestCase, tag
from django.test.runner import DiscoverRunner

from config.test_runner import EjecutorPooler, exigir_base_de_pruebas


@tag('sin_bd')
class GuardiaTests(SimpleTestCase):
    def test_solo_admite_bases_temporales(self):
        exigir_base_de_pruebas('test_postgres', 'postgres')
        for nombre, principal in (
                ('postgres', 'postgres'), ('nuam', 'postgres'),
                ('test_nuam', 'test_nuam'), ('', 'postgres')):
            with self.subTest(nombre=nombre):
                with self.assertRaises(ImproperlyConfigured):
                    exigir_base_de_pruebas(nombre, principal)

    def test_se_detiene_antes_de_crear_la_base(self):
        with mock.patch.object(
                connection.creation, '_get_test_db_name',
                return_value='postgres'), mock.patch.object(
                DiscoverRunner, 'setup_databases') as crear:
            with self.assertRaises(ImproperlyConfigured):
                EjecutorPooler().setup_databases()
        crear.assert_not_called()
