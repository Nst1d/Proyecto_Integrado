from django import forms
from .models import Calificacion

class CalificacionForm(forms.ModelForm):
    class Meta:
        model = Calificacion

        fields = [
                'corredor',
                'evento',
                'origen',
                ]

        labels = {'corredor': 'Corredora de bolsa',
                'evento': 'Evento de capital',
                'origen': 'Origen de la calificacion'
                }