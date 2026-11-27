from .permisos import corredora_de, rol_de


def acceso(request):
    """Rol y corredora para el encabezado y el menú."""
    usuario = getattr(request, 'user', None)
    if usuario is None or not usuario.is_authenticated:
        return {}
    return {'rol': rol_de(usuario), 'mi_corredora': corredora_de(usuario)}
