"""Nadie modifica ni elimina la auditoría (CP-L-03). Base temporal.

No se prueba el rol de ejecución nuam_app: todavía no existe.
"""
from django.contrib import admin
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.core.management.color import no_style
from django.db import IntegrityError, connection, models, transaction
from django.test import RequestFactory
from django.urls import get_resolver

from auditoria.models import Auditoria, RegistroInmutable

from .base import BaseAuditoria

TABLA = 'auditoria_auditoria'
RECHAZO = 'La auditoría es de solo inserción'


class Base(BaseAuditoria):
    def setUp(self):
        self.registro, self.asiento = self.crear(self.corredora_a)
        # TRUNCATE exige que no queden controles diferidos pendientes.
        self.validar_diferidas()
        self.original = Auditoria.objects.values().get()

    def intacta(self):
        self.assertEqual(list(Auditoria.objects.values()), [self.original])


class AplicacionTests(Base):
    def rechaza_en_aplicacion(self, accion):
        with self.assertRaises(RegistroInmutable):
            accion()
        self.intacta()

    def test_modelo(self):
        asiento = Auditoria.objects.get()
        asiento.usuario_nombre = 'otro'
        for accion in (
                asiento.save,
                lambda: asiento.save(force_update=True),
                lambda: asiento.save(update_fields=['usuario_nombre']),
                asiento.delete,
                self.asiento.save):
            self.rechaza_en_aplicacion(accion)

    def test_instancia_nueva_con_id_existente_no_sobrescribe(self):
        datos = {**self.original, 'usuario_nombre': 'suplantado'}
        with self.assertRaisesMessage(IntegrityError, 'pkey'):
            with transaction.atomic():
                Auditoria(**datos).save()
        self.intacta()

    def test_consultas(self):
        asiento = Auditoria.objects.get()
        for accion in (
                lambda: Auditoria.objects.update(usuario_nombre='x'),
                lambda: Auditoria.objects.filter(pk=asiento.pk).delete(),
                lambda: Auditoria.objects.all().delete(),
                lambda: Auditoria._base_manager.update(usuario_nombre='x'),
                lambda: Auditoria.objects.bulk_update(
                    [asiento], ['usuario_nombre']),
                lambda: Auditoria.objects.bulk_create([asiento]),
                lambda: self.registro.registros_auditoria.all().delete(),
                lambda: Auditoria.objects.update_or_create(
                    pk=asiento.pk, defaults={'usuario_nombre': 'x'})):
            self.rechaza_en_aplicacion(accion)

    def test_sin_pantallas_ni_permisos_de_escritura(self):
        self.assertNotIn(Auditoria, admin.site._registry)
        self.assertEqual(
            list(Permission.objects.filter(
                content_type__app_label='auditoria')
                .values_list('codename', flat=True)),
            ['view_auditoria'])
        # Desde AUD-08 existe la consulta: solo estas dos rutas, cerradas a
        # quien no es Administrador. El 405 ante escrituras: test_consulta.
        [rutas] = [
            p for p in get_resolver().url_patterns
            if 'auditoria' in str(p.pattern)]
        self.assertEqual(
            {str(p.pattern): p.name for p in rutas.url_patterns},
            {'': 'lista', '<uuid:pk>/': 'registro'})
        pedido = RequestFactory().post('/auditoria/')
        pedido.user = self.corredor_b
        for ruta in rutas.url_patterns:
            with self.assertRaises(PermissionDenied):
                ruta.callback(pedido)


class BaseDeDatosTests(Base):
    def rechaza_en_base(self, accion):
        with self.assertRaisesMessage(IntegrityError, RECHAZO):
            with transaction.atomic():
                accion()
        self.intacta()

    def sql(self, sentencia):
        with connection.cursor() as cursor:
            cursor.execute(sentencia)

    def test_sql_directo(self):
        for sentencia in (
                f"UPDATE {TABLA} SET usuario_nombre = 'x'",
                f'DELETE FROM {TABLA}',
                f'TRUNCATE {TABLA}',
                f"UPDATE {TABLA} SET usuario_nombre = 'x' WHERE false",
                f'DELETE FROM {TABLA} WHERE false',
                f'INSERT INTO {TABLA} SELECT * FROM {TABLA} '
                "ON CONFLICT (id) DO UPDATE SET usuario_nombre = 'x'"):
            with self.subTest(sentencia=sentencia):
                self.rechaza_en_base(lambda: self.sql(sentencia))

    def test_truncate_en_cascada_desde_tablas_relacionadas(self):
        for tabla in ('calificaciones_calificacion', 'cuentas_corredora',
                      'auth_user'):
            with self.subTest(tabla=tabla):
                self.rechaza_en_base(
                    lambda: self.sql(f'TRUNCATE {tabla} CASCADE'))

    def test_orm_que_evita_el_bloqueo_de_la_aplicacion(self):
        sin_bloqueo = models.QuerySet(Auditoria)
        self.rechaza_en_base(
            lambda: sin_bloqueo.update(usuario_nombre='x'))
        self.rechaza_en_base(
            lambda: sin_bloqueo._raw_delete(sin_bloqueo.db))
        self.rechaza_en_base(
            lambda: models.Model.delete(Auditoria.objects.get()))

    def test_el_vaciado_de_django_queda_bloqueado(self):
        """Afecta a flush y a futuras TransactionTestCase (docs/08)."""
        sentencias = connection.ops.sql_flush(no_style(), [TABLA])
        self.rechaza_en_base(
            lambda: connection.ops.execute_sql_flush(sentencias))

    def test_trigger_activo_siempre(self):
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT tgname, tgenabled FROM pg_trigger '
                'WHERE tgrelid = %s::regclass AND NOT tgisinternal', [TABLA])
            self.assertEqual(
                cursor.fetchall(), [('auditoria_solo_insercion', 'A')])

    def test_limite_conocido_la_aplicacion_es_duena_de_la_tabla(self):
        """El dueño puede desactivar el trigger. Pendiente: rol nuam_app.

        Cuando exista ese rol, esta prueba debe invertirse.
        """
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT tableowner = current_user FROM pg_tables '
                'WHERE tablename = %s', [TABLA])
            self.assertTrue(cursor.fetchone()[0])


class RestriccionesTests(Base):
    """La base rechaza registros incoherentes insertados sin registrar()."""

    def test_checks(self):
        casos = (
            ('auditoria_accion_valida', {'accion': 'OTRA'}),
            ('auditoria_usuario_no_vacio', {'usuario_nombre': ''}),
            ('auditoria_fuente_y_referencia', {'fuente': 'ARCHIVO'}),
            ('auditoria_fuente_y_referencia',
             {'referencia_archivo': 'a.csv'}),
            ('auditoria_datos_segun_accion', {'calificacion_id': None}),
            ('auditoria_datos_segun_accion', {'accion': 'MODIFICAR'}),
            ('auditoria_datos_segun_accion', {'valores_nuevos': None}),
        )
        for restriccion, cambios in casos:
            datos = {**self.original, **cambios}
            del datos['id'], datos['fecha_hora']
            with self.subTest(cambios=cambios):
                with self.assertRaisesMessage(IntegrityError, restriccion):
                    with transaction.atomic():
                        Auditoria(**datos).save()
        self.intacta()
