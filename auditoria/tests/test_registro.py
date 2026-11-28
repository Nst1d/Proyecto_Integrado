"""Contenido de los registros. Referencias: SEC-38, DB-13, CP-L-01 y 04.

Requieren PostgreSQL (base temporal). Datos ficticios.
"""
import json
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import AnonymousUser, User
from django.db import connection, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from auditoria.models import Auditoria
from auditoria.servicios import (
    CAMPOS_CALIFICACION, CAMPOS_DETALLE, ErrorAuditoria, capturar, registrar)
from calificaciones.models import Calificacion

from .base import CLAVE, BaseAuditoria


def hojas(valor):
    if isinstance(valor, dict):
        for contenido in valor.values():
            yield from hojas(contenido)
    else:
        yield valor


class CreacionTests(BaseAuditoria):
    def test_todos_los_campos(self):
        registro, asiento = self.crear(self.corredora_a, self.corredor_b)
        asiento = Auditoria.objects.get(pk=asiento.pk)
        self.assertEqual(asiento.id.version, 4)
        self.assertEqual(asiento.usuario, self.corredor_b)
        self.assertEqual(asiento.usuario_nombre, 'corredor_b_prueba')
        self.assertEqual(asiento.accion, 'CREAR')
        self.assertEqual(asiento.calificacion_id, registro.pk)
        self.assertEqual(asiento.fuente, 'MANUAL')
        self.assertEqual(asiento.referencia_archivo, '')
        self.assertIsNone(asiento.valores_anteriores)
        self.assertEqual(
            set(asiento.valores_nuevos), set(CAMPOS_CALIFICACION))

    def test_distingue_corredora_del_usuario_y_de_la_calificacion(self):
        _, asiento = self.crear(self.corredora_a, self.corredor_b)
        self.assertEqual(asiento.corredora_usuario, self.corredora_b)
        self.assertEqual(asiento.corredora_usuario_nombre, 'Corredora B')
        self.assertEqual(asiento.corredora_afectada, self.corredora_a)
        self.assertEqual(asiento.corredora_afectada_nombre, 'Corredora A')

    def test_bolsa_y_administrador_sin_corredora(self):
        _, asiento = self.crear()
        self.assertIsNone(asiento.corredora_usuario)
        self.assertEqual(asiento.corredora_usuario_nombre, '')
        self.assertIsNone(asiento.corredora_afectada)
        self.assertEqual(asiento.corredora_afectada_nombre, '')
        self.assertIsNone(asiento.valores_nuevos['corredora_id'])

    def test_usuario_sin_perfil(self):
        tecnico = User.objects.create_user(username='sin_perfil_prueba')
        _, asiento = self.crear(usuario=tecnico)
        self.assertIsNone(asiento.corredora_usuario)

    def test_fecha_con_zona_horaria_puesta_por_la_base(self):
        _, asiento = self.crear()
        asiento.refresh_from_db()
        self.assertTrue(timezone.is_aware(asiento.fecha_hora))
        self.assertLess(
            abs(timezone.now() - asiento.fecha_hora), timedelta(minutes=10))
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT data_type FROM information_schema.columns '
                'WHERE table_name = %s AND column_name = %s',
                ['auditoria_auditoria', 'fecha_hora'])
            self.assertEqual(
                cursor.fetchone()[0], 'timestamp with time zone')

    def test_valores_tributarios_como_texto_decimal(self):
        with transaction.atomic():
            registro = self.calificacion(
                self.corredora_a, fecha_pago=date(2025, 5, 15),
                valor_historico=Decimal('9999999999999999.99999999'))
            self.detalle(
                registro, 9, '0.17400052', monto=Decimal('64161878'))
            self.detalle(registro, 10, '0.00000001')
            asiento = registrar(
                usuario=self.admin, accion='CREAR', fuente='MANUAL',
                calificacion=registro)
        asiento.refresh_from_db()
        valores = asiento.valores_nuevos
        self.assertEqual(
            valores['valor_historico'], '9999999999999999.99999999')
        self.assertEqual(valores['fecha_pago'], '2025-05-15')
        self.assertEqual(valores['detalles'], {
            '9': {'monto': '64161878.00000000', 'factor': '0.17400052'},
            '10': {'monto': None, 'factor': '0.00000001'}})
        for valor in hojas(valores):
            self.assertNotIsInstance(valor, float)

    def test_valores_se_leen_de_la_base_no_del_objeto_en_memoria(self):
        with transaction.atomic():
            registro = self.calificacion(self.corredora_a, descripcion='real')
            registro.descripcion = 'sin grabar'
            asiento = registrar(
                usuario=self.admin, accion='CREAR', fuente='MANUAL',
                calificacion=registro)
        self.assertEqual(asiento.valores_nuevos['descripcion'], 'real')


