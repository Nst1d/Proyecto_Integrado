import uuid
from decimal import Decimal

from django.db import models
from django.db.models import Q

from . import reglas


def normalizar_texto(valor):
    """Evita duplicados por espacios o mayúsculas (D-02)."""
    return valor.strip().upper() if valor else valor


class ModeloUUID(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class Instrumento(ModeloUUID):
    # Los catálogos de mercados e instrumentos no están definidos (D-16).
    codigo = models.CharField(max_length=50, unique=True)
    mercado = models.CharField(max_length=50)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['codigo']
        constraints = [
            models.CheckConstraint(
                condition=~Q(codigo=''), name='instrumento_codigo_no_vacio'),
            models.CheckConstraint(
                condition=~Q(mercado=''), name='instrumento_mercado_no_vacio'),
        ]

    def __str__(self):
        return self.codigo

    def clean_fields(self, exclude=None):
        self._normalizar()
        super().clean_fields(exclude=exclude)

    def save(self, *args, **kwargs):
        self._normalizar()
        super().save(*args, **kwargs)

    def _normalizar(self):
        self.codigo = normalizar_texto(self.codigo)
        self.mercado = normalizar_texto(self.mercado)


class EventoCapital(ModeloUUID):
    """Evento compartido por el registro de la Bolsa y los de corredoras.

    Cómo se identifica un mismo evento sigue en duda (D-02, D-04).
    """

    instrumento = models.ForeignKey(
        Instrumento, on_delete=models.PROTECT, related_name='eventos')
    ejercicio = models.PositiveSmallIntegerField()
    secuencia = models.PositiveIntegerField()

    class Meta:
        verbose_name = 'evento de capital'
        verbose_name_plural = 'eventos de capital'
        ordering = ['ejercicio', 'instrumento', 'secuencia']
        constraints = [
            models.UniqueConstraint(
                fields=['instrumento', 'ejercicio', 'secuencia'],
                name='evento_unico'),
            models.CheckConstraint(
                condition=Q(secuencia__gt=reglas.SECUENCIA_MAYOR_QUE),
                name='evento_secuencia_mayor_10000'),
        ]

    def __str__(self):
        return f'{self.instrumento} {self.ejercicio} #{self.secuencia}'


class Calificacion(ModeloUUID):
    class Origen(models.TextChoices):
        BOLSA = 'BOLSA', 'Bolsa'
        CORREDORA = 'CORREDORA', 'Corredora'

    class Fuente(models.TextChoices):
        MANUAL = 'MANUAL', 'Manual'
        ARCHIVO = 'ARCHIVO', 'Archivo'

    evento = models.ForeignKey(
        EventoCapital, on_delete=models.PROTECT, related_name='calificaciones')
    # Vacía cuando el registro es de la Bolsa.
    corredora = models.ForeignKey(
        'cuentas.Corredora', on_delete=models.PROTECT, null=True, blank=True,
        related_name='calificaciones')
    origen = models.CharField(max_length=10, choices=Origen)
    fuente = models.CharField(
        max_length=7, choices=Fuente, default=Fuente.MANUAL)

    # La obligatoriedad de estos campos no está definida (D-16).
    fecha_pago = models.DateField(null=True, blank=True)
    numero_dividendo = models.CharField(max_length=50, blank=True)
    valor_historico = models.DecimalField(
        max_digits=reglas.MONTO_DIGITOS, decimal_places=reglas.MONTO_DECIMALES,
        null=True, blank=True)
    descripcion = models.TextField(blank=True)

    # Eliminación lógica (C12 p.7).
    activa = models.BooleanField(default=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    modificada_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'calificación'
        verbose_name_plural = 'calificaciones'
        constraints = [
            # D-02: una calificación activa por evento y corredora; la Bolsa
            # (corredora vacía) tampoco puede repetirse.
            models.UniqueConstraint(
                fields=['evento', 'corredora'], condition=Q(activa=True),
                nulls_distinct=False, name='calificacion_activa_unica'),
            models.CheckConstraint(
                condition=(
                    Q(origen='BOLSA', corredora__isnull=True)
                    | Q(origen='CORREDORA', corredora__isnull=False)),
                name='calificacion_origen_coherente'),
            models.CheckConstraint(
                condition=Q(fuente__in=['MANUAL', 'ARCHIVO']),
                name='calificacion_fuente_valida'),
        ]

    def __str__(self):
        return f'{self.evento} ({self.get_origen_display()})'


class DetalleFactor(ModeloUUID):
    """Monto y factor de una columna (8 a 37).

    La suma de factores de las columnas 8 a 19 no puede superar 1. La base lo
    controla con un trigger diferido (migración 0002), porque un CHECK no
    abarca varias filas.
    """

    calificacion = models.ForeignKey(
        Calificacion, on_delete=models.PROTECT, related_name='detalles')
    columna = models.PositiveSmallIntegerField()
    # Vacío cuando los factores se ingresan directamente (C11 p.12).
    monto = models.DecimalField(
        max_digits=reglas.MONTO_DIGITOS, decimal_places=reglas.MONTO_DECIMALES,
        null=True, blank=True)
    factor = models.DecimalField(
        max_digits=reglas.FACTOR_DIGITOS,
        decimal_places=reglas.FACTOR_DECIMALES, default=Decimal('0'))

    class Meta:
        verbose_name = 'detalle de factor'
        verbose_name_plural = 'detalles de factor'
        ordering = ['calificacion', 'columna']
        constraints = [
            models.UniqueConstraint(
                fields=['calificacion', 'columna'], name='detalle_columna_unica'),
            models.CheckConstraint(
                condition=Q(columna__gte=reglas.PRIMERA_COLUMNA,
                            columna__lte=reglas.ULTIMA_COLUMNA),
                name='detalle_columna_8_a_37'),
            models.CheckConstraint(
                condition=Q(monto__isnull=True) | Q(monto__gte=0),
                name='detalle_monto_no_negativo'),
        ]

    def __str__(self):
        return f'{self.calificacion} columna {self.columna}'
