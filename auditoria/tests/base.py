"""Datos ficticios y operaciones de prueba para la auditoría.

Las operaciones de negocio reales todavía no existen: las pruebas las simulan
con el ORM dentro de transaction.atomic().
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import transaction

from auditoria.models import Auditoria
from auditoria.servicios import capturar, registrar
from calificaciones.tests.test_restricciones import BaseDatos
from cuentas.models import Perfil

CLAVE = 'clave-ficticia-SECRETA-123'


class BaseAuditoria(BaseDatos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.admin = cls.usuario('admin_prueba')
        cls.corredor_b = cls.usuario('corredor_b_prueba', cls.corredora_b)

    @classmethod
    def usuario(cls, nombre, corredora=None):
        usuario = User.objects.create_user(
            username=nombre, password=CLAVE,
            email=f'{nombre}@ejemplo.invalid')
        Perfil.objects.create(usuario=usuario, corredora=corredora)
        return usuario

    def crear(self, corredora=None, usuario=None, **campos):
        """Operación de prueba: crea con dos detalles y la audita."""
        with transaction.atomic():
            registro = self.calificacion(corredora, **campos)
            self.detalle(registro, 8, '0.60000000', monto=Decimal('60'))
            self.detalle(registro, 9, '0.40000000', monto=Decimal('40'))
            asiento = registrar(
                usuario=usuario or self.admin,
                accion=Auditoria.Accion.CREAR,
                fuente=registro.fuente,
                referencia_archivo=(
                    'carga.csv' if registro.fuente == 'ARCHIVO' else ''),
                calificacion=registro)
        return registro, asiento

    def modificar(self, registro, **cambios):
        with transaction.atomic():
            antes = capturar(registro)
            for campo, valor in cambios.items():
                setattr(registro, campo, valor)
            registro.save()
            return registrar(
                usuario=self.admin, accion=Auditoria.Accion.MODIFICAR,
                fuente='MANUAL', calificacion=registro, anterior=antes)

    def eliminar(self, registro):
        with transaction.atomic():
            antes = capturar(registro)
            registro.activa = False
            registro.save()
            return registrar(
                usuario=self.admin, accion=Auditoria.Accion.ELIMINAR,
                fuente='MANUAL', calificacion=registro, anterior=antes)
