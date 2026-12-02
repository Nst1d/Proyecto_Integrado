"""Lista las cuentas y señala las que conviene revisar. Solo lee.

    manage.py revisar_cuentas

No muestra contraseñas, hashes ni correos.
"""
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from cuentas.permisos import corredora_de, rol_de
from cuentas.roles import CORREDOR

PREFIJO_DEMO = 'demo_'


def avisos(usuario):
    """Motivos para revisar una cuenta activa."""
    if not usuario.is_active:
        return []
    rol = rol_de(usuario)
    motivos = []
    if usuario.username.startswith(PREFIJO_DEMO):
        motivos.append('cuenta de demostración activa')
    if usuario.is_superuser:
        motivos.append('superusuario')
    elif rol is None:
        motivos.append(
            'entra a /admin sin rol' if usuario.is_staff else 'sin rol')
    if rol == CORREDOR and corredora_de(usuario) is None:
        motivos.append('corredor sin corredora')
    if len(usuario.groups.all()) > 1:
        motivos.append('más de un rol')
    return motivos


class Command(BaseCommand):
    help = 'Revisa roles y privilegios de las cuentas (solo lectura).'

    def handle(self, *args, **options):
        usuarios = User.objects.order_by('username').prefetch_related(
            'groups').select_related('perfil__corredora')
        for usuario in usuarios:
            ultimo = (f'{usuario.last_login:%d-%m-%Y}'
                      if usuario.last_login else 'nunca')
            self.stdout.write(
                f'{usuario.username} | '
                f'{"activa" if usuario.is_active else "desactivada"} | '
                f'{rol_de(usuario) or "-"} | '
                f'staff={"sí" if usuario.is_staff else "no"} | '
                f'{corredora_de(usuario) or "-"} | último ingreso: {ultimo}')
            for motivo in avisos(usuario):
                self.stdout.write(self.style.WARNING(f'    ! {motivo}'))
