from django import forms
from django.conf import settings

from cuentas.models import Corredora

from .lectura import mensaje_de_tamano
from .models import CargaCSV


class CorredoraChoiceField(forms.ModelChoiceField):
    """Un identificador manipulado se informa sin detalles técnicos."""

    def to_python(self, value):
        try:
            return super().to_python(value)
        except forms.ValidationError:
            raise forms.ValidationError(
                'Seleccione una corredora de la lista.', code='invalid_choice')


class CargaForm(forms.Form):
    corredora = CorredoraChoiceField(
        queryset=Corredora.objects.filter(activa=True),
        empty_label='Seleccione una corredora',
        help_text='Las filas del archivo se graban en esta corredora.')
    tipo = forms.ChoiceField(
        label='Tipo de carga',
        choices=[('', 'Seleccione'), *CargaCSV.Tipo.choices],
        help_text='«Montos» calcula los factores; «Factores» los usa tal cual.')
    archivo = forms.FileField(
        label='Archivo CSV', widget=forms.FileInput(attrs={'accept': '.csv'}),
        help_text='UTF-8, separado por punto y coma.')

    def clean_archivo(self):
        archivo = self.cleaned_data['archivo']
        if not archivo.name.lower().endswith('.csv'):
            raise forms.ValidationError('El archivo debe ser .csv.')
        # Se comprueba antes de leer el contenido.
        if archivo.size > settings.NUAM_CSV_MAXIMO_BYTES:
            raise forms.ValidationError(
                mensaje_de_tamano(settings.NUAM_CSV_MAXIMO_BYTES))
        return archivo
