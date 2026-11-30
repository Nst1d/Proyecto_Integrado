from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Corredora(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class PerfilUsuario(models.Model):
    ROLES = [
        ("CORREDOR", "Corredor de Bolsa"),
        ("ADMIN", "Administrador"),
    ]
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil"
    )
    corredora = models.ForeignKey(
        Corredora, on_delete=models.PROTECT, null=True, blank=True
    )
    rol = models.CharField(max_length=20, choices=ROLES, default="CORREDOR")

    def __str__(self):
        return f"{self.usuario.username} ({self.rol})"


class CalificacionTributaria(models.Model):
    MERCADOS = [("ACN", "Acciones"), ("CFI", "CFI"), ("FM", "Fondos Mutuos")]
    ORIGENES = [("BOLSA", "Bolsa"), ("MANUAL", "Corredor (Manual)"), ("ARCHIVO", "Archivo CSV")]

    corredora = models.ForeignKey(
        Corredora, on_delete=models.PROTECT, null=True, blank=True, related_name="calificaciones"
    )
    ejercicio = models.PositiveIntegerField()
    mercado = models.CharField(max_length=10, choices=MERCADOS)
    instrumento = models.CharField(max_length=50)
    fecha_pago = models.DateField()
    secuencia = models.PositiveIntegerField(validators=[MinValueValidator(10001)])
    numero_dividendo = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    valor_historico = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    descripcion = models.CharField(max_length=200)
    origen = models.CharField(max_length=15, choices=ORIGENES, default="MANUAL")
    activo = models.BooleanField(default=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    for _i in range(8, 38):
        locals()[f"f{_i}"] = models.DecimalField(
            max_digits=12, decimal_places=8, default=Decimal("0.00000000")
        )
    del _i

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["corredora", "ejercicio", "mercado", "instrumento", "secuencia"],
                condition=models.Q(activo=True),
                name="uq_calificacion_activa_por_corredora",
            ),
            models.CheckConstraint(
                condition=models.Q(secuencia__gt=10000),
                name="chk_secuencia_mayor_10000",
            ),
        ]

    def __str__(self):
        dueno = self.corredora.codigo if self.corredora else "BOLSA"
        return f"[{dueno}] {self.ejercicio} {self.instrumento} #{self.secuencia}"


class LogAuditoria(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    corredora = models.ForeignKey(Corredora, on_delete=models.PROTECT, null=True, blank=True)
    fecha_hora = models.DateTimeField(auto_now_add=True)
    accion = models.CharField(max_length=20)
    origen = models.CharField(max_length=20, default="MANUAL")
    registro_id = models.IntegerField(null=True, blank=True)
    detalle = models.CharField(max_length=255)
    antes = models.JSONField(null=True, blank=True)
    despues = models.JSONField(null=True, blank=True)
