"""Operación y auditoría se confirman o revierten juntas (CP-L-02)."""
from decimal import Decimal
from unittest import mock

from django.db import DatabaseError, IntegrityError, transaction
from django.test import SimpleTestCase, tag

from auditoria.models import Auditoria
from auditoria.servicios import ErrorAuditoria, capturar, registrar
from calificaciones.models import Calificacion, DetalleFactor

from .base import BaseAuditoria


@tag('sin_bd')
class FueraDeTransaccionTests(SimpleTestCase):
    # Sin permiso de consultas: ambas funciones deben fallar antes de leer.
    def test_registrar(self):
        with self.assertRaisesMessage(ErrorAuditoria, 'transaction.atomic'):
            registrar(usuario=None, accion='CREAR', fuente='MANUAL')

    def test_capturar(self):
        with self.assertRaisesMessage(ErrorAuditoria, 'transaction.atomic'):
            capturar(Calificacion())


def fallo_del_log():
    return mock.patch.object(
        Auditoria.objects, 'create',
        side_effect=DatabaseError('fallo simulado del log'))


class ReversionTests(BaseAuditoria):
    def sin_rastro(self):
        self.assertFalse(Calificacion.objects.exists())
        self.assertFalse(DetalleFactor.objects.exists())
        self.assertFalse(Auditoria.objects.exists())

    def test_fallo_del_log_revierte_la_creacion(self):
        with fallo_del_log():
            with self.assertRaisesMessage(DatabaseError, 'fallo simulado'):
                self.crear(self.corredora_a)
        self.sin_rastro()

    def test_fallo_del_log_revierte_la_modificacion(self):
        registro, _ = self.crear(self.corredora_a, descripcion='inicial')
        with fallo_del_log():
            with self.assertRaises(DatabaseError):
                self.modificar(registro, descripcion='no debe quedar')
        registro.refresh_from_db()
        self.assertEqual(registro.descripcion, 'inicial')
        self.assertEqual(Auditoria.objects.count(), 1)

    def test_fallo_del_log_revierte_la_eliminacion(self):
        registro, _ = self.crear(self.corredora_a)
        with fallo_del_log():
            with self.assertRaises(DatabaseError):
                self.eliminar(registro)
        registro.refresh_from_db()
        self.assertTrue(registro.activa)

    def test_rechazo_real_de_la_base_revierte_la_operacion(self):
        # Sin simular create: la base rechaza un nombre de usuario vacío.
        vacio = {'usuario': self.admin, 'usuario_nombre': '',
                 'corredora_usuario': None, 'corredora_usuario_nombre': ''}
        with mock.patch(
                'auditoria.servicios._responsable', return_value=vacio):
            with self.assertRaisesMessage(
                    IntegrityError, 'auditoria_usuario_no_vacio'):
                self.crear(self.corredora_a)
        self.sin_rastro()

    def test_capturar_la_excepcion_no_salva_la_operacion(self):
        with transaction.atomic():
            registro = self.calificacion(self.corredora_a)
            try:
                registrar(
                    usuario=None, accion='CREAR', fuente='MANUAL',
                    calificacion=registro)
            except ErrorAuditoria:
                pass
        self.sin_rastro()

    def test_fallo_posterior_de_la_operacion_revierte_el_registro(self):
        with self.assertRaisesMessage(RuntimeError, 'después'):
            with transaction.atomic():
                self.crear(self.corredora_a)
                raise RuntimeError('falla después de auditar')
        self.sin_rastro()

    def test_restriccion_diferida_revierte_ambos(self):
        with self.assertRaisesMessage(IntegrityError, 'suma de factores'):
            with transaction.atomic():
                registro, _ = self.crear(self.corredora_a)
                self.detalle(registro, 19, Decimal('0.00000001'))
                self.validar_diferidas()
        self.sin_rastro()
