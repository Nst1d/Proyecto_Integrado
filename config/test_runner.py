"""Ejecutor de pruebas para bases temporales."""
from functools import partial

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


class EjecutorPooler(DiscoverRunner):
    """Elimina la base temporal aunque el pooler mantenga una sesión abierta."""

    def teardown_databases(self, old_config, **kwargs):
        for conexion, _alias, eliminar in old_config:
            if eliminar and conexion.vendor == 'postgresql':
                conexion.creation._destroy_test_db = partial(
                    _eliminar_forzado, conexion.creation)
        super().teardown_databases(old_config, **kwargs)
