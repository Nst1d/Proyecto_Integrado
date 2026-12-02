"""Filtros del mantenedor (D-21, provisional) y memoria de la última consulta."""
from urllib.parse import urlencode

from django import forms
from django.urls import reverse

from cuentas.roles import ADMINISTRADOR

from .formularios import InstrumentoChoiceField
from .models import Calificacion, Instrumento
from .validaciones import validar_ejercicio

# Origen consolidado: para el corredor aplica la prioridad de D-04.
ORIGEN_TODOS = 'TODOS'
CAMPOS = ('mercado', 'origen', 'ejercicio', 'instrumento')
CLAVE_SESION = 'consulta'
SIN_ELEGIR = ('', 'Seleccione')


def opciones_de_origen(rol):
    if rol == ADMINISTRADOR:
        todos, corredora = 'Todos', 'Corredoras'
    else:
        todos, corredora = 'Consolidado: mi corredora y Bolsa', 'Mi corredora'
    return [
        SIN_ELEGIR, (ORIGEN_TODOS, todos),
        (Calificacion.Origen.BOLSA.value, 'Bolsa'),
        (Calificacion.Origen.CORREDORA.value, corredora),
    ]


class InstrumentoDelFiltro(InstrumentoChoiceField):
    """Un identificador manipulado se informa sin detalles técnicos."""

    def to_python(self, value):
        try:
            return super().to_python(value)
        except forms.ValidationError:
            raise forms.ValidationError(
                'Seleccione un instrumento de la lista.',
                code='invalid_choice')


class FiltroForm(forms.Form):
    """Solo admite valores permitidos; con un error no hay resultados."""

    mercado = forms.ChoiceField()
    origen = forms.ChoiceField()
    ejercicio = forms.CharField(
        max_length=4,
        widget=forms.TextInput(attrs={'inputmode': 'numeric'}),
        help_text='Año con 4 cifras.')
    # Incluye instrumentos inactivos: pueden tener registros anteriores.
    instrumento = InstrumentoDelFiltro(
        queryset=Instrumento.objects.order_by('mercado', 'codigo'),
        required=False, empty_label='Todos')

    def __init__(self, rol, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['origen'].choices = opciones_de_origen(rol)
        mercados = (Instrumento.objects.order_by('mercado')
                    .values_list('mercado', flat=True).distinct())
        self.fields['mercado'].choices = [
            SIN_ELEGIR, *((m, m) for m in mercados)]

    def clean_ejercicio(self):
        try:
            return validar_ejercicio(self.cleaned_data['ejercicio'])
        except ValueError as error:
            raise forms.ValidationError(str(error))

    def clean(self):
        datos = super().clean()
        mercado, instrumento = datos.get('mercado'), datos.get('instrumento')
        if mercado and instrumento and instrumento.mercado != mercado:
            self.add_error(
                'instrumento',
                'El instrumento no pertenece al mercado elegido.')
        return datos

    def consulta(self):
        """Parámetros de una búsqueda válida, solo con valores validados."""
        datos = self.cleaned_data
        parametros = {
            'mercado': datos['mercado'], 'origen': datos['origen'],
            'ejercicio': datos['ejercicio']}
        if datos['instrumento']:
            parametros['instrumento'] = datos['instrumento'].pk
        return urlencode(parametros)


def recordar_consulta(request, consulta, pagina):
    if pagina > 1:
        consulta = f'{consulta}&pagina={pagina}'
    if request.session.get(CLAVE_SESION) != consulta:
        request.session[CLAVE_SESION] = consulta


def ruta_de_consulta(request):
    """Lista con la última búsqueda válida de esta sesión."""
    ruta = reverse('calificaciones:lista')
    guardada = request.session.get(CLAVE_SESION)
    return f'{ruta}?{guardada}' if guardada else ruta


def consulta_actual(request):
    """Procesador de contexto para los enlaces «Volver a la consulta»."""
    if not hasattr(request, 'session'):
        return {}
    return {'ruta_consulta': ruta_de_consulta(request)}
