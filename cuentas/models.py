import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from .roles import CORREDOR


class Corredora(models.Model):
    """Entidad de negocio a la que pertenecen usuarios y calificaciones."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nombre = models.CharField(max_length=150, unique=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ['nombre']
        constraints = [
            models.CheckConstraint(
                condition=~Q(nombre=''), name='corredora_nombre_no_vacio'),
        ]

    def __str__(self):
        return self.nombre


class Perfil(models.Model):
    """Asocia un usuario de Django con su corredora."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='perfil')
    corredora = models.ForeignKey(
        Corredora, on_delete=models.PROTECT, null=True, blank=True,
        related_name='perfiles')

    class Meta:
        verbose_name_plural = 'perfiles'

    def __str__(self):
        return str(self.usuario)

    def clean(self):
        # La regla depende de un grupo, por eso no es un CHECK de la base.
        super().clean()
        if (self.usuario_id and self.corredora_id is None
                and self.usuario.groups.filter(name=CORREDOR).exists()):
            raise ValidationError(
                {'corredora': 'Un usuario con rol Corredor debe tener corredora.'})
