from django.db import models
from django.core.validators import MinValueValidator

class Corredora(models.Model):
    nombre=models.CharField(max_length=150,unique=True)
    activa=models.BooleanField(default=True)
    def __str__(self): return self.nombre

class Instrumento(models.Model):
    class Mercado(models.TextChoices):
        ACCIONES='ACN','Acciones'
        CFI='CFI','Cuotas de fondos de inversión'
        FM='FM','Fondos mutuos'
    codigo=models.CharField(max_length=40,unique=True)
    mercado=models.CharField(max_length=3,choices=Mercado.choices)
    activo=models.BooleanField(default=True)
    def __str__(self): return self.codigo

class EventoCapital(models.Model):
    instrumento=models.ForeignKey(Instrumento,on_delete=models.PROTECT,related_name='eventos')
    secuencia=models.PositiveIntegerField(unique=True)
    fecha_pago=models.DateField()
    ejercicio=models.PositiveIntegerField()
    numero_dividendo=models.CharField(max_length=40)
    descripcion=models.TextField(blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=models.Q(secuencia__gte=10001),name='secuencia_min_10001')]
        indexes=[models.Index(fields=['fecha_pago','ejercicio'])]
    def __str__(self): return str(self.secuencia)

class Calificacion(models.Model):
    class Origen(models.TextChoices):
        BOLSA='BOLSA','Bolsa (antecedente original)'
        AJUSTE='AJUSTE','Ajuste autorizado'
    corredor=models.ForeignKey(Corredora,on_delete=models.PROTECT,related_name='calificaciones')
    evento=models.ForeignKey(EventoCapital,on_delete=models.PROTECT,related_name='calificaciones')
    origen=models.CharField(max_length=6,choices=Origen.choices)
    estado=models.CharField(max_length=20,default='BORRADOR')
    creada_en=models.DateTimeField(auto_now_add=True)
    modificada_en=models.DateTimeField(auto_now=True)
    class Meta:
        indexes=[models.Index(fields=['corredor','evento']),models.Index(fields=['estado'])]

class DetalleFactor(models.Model):
    calificacion=models.ForeignKey(Calificacion,on_delete=models.CASCADE,related_name='detalles')
    columna=models.PositiveSmallIntegerField()
    monto=models.DecimalField(max_digits=20,decimal_places=2,validators=[MinValueValidator(0)])
    factor=models.DecimalField(max_digits=12,decimal_places=8,validators=[MinValueValidator(0)])
    class Meta:
        constraints=[
            models.UniqueConstraint(fields=['calificacion','columna'],name='unico_detalle_columna'),
            models.CheckConstraint(condition=models.Q(columna__gte=8,columna__lte=37),name='columna_8_37'),
        ]

class Auditoria(models.Model):
    # El usuario del sistema es una única cuenta administradora.
    administrador=models.ForeignKey('auth.User',on_delete=models.PROTECT)
    calificacion=models.ForeignKey(Calificacion,on_delete=models.SET_NULL,null=True,blank=True)
    accion=models.CharField(max_length=60)
    fecha_hora=models.DateTimeField(auto_now_add=True)
    detalle_cambio=models.JSONField(default=dict,blank=True)
    class Meta:
        indexes=[models.Index(fields=['fecha_hora','accion'])]
