"""Alta y cambio de usuarios desde NUAM (HU-08).

Solo el Administrador. Las cuentas no se borran: se desactivan. Cada cambio
queda en el mismo registro que usa /admin (D-28), sin contraseñas.
"""
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth.models import Group, User
from django.core.exceptions import PermissionDenied
from django.db import transaction

from .models import Perfil
from .permisos import puede_administrar, rol_de
from .roles import CORREDOR, ROLES


class CambioNoPermitido(Exception):
    """No se grabó nada; el mensaje explica el motivo."""


def puede_modificar(actor, usuario):
    """Una cuenta técnica (superusuario) solo la cambia otra igual."""
    return puede_administrar(actor) and (
        actor.is_superuser or not usuario.is_superuser)


def guardar_usuario(
        *, actor, usuario_id=None, username='', nombre='', apellido='',
        correo='', rol, corredora=None, activo=True, clave=''):
    """Crea (sin `usuario_id`) o modifica una cuenta, su rol y su corredora.

    `username` solo se usa al crear. `clave` vacía conserva la actual. Lanza
    `PermissionDenied` o `CambioNoPermitido`.
    """
    if rol not in ROLES:
        raise CambioNoPermitido('Seleccione un rol.')
    if rol == CORREDOR and corredora is None:
        raise CambioNoPermitido('Un usuario con rol Corredor debe tener corredora.')
    if rol != CORREDOR:
        corredora = None
    with transaction.atomic():
        # Se bloquean las dos filas, en orden, y se vuelve a comprobar el
        # permiso: así dos administradores no se quitan el acceso a la vez.
        filas = {u.pk: u for u in User.objects.select_for_update(no_key=True)
                 .filter(pk__in=[actor.pk, usuario_id or actor.pk])
                 .order_by('pk')}
        vigente = filas.get(actor.pk)
        if vigente is None or not puede_administrar(vigente):
            raise PermissionDenied('Solo el Administrador gestiona usuarios.')
        nuevo = usuario_id is None
        if nuevo:
            if not clave:
                raise CambioNoPermitido('Escriba la contraseña inicial.')
            if User.objects.filter(username__iexact=username).exists():
                raise CambioNoPermitido('Ese nombre de usuario ya existe.')
            usuario = User(username=username)
        else:
            usuario = filas.get(usuario_id)
            if usuario is None:
                raise CambioNoPermitido('El usuario no existe.')
            if not puede_modificar(vigente, usuario):
                raise PermissionDenied(
                    'Esta cuenta solo la modifica un superusuario.')
            if usuario.pk == actor.pk and (
                    not activo or rol != rol_de(usuario)):
                raise CambioNoPermitido(
                    'No puede desactivar su propia cuenta ni cambiar su rol.')

        if correo and User.objects.filter(email__iexact=correo).exclude(
                pk=usuario.pk).exists():
            raise CambioNoPermitido('Ese correo ya está en otra cuenta.')
        antes = None if nuevo else _resumen(usuario)
        usuario.first_name, usuario.last_name = nombre, apellido
        usuario.email, usuario.is_active = correo, activo
        if clave:
            usuario.set_password(clave)
        usuario.save()
        usuario.groups.remove(*Group.objects.filter(name__in=ROLES))
        usuario.groups.add(Group.objects.get(name=rol))
        perfil, _ = Perfil.objects.get_or_create(usuario=usuario)
        perfil.corredora = corredora
        perfil.save()
        usuario.perfil = perfil

        despues = _resumen(usuario)
        cambios = [
            f'{campo}: {valor}' if antes is None
            else f'{campo}: {antes[campo]} → {valor}'
            for campo, valor in despues.items()
            if antes is None or antes[campo] != valor]
        if clave and not nuevo:
            cambios.append('contraseña cambiada')
        if cambios:
            LogEntry.objects.log_actions(
                actor.pk, [usuario], ADDITION if nuevo else CHANGE,
                '; '.join(cambios), single_object=True)
    return usuario


def _resumen(usuario):
    """Lo que se anota en el registro. El correo solo indica si está."""
    perfil = Perfil.objects.select_related('corredora').filter(
        usuario=usuario).first()
    corredora = perfil.corredora if perfil else None
    return {
        'rol': ', '.join(usuario.groups.filter(name__in=ROLES)
                         .values_list('name', flat=True)) or 'sin rol',
        'corredora': str(corredora or '—'),
        'estado': 'activa' if usuario.is_active else 'desactivada',
        'correo': 'registrado' if usuario.email else 'sin correo',
        'nombre': f'{usuario.first_name} {usuario.last_name}'.strip() or '—',
    }