class ModificacionYEliminacionTests(BaseAuditoria):
    def test_conserva_antes_y_despues(self):
        registro, _ = self.crear(self.corredora_a, descripcion='inicial')
        with transaction.atomic():
            antes = capturar(registro)
            registro.descripcion = 'corregida'
            registro.save()
            detalle = registro.detalles.get(columna=9)
            detalle.monto = Decimal('30')
            detalle.factor = Decimal('0.3')
            detalle.save()
            asiento = registrar(
                usuario=self.admin, accion='MODIFICAR', fuente='MANUAL',
                calificacion=registro, anterior=antes)
        asiento.refresh_from_db()
        anterior, nuevo = asiento.valores_anteriores, asiento.valores_nuevos
        self.assertEqual(
            (anterior['descripcion'], nuevo['descripcion']),
            ('inicial', 'corregida'))
        self.assertEqual(
            anterior['detalles']['9'],
            {'monto': '40.00000000', 'factor': '0.40000000'})
        self.assertEqual(
            nuevo['detalles']['9'],
            {'monto': '30.00000000', 'factor': '0.30000000'})

    def test_cada_operacion_agrega_un_registro(self):
        registro, primero = self.crear(self.corredora_a)
        self.modificar(registro, descripcion='segunda')
        self.eliminar(registro)
        self.assertEqual(
            sorted(registro.registros_auditoria.values_list(
                'accion', flat=True)),
            ['CREAR', 'ELIMINAR', 'MODIFICAR'])
        primero.refresh_from_db()
        self.assertEqual(primero.valores_nuevos['descripcion'], '')

    def test_eliminacion_logica(self):
        registro, _ = self.crear(self.corredora_a)
        asiento = self.eliminar(registro)
        self.assertTrue(asiento.valores_anteriores['activa'])
        self.assertFalse(asiento.valores_nuevos['activa'])
        self.assertTrue(Calificacion.objects.filter(pk=registro.pk).exists())

    def test_carga_y_calificaciones_enlazadas_por_referencia(self):
        referencia = 'factores_2025.csv (sha256:0a1b2c)'
        with transaction.atomic():
            carga = registrar(
                usuario=self.admin, accion='CARGAR', fuente='ARCHIVO',
                referencia_archivo=referencia)
            registro = self.calificacion(self.corredora_a, fuente='ARCHIVO')
            registrar(
                usuario=self.admin, accion='CREAR', fuente='ARCHIVO',
                referencia_archivo=referencia, calificacion=registro)
        self.assertIsNone(carga.calificacion)
        self.assertIsNone(carga.valores_nuevos)
        self.assertEqual(
            Auditoria.objects.filter(referencia_archivo=referencia).count(),
            2)


class HistoriaTests(BaseAuditoria):
    def test_renombrar_y_desactivar_no_altera_la_identificacion(self):
        registro, asiento = self.crear(self.corredora_a, self.corredor_b)
        self.corredor_b.username = 'otro_nombre'
        self.corredor_b.is_active = False
        self.corredor_b.save()
        for corredora in (self.corredora_a, self.corredora_b):
            corredora.nombre += ' renombrada'
            corredora.activa = False
            corredora.save()
        self.corredor_b.perfil.corredora = self.corredora_a
        self.corredor_b.perfil.save()
        self.instrumento.codigo = 'INSTR-99'
        self.instrumento.save()

        asiento = Auditoria.objects.get(pk=asiento.pk)
        self.assertEqual(asiento.usuario_nombre, 'corredor_b_prueba')
        self.assertEqual(asiento.usuario_id, self.corredor_b.pk)
        self.assertEqual(asiento.corredora_usuario_id, self.corredora_b.pk)
        self.assertEqual(asiento.corredora_usuario_nombre, 'Corredora B')
        self.assertEqual(asiento.corredora_afectada_nombre, 'Corredora A')
        self.assertEqual(asiento.valores_nuevos['corredora'], 'Corredora A')
        self.assertEqual(asiento.valores_nuevos['instrumento'], 'INSTR-01')

    def test_no_se_puede_borrar_lo_que_la_auditoria_identifica(self):
        autor = self.usuario('autor_prueba', self.corredora_b)
        autor.perfil.delete()
        registro, _ = self.crear(self.corredora_a, autor)
        registro.detalles.all().delete()
        for objeto in (autor, registro, self.corredora_a):
            with self.subTest(objeto=type(objeto).__name__):
                with self.assertRaises(ProtectedError) as contexto:
                    with transaction.atomic():
                        objeto.delete()
                self.assertTrue(any(
                    isinstance(o, Auditoria)
                    for o in contexto.exception.protected_objects))


