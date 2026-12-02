"""Pantallas de usuarios (HU-08). Solo Administrador."""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.debug import (
    sensitive_post_parameters, sensitive_variables)
from django.views.decorators.http import require_http_methods, require_safe

from .formularios import UsuarioForm
from .permisos import corredora_de, requiere_administrador, rol_de
from .servicios import CambioNoPermitido, guardar_usuario, puede_modificar

POR_PAGINA = 25


@requiere_administrador
@require_safe
def lista(request):
    usuarios = (User.objects.order_by('username')
                .prefetch_related('groups').select_related('perfil__corredora'))
    pagina = Paginator(usuarios, POR_PAGINA).get_page(
        request.GET.get('pagina'))
    filas = [{
        'usuario': u, 'rol': rol_de(u) or ', '.join(
            g.name for g in u.groups.all()),
        'corredora': corredora_de(u),
        'modificable': puede_modificar(request.user, u),
    } for u in pagina.object_list]
    return render(request, 'cuentas/usuarios/lista.html', {
        'pagina': pagina, 'filas': filas})


@sensitive_variables()
def _formulario(request, usuario=None):
    form = UsuarioForm(
        request.POST if request.method == 'POST' else None, usuario=usuario)
    if request.method == 'POST' and form.is_valid():
        datos = {k: v for k, v in form.cleaned_data.items()
                 if k != 'clave_repetida'}
        try:
            grabado = guardar_usuario(
                actor=request.user,
                usuario_id=usuario.pk if usuario else None, **datos)
        except CambioNoPermitido as error:
            form.add_error(None, str(error))
        else:
            if grabado.pk == request.user.pk and datos['clave']:
                # Cambiar la propia contraseña no cierra esta sesión.
                update_session_auth_hash(request, grabado)
            messages.success(request, f'Usuario {grabado.username} guardado.')
            return redirect('cuentas:usuarios')
    return render(request, 'cuentas/usuarios/formulario.html', {
        'form': form, 'editado': usuario})


@requiere_administrador
@sensitive_post_parameters('clave', 'clave_repetida')
@require_http_methods(['GET', 'HEAD', 'POST'])
def nuevo(request):
    return _formulario(request)


@requiere_administrador
@sensitive_post_parameters('clave', 'clave_repetida')
@require_http_methods(['GET', 'HEAD', 'POST'])
def editar(request, pk):
    usuario = get_object_or_404(User, pk=pk)
    if not puede_modificar(request.user, usuario):
        raise PermissionDenied('Esta cuenta solo la modifica un superusuario.')
    return _formulario(request, usuario)
