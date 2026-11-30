from django import forms
from .models import CalificacionTributaria

COLUMNAS_C = [f"c{i}" for i in range(8, 38)]


class FiltroCalificacionForm(forms.Form):
    MERCADO_CHOICES = [
        ("", "Todos los mercados"),
        ("ACN", "Acciones (ACN)"),
        ("CFI", "CFI"),
        ("FM", "Fondos Mutuos (FM)"),
    ]
    ORIGEN_CHOICES = [
        ("", "Todos los orígenes"),
        ("BOLSA", "Bolsa"),
        ("MANUAL", "Corredor (Manual)"),
        ("ARCHIVO", "Archivo CSV"),
    ]

    mercado = forms.ChoiceField(choices=MERCADO_CHOICES, required=False)
    origen = forms.ChoiceField(choices=ORIGEN_CHOICES, required=False)
    ejercicio = forms.IntegerField(required=False, min_value=2000, max_value=2100)
    instrumento = forms.CharField(required=False, max_length=50)


class Paso1EventoForm(forms.Form):
    mercado = forms.ChoiceField(choices=CalificacionTributaria.MERCADOS)
    instrumento = forms.CharField(max_length=50)
    ejercicio = forms.IntegerField(min_value=2000, max_value=2100)
    fecha_pago = forms.DateField(input_formats=["%Y-%m-%d", "%d-%m-%Y"])
    secuencia = forms.IntegerField()
    numero_dividendo = forms.IntegerField(min_value=1)
    valor_historico = forms.CharField(initial="0.00")
    descripcion = forms.CharField(max_length=200)


class CargaMasivaCSVForm(forms.Form):
    MODO_CHOICES = [
        ("MONTOS", "Calcular factores desde Montos (c8–c37)"),
        ("FACTORES", "Cargar Factores Directos (f8–f37 a 8 decimales)"),
    ]
    ESTRATEGIA_CHOICES = [
        ("RECHAZO_TOTAL", "Rechazo Total (si hay errores, no graba nada)"),
        ("CARGA_PARCIAL", "Carga Parcial (graba filas válidas y reporta errores)"),
    ]

    archivo_csv = forms.FileField(label="Archivo CSV")
    modo_carga = forms.ChoiceField(choices=MODO_CHOICES, initial="MONTOS")
    estrategia = forms.ChoiceField(choices=ESTRATEGIA_CHOICES, initial="RECHAZO_TOTAL")
