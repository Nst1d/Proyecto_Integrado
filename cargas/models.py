"""Carga masiva: el archivo original y el resultado de cada fila.

No altera las tablas existentes: la auditoría se enlaza con la carga por su
referencia («carga <id>»). Solo `cargas/servicios.py` escribe estos modelos.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from .lectura import FACTORES, MONTOS


class CargaCSV(models.Model):
    class Tipo(models.TextChoices):
        MONTOS = MONTOS, 'Montos'
        FACTORES = FACTORES, 'Factores'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente de confirmar'
        GRABADA = 'GRABADA', 'Grabada'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    corredora = models.ForeignKey(
        'cuentas.Corredora', on_delete=models.PROTECT, related_name='+')
    tipo = models.CharField(max_length=8, choices=Tipo)
    nombre = models.CharField(max_length=100)
    tamano = models.PositiveIntegerField('tamaño')
    sha256 = models.CharField(max_length=64)
    contenido = models.BinaryField()
    creada_en = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(
        max_length=9, choices=Estado, default=Estado.PENDIENTE)
    grabada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'carga CSV'
        verbose_name_plural = 'cargas CSV'
        ordering = ['-creada_en', '-id']
        default_permissions = ()
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(estado='PENDIENTE', grabada_en__isnull=True)
                    | Q(estado='GRABADA', grabada_en__isnull=False)),
                name='carga_estado_coherente'),
            models.CheckConstraint(
                condition=Q(tipo__in=[MONTOS, FACTORES]),
                name='carga_tipo_valido'),
        ]

    @property
    def referencia(self):
        """Texto que une la carga con sus registros de auditoría."""
        return f'carga {self.pk}'

    def __str__(self):
        return f'{self.nombre} ({self.get_estado_display()})'


class FilaCarga(models.Model):
    class Accion(models.TextChoices):
        CREAR = 'CREAR', 'Crear'
        ACTUALIZAR = 'ACTUALIZAR', 'Actualizar'
        SIN_CAMBIOS = 'SIN_CAMBIOS', 'Sin cambios'
        ERROR = 'ERROR', 'Con error'

    carga = models.ForeignKey(
        CargaCSV, on_delete=models.PROTECT, related_name='filas')
    numero = models.PositiveIntegerField()
    accion = models.CharField(max_length=11, choices=Accion)
    errores = models.JSONField(default=list)
    # Valores ya interpretados por el servidor; los decimales, como texto.
    datos = models.JSONField(default=dict)
    # Estado de la calificación que se mostró en la vista previa.
    version = models.CharField(max_length=64, blank=True)
    calificacion = models.ForeignKey(
        'calificaciones.Calificacion', on_delete=models.PROTECT, null=True,
        blank=True, related_name='+')

    class Meta:
        verbose_name = 'fila de carga'
        verbose_name_plural = 'filas de carga'
        ordering = ['carga', 'numero']
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=['carga', 'numero'], name='fila_unica_por_carga'),
        ]

    @property
    def resultado(self):
        """«Crear» en la vista previa; «Creada» cuando la carga ya se grabó."""
        if self.carga.estado == CargaCSV.Estado.PENDIENTE:
            return self.get_accion_display()
        hechas = {self.Accion.CREAR: 'Creada',
                  self.Accion.ACTUALIZAR: 'Actualizada',
                  self.Accion.ERROR: 'No grabada: con error'}
        return hechas.get(self.accion, self.get_accion_display())

    def __str__(self):
        return f'Fila {self.numero}'