class InformacionSensibleTests(BaseAuditoria):
    def test_solo_campos_autorizados(self):
        registro, _ = self.crear(self.corredora_a)
        asiento = self.modificar(registro, descripcion='cambio')
        for valores in (asiento.valores_anteriores, asiento.valores_nuevos):
            self.assertEqual(set(valores), set(CAMPOS_CALIFICACION))
            for detalle in valores['detalles'].values():
                self.assertEqual(set(detalle), set(CAMPOS_DETALLE))

    def test_sin_contrasenas_correos_ni_sesiones(self):
        self.client.login(username='admin_prueba', password=CLAVE)
        sesion = self.client.session.session_key
        self.admin.refresh_from_db()
        registro, _ = self.crear(self.corredora_a)
        self.modificar(registro, descripcion='cambio')
        filas = json.dumps(
            list(Auditoria.objects.values()), default=str)
        for secreto in (CLAVE, self.admin.password, self.admin.email, sesion):
            self.assertTrue(secreto)
            self.assertNotIn(secreto, filas)
        for palabra in ('password', 'token', 'csrf', 'sessionid', 'pbkdf2'):
            self.assertNotIn(palabra, filas.lower())

    def test_anterior_con_campos_ajenos_se_rechaza(self):
        registro, _ = self.crear(self.corredora_a)
        for alterar in (
                lambda v: v.update(password='x'),
                lambda v: v['detalles']['8'].update(token='x')):
            with transaction.atomic():
                antes = capturar(registro)
                alterar(antes.valores)
                with self.assertRaisesMessage(ErrorAuditoria, 'ajenos'):
                    registrar(
                        usuario=self.admin, accion='MODIFICAR',
                        fuente='MANUAL', calificacion=registro,
                        anterior=antes)
        self.assertEqual(Auditoria.objects.count(), 1)

    def test_referencia_no_admite_direcciones_ni_parametros(self):
        for referencia in (
                'https://x.invalid/a.csv', 'a.csv?token=abc', 'C:\\ruta\\a',
                '/tmp/a.csv', 'a.csv\nclave', ' a.csv', 'a' * 256, '', None):
            with self.subTest(referencia=referencia):
                with self.assertRaisesMessage(ErrorAuditoria, 'referencia'):
                    with transaction.atomic():
                        registrar(
                            usuario=self.admin, accion='CARGAR',
                            fuente='ARCHIVO', referencia_archivo=referencia)
        self.assertFalse(Auditoria.objects.exists())


class DatosInvalidosTests(BaseAuditoria):
    def setUp(self):
        self.registro, _ = self.crear(self.corredora_a)

    def rechaza_registro(self, mensaje, **datos):
        datos = {
            'usuario': self.admin, 'accion': 'MODIFICAR', 'fuente': 'MANUAL',
            'calificacion': self.registro, **datos}
        with self.assertRaisesMessage(ErrorAuditoria, mensaje):
            with transaction.atomic():
                registrar(**datos)
        self.assertEqual(Auditoria.objects.count(), 1)

    def test_accion_y_fuente(self):
        self.rechaza_registro('Acción', accion='CONSULTAR')
        self.rechaza_registro('Fuente', fuente='SISTEMA')
        self.rechaza_registro(
            'no lleva referencia', accion='CREAR',
            referencia_archivo='a.csv')

    def test_usuario(self):
        for usuario in (None, AnonymousUser(), User(username='sin_grabar'),
                        User(pk=10 ** 8, username='inexistente')):
            with self.subTest(usuario=str(usuario)):
                self.rechaza_registro(
                    'usuario', accion='CREAR', usuario=usuario)

    def test_calificacion_obligatoria_y_existente(self):
        self.rechaza_registro(
            'Falta la calificación', accion='CREAR', calificacion=None)
        self.rechaza_registro(
            'no existe', accion='CREAR',
            calificacion=Calificacion(evento=self.evento, origen='BOLSA'))

    def test_valores_anteriores(self):
        self.rechaza_registro('capturar()')
        self.rechaza_registro('capturar()', anterior={'activa': True})
        with transaction.atomic():
            antes = capturar(self.registro)
        self.rechaza_registro(
            'no hay valores anteriores', accion='CREAR', anterior=antes)
        self.rechaza_registro(
            'otra transacción',
            anterior=replace(antes, transaccion=antes.transaccion - 1))
        with transaction.atomic():
            otro = self.calificacion(self.corredora_b)
            ajeno = capturar(otro)
            with self.assertRaisesMessage(ErrorAuditoria, 'otro registro'):
                with transaction.atomic():
                    registrar(
                        usuario=self.admin, accion='MODIFICAR',
                        fuente='MANUAL', calificacion=self.registro,
                        anterior=ajeno)
        self.assertEqual(Auditoria.objects.count(), 1)

    def test_eliminar_sin_desactivar(self):
        with transaction.atomic():
            antes = capturar(self.registro)
        self.rechaza_registro('inactiva', accion='ELIMINAR', anterior=antes)

    def test_carga_mal_formada(self):
        self.rechaza_registro(
            'no lleva calificación', accion='CARGAR', fuente='ARCHIVO',
            referencia_archivo='a.csv')
        self.rechaza_registro(
            'fuente archivo', accion='CARGAR', fuente='MANUAL',
            calificacion=None)
