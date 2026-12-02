"""Formulario de alta y cambio de usuarios (HU-08)."""
from django import forms
from django.contrib.auth.forms import UsernameField
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator

from .models import Corredora
from .permisos import corredora_de, rol_de
from .roles import CORREDOR, ROLES


class UsuarioForm(forms.Form):
    username = UsernameField(
        label='Nombre de usuario', max_length=150,
        validators=[UnicodeUsernameValidator()],
        help_text='Letras, números y los signos @ . + - _')
    nombre = forms.CharField(label='Nombre', max_length=150, required=False)
    apellido = forms.CharField(label='Apellido', max_length=150, required=False)
    correo = forms.EmailField(
        label='Correo', required=False, max_length=254,
        help_text='Necesario para recuperar la contraseña.')
    rol = forms.ChoiceField(
        choices=[('', 'Seleccione un rol'), *((r, r) for r in ROLES)])
    corredora = forms.ModelChoiceField(
        queryset=Corredora.objects.none(), required=False,
        empty_label='Sin corredora',
        help_text='Obligatoria para el rol Corredor.')
    activo = forms.BooleanField(
        label='Cuenta activa', required=False, initial=True,
        help_text='Una cuenta desactivada no puede ingresar.')
    clave = forms.CharField(
        label='Contraseña', required=False, strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    clave_repetida = forms.CharField(
        label='Repita la contraseña', required=False, strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    def __init__(self, *args, usuario=None, **kwargs):
        self.usuario = usuario
        propia = corredora_de(usuario) if usuario else None
        if usuario:
            kwargs['initial'] = {
                'nombre': usuario.first_name, 'apellido': usuario.last_name,
                'correo': usuario.email, 'rol': rol_de(usuario)
                or next(iter(usuario.groups.filter(name__in=ROLES)
                             .values_list('name', flat=True)), ''),
                'corredora': propia, 'activo': usuario.is_active}
        super().__init__(*args, **kwargs)
        # Activas, más la que ya tiene aunque esté inactiva.
        disponibles = Corredora.objects.filter(activa=True)
        if propia:
            disponibles |= Corredora.objects.filter(pk=propia.pk)
        self.fields['corredora'].queryset = disponibles
        if usuario:
            del self.fields['username']
            self.fields['clave'].label = 'Nueva contraseña'
            self.fields['clave'].help_text = (
                'Déjela vacía para conservar la actual.')
        else:
            self.fields['clave'].required = True
            self.fields['clave_repetida'].required = True

    def clean(self):
        datos = super().clean()
        if datos.get('rol') == CORREDOR and not datos.get('corredora'):
            self.add_error(
                'corredora', 'Un usuario con rol Corredor debe tener corredora.')
        clave = datos.get('clave', '')
        if clave != datos.get('clave_repetida', ''):
            self.add_error('clave_repetida', 'Las contraseñas no coinciden.')
        elif clave:
            referencia = User(
                username=(self.usuario.username if self.usuario
                          else datos.get('username', '')),
                first_name=datos.get('nombre', ''),
                last_name=datos.get('apellido', ''),
                email=datos.get('correo', ''))
            try:
                validate_password(clave, referencia)
            except forms.ValidationError as error:
                self.add_error('clave', error)
        return datos
