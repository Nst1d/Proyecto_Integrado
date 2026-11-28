"""Registro de auditoría de negocio: solo inserción (C12 p.8).

Los registros técnicos de seguridad (por ejemplo, intentos de acceso
fallidos) no pertenecen a esta tabla.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Now

from calificaciones.models import Calificacion

MENSAJE_INMUTABLE = 'La auditoría es de solo inserción.'


class RegistroInmutable(Exception):
    """Se intentó modificar o eliminar un registro de auditoría."""


class AuditoriaQuerySet(models.QuerySet):
    """Bloquea en la aplicación lo que la base también rechaza."""

    def update(self, **kwargs):
        raise RegistroInmutable(MENSAJE_INMUTABLE)

    def delete(self):
        raise RegistroInmutable(MENSAJE_INMUTABLE)

    def bulk_update(self, *args, **kwargs):
        raise RegistroInmutable(MENSAJE_INMUTABLE)

    def bulk_create(self, *args, **kwargs):
        # Los registros se crean de a uno, con registrar().
        raise RegistroInmutable('Use registrar() para crear auditoría.')


class Auditoria(models.Model):
    """Un registro por operación. Se crea solo con servicios.registrar().

    Los nombres de usuario y corredora se copian para conservar la
    identificación aunque después cambien o se desactiven.
    """

    class Accion(models.TextChoices):
        CREAR = 'CREAR', 'Crear'
        MODIFICAR = 'MODIFICAR', 'Modificar'
        ELIMINAR = 'ELIMINAR', 'Eliminar'
        CARGAR = 'CARGAR', 'Cargar'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Reloj del servidor de base de datos, con zona horaria.
    fecha_hora = models.DateTimeField(db_default=Now(), editable=False)

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    usuario_nombre = models.CharField(max_length=150)
    corredora_usuario = models.ForeignKey(
        'cuentas.Corredora', on_delete=models.PROTECT, null=True, blank=True,
        related_name='+')
    corredora_usuario_nombre = models.CharField(max_length=150, blank=True)

    accion = models.CharField(max_length=9, choices=Accion)
    # Vacía solo en el registro general de una carga.
    calificacion = models.ForeignKey(
        'calificaciones.Calificacion', on_delete=models.PROTECT, null=True,
        blank=True, related_name='registros_auditoria')
    # D-19 (provisional): corredora de la calificación; vacía si es de Bolsa.
    corredora_afectada = models.ForeignKey(
        'cuentas.Corredora', on_delete=models.PROTECT, null=True, blank=True,
        related_name='+')
    corredora_afectada_nombre = models.CharField(max_length=150, blank=True)

    valores_anteriores = models.JSONField(null=True, blank=True)
    valores_nuevos = models.JSONField(null=True, blank=True)

    fuente = models.CharField(max_length=7, choices=Calificacion.Fuente)
    # Texto mientras no exista el modelo de cargas.
    referencia_archivo = models.CharField(max_length=255, blank=True)

    objects = AuditoriaQuerySet.as_manager()

    class Meta:
        verbose_name = 'registro de auditoría'
        verbose_name_plural = 'registros de auditoría'
        ordering = ['-fecha_hora', '-id']
        base_manager_name = 'objects'
        default_permissions = ('view',)
        indexes = [
            models.Index(fields=['fecha_hora'], name='auditoria_fecha_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(usuario_nombre=''),
                name='auditoria_usuario_no_vacio'),
            models.CheckConstraint(
                condition=Q(accion__in=[
                    'CREAR', 'MODIFICAR', 'ELIMINAR', 'CARGAR']),
                name='auditoria_accion_valida'),
            models.CheckConstraint(
                condition=(
                    Q(fuente='MANUAL', referencia_archivo='')
                    | (Q(fuente='ARCHIVO') & ~Q(referencia_archivo=''))),
                name='auditoria_fuente_y_referencia'),
            models.CheckConstraint(
                condition=(
                    Q(accion='CREAR', calificacion__isnull=False,
                      valores_anteriores__isnull=True,
                      valores_nuevos__isnull=False)
                    | Q(accion__in=['MODIFICAR', 'ELIMINAR'],
                        calificacion__isnull=False,
                        valores_anteriores__isnull=False,
                        valores_nuevos__isnull=False)
                    | Q(accion='CARGAR', fuente='ARCHIVO',
                        calificacion__isnull=True,
                        corredora_afectada__isnull=True,
                        valores_anteriores__isnull=True,
                        valores_nuevos__isnull=True)),
                name='auditoria_datos_segun_accion'),
        ]

    def __str__(self):
        return f'{self.get_accion_display()} por {self.usuario_nombre}'

    def save(self, *args, **kwargs):
        if (not self._state.adding or args or kwargs.get('force_update')
                or kwargs.get('update_fields') is not None):
            raise RegistroInmutable(MENSAJE_INMUTABLE)
        # Siempre INSERT: nunca sobrescribe un registro con el mismo ID.
        kwargs['force_insert'] = True
        super().save(**kwargs)

    def delete(self, *args, **kwargs):
        raise RegistroInmutable(MENSAJE_INMUTABLE)
