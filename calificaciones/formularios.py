"""Formularios del ingreso. No repiten reglas: usan validaciones.py."""
from django import forms

from cuentas.models import Corredora
from cuentas.permisos import corredoras_gestionables

from .models import Instrumento
from .servicios import CalificacionDuplicada, buscar_activa
from .validaciones import (
    COLUMNAS, ErrorValidacion, normalizar_factores, normalizar_monto,
    normalizar_montos, validar_ejercicio, validar_secuencia)

METODO_MONTOS = 'montos'
METODO_FACTORES = 'factores'
DESCRIPCION_MAXIMA = 1000  # Supuesto técnico provisional (docs/02).


class InstrumentoChoiceField(forms.ModelChoiceField):
    """El mercado lo define el instrumento (ING-01), y se muestra con él."""

    def label_from_instance(self, instrumento):
        return f'{instrumento.codigo} · mercado {instrumento.mercado}'


class AntecedentesForm(forms.Form):
    """Antecedentes que se pueden escribir al ingresar y al modificar."""

    fecha_pago = forms.DateField(
        label='Fecha de pago', required=False,
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    numero_dividendo = forms.CharField(
        label='Número de dividendo', required=False, max_length=50)
    valor_historico = forms.CharField(
        label='Valor histórico', required=False, max_length=30,
        widget=forms.TextInput(attrs={'inputmode': 'decimal'}),
        help_text='Sin separador de miles. Ejemplos: 192770 o 1500,5.')
    descripcion = forms.CharField(
        label='Descripción', required=False, max_length=DESCRIPCION_MAXIMA,
        widget=forms.Textarea(attrs={'rows': 3}),
        help_text='No escriba contraseñas ni datos personales: el texto queda'
                  ' en la auditoría y no se puede borrar.')
    metodo = forms.ChoiceField(
        label='¿Qué va a ingresar?', initial=METODO_MONTOS,
        widget=forms.RadioSelect,
        choices=[
            (METODO_MONTOS, 'Montos: el sistema calcula los factores'),
            (METODO_FACTORES, 'Factores directamente (sin montos)')])

    def _validar(self, campo, funcion):
        valor = self.cleaned_data[campo]
        try:
            funcion(valor)
        except ValueError as error:
            raise forms.ValidationError(str(error))
        return valor

    def clean_valor_historico(self):
        if not self.cleaned_data['valor_historico']:
            return ''
        return self._validar('valor_historico', normalizar_monto)


class DatosForm(AntecedentesForm):
    """Paso 1 del ingreso: identificación y antecedentes."""

    field_order = ['corredora', 'instrumento', 'ejercicio', 'secuencia']

    corredora = forms.ModelChoiceField(
        queryset=Corredora.objects.none(),
        empty_label='Seleccione una corredora')
    instrumento = InstrumentoChoiceField(
        queryset=Instrumento.objects.filter(activo=True)
        .order_by('mercado', 'codigo'),
        empty_label='Seleccione un instrumento')
    ejercicio = forms.CharField(
        max_length=4,
        widget=forms.TextInput(attrs={'inputmode': 'numeric'}),
        help_text='Año con 4 cifras. Ejemplo: 2025.')
    secuencia = forms.CharField(
        label='Secuencia de evento', max_length=10,
        widget=forms.TextInput(attrs={'inputmode': 'numeric'}),
        help_text='Entero mayor que 10000, sin puntos. Ejemplo: 10001.')

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields['corredora']
        campo.queryset = corredoras_gestionables(usuario)
        # Con una sola posible (Corredor) queda elegida.
        opciones = list(campo.queryset[:2])
        if len(opciones) == 1:
            campo.initial = opciones[0].pk
            campo.empty_label = None

    def clean_ejercicio(self):
        return self._validar('ejercicio', validar_ejercicio)

    def clean_secuencia(self):
        return self._validar('secuencia', validar_secuencia)

    def clean(self):
        datos = super().clean()
        claves = ('instrumento', 'ejercicio', 'secuencia', 'corredora')
        # El aviso temprano no sustituye al control del servicio y la base.
        if all(datos.get(c) for c in claves):
            existente = buscar_activa(
                datos['instrumento'], validar_ejercicio(datos['ejercicio']),
                validar_secuencia(datos['secuencia']), datos['corredora'])
            if existente:
                self.existente = existente
                self.add_error(None, CalificacionDuplicada.MENSAJE)
        return datos


class ValoresForm(forms.Form):
    """Las 30 columnas (8 a 37) de montos o de factores.

    Una columna sin valor no se entrega, y por eso vale 0 (C11 p.12).
    """

    prefijo = None
    normalizar = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for columna in COLUMNAS:
            self.fields[self.nombre(columna)] = forms.CharField(
                label=f'Columna {columna}', required=False, max_length=40,
                widget=forms.TextInput(attrs={
                    'inputmode': 'decimal', 'autocomplete': 'off',
                    'placeholder': '0'}))
        self.normalizados = None

    @classmethod
    def nombre(cls, columna):
        return f'{cls.prefijo}{columna}'

    def valores(self):
        """{columna: texto} de lo escrito."""
        return {
            columna: self.cleaned_data[self.nombre(columna)]
            for columna in COLUMNAS
            if self.cleaned_data.get(self.nombre(columna))}

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        try:
            self.normalizados = type(self).normalizar(self.valores())
        except ErrorValidacion as error:
            for columna, mensaje in error.errores.items():
                self.add_error(self.nombre(columna), mensaje)
        return datos


class MontosForm(ValoresForm):
    prefijo = 'm'
    normalizar = staticmethod(normalizar_montos)


class FactoresForm(ValoresForm):
    prefijo = 'f'
    normalizar = staticmethod(normalizar_factores)
