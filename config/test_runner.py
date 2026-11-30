"""Ejecutor de pruebas: solo usa y borra bases temporales test_*."""
from functools import partial

from django.core.exceptions import ImproperlyConfigured
from django.db import connections
from django.test.runner import DiscoverRunner

PREFIJO_PRUEBAS = 'test_'


def _eliminar_forzado(creacion, nombre, verbosity):
    # Segunda barrera: nunca borrar una base que no sea de pruebas.
    if not nombre.startswith(PREFIJO_PRUEBAS):
        raise ValueError(f'No es una base de pruebas: {nombre}')
    with creacion._nodb_cursor() as cursor:
        cursor.execute(
            f'DROP DATABASE {creacion.connection.ops.quote_name(nombre)} '
            'WITH (FORCE)')


def exigir_base_de_pruebas(nombre, principal):
    """Guardia: las pruebas nunca crean, usan ni borran la base configurada."""
    if not nombre.startswith(PREFIJO_PRUEBAS) or nombre == principal:
        raise ImproperlyConfigured(
            f'Pruebas detenidas: «{nombre}» no es una base temporal (debe'
            f' empezar por {PREFIJO_PRUEBAS} y no ser la configurada).')


class EjecutorPooler(DiscoverRunner):
    """Elimina la base temporal aunque quede una sesión abierta."""

    def setup_databases(self, **kwargs):
        principales = {
            alias: connections[alias].settings_dict['NAME']
            for alias in connections}
        # Antes de crear nada: Django borra una base previa con ese nombre.
        for alias, principal in principales.items():
            exigir_base_de_pruebas(
                connections[alias].creation._get_test_db_name(), principal)
        configuracion = super().setup_databases(**kwargs)
        # Y antes de la primera prueba, la conexión ya apunta a la temporal.
        for conexion, _alias, _eliminar in configuracion:
            exigir_base_de_pruebas(
                conexion.settings_dict['NAME'], principales[conexion.alias])
        return configuracion

    def teardown_databases(self, old_config, **kwargs):
        for conexion, _alias, eliminar in old_config:
            if eliminar and conexion.vendor == 'postgresql':
                conexion.creation._destroy_test_db = partial(
                    _eliminar_forzado, conexion.creation)
        super().teardown_databases(old_config, **kwargs)
