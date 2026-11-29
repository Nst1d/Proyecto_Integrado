"""Lectura de la auditoría para mostrarla (AUD-08). No escribe nada."""
import re
import uuid
from datetime import date

from django import forms

from calificaciones.models import Calificacion
from calificaciones.validaciones import COLUMNAS
from cuentas.models import Corredora

from .models import Auditoria

BOLSA = 'BOLSA'
TODAS = ('', 'Todas')
REFERENCIA_DE_CARGA = re.compile(r'carga ([0-9a-f-]{36})')
ETIQUETAS = (
    ('instrumento', 'Instrumento'), ('mercado', 'Mercado'),
    ('ejercicio', 'Ejercicio'), ('secuencia', 'Secuencia'),
    ('corredora', 'Corredora'), ('origen', 'Origen'), ('fuente', 'Fuente'),
    ('fecha_pago', 'Fecha de pago'),
    ('numero_dividendo', 'Número de dividendo'),
    ('valor_historico', 'Valor histórico'), ('descripcion', 'Descripción'),
    ('activa', 'Activa'), ('origen_factores', 'Origen de los factores'),
)
# Nombre legible de los códigos guardados; lo desconocido se muestra tal cual.
NOMBRES = {
    'origen': dict(Calificacion.Origen.choices),
    'fuente': dict(Calificacion.Fuente.choices),
    'origen_factores': {
        'CALCULADO': 'Calculados desde los montos',
        'AJUSTADO': 'Calculados y ajustados a mano',
        'DIRECTO': 'Ingresados directamente'},
}


class FiltroAuditoriaForm(forms.Form):
    """Todos opcionales; con un valor inválido no hay resultados."""

    accion = forms.ChoiceField(
        label='Operación', required=False,
        choices=[TODAS, *Auditoria.Accion.choices])
    fuente = forms.ChoiceField(
        required=False, choices=[TODAS, *Calificacion.Fuente.choices])
    usuario = forms.CharField(
        required=False, max_length=150, help_text='Nombre o parte de él.')
    corredora = forms.ChoiceField(label='Corredora afectada', required=False)
    instrumento = forms.CharField(required=False, max_length=50,
                                  help_text='Código exacto.')
    desde = forms.DateField(
        required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    hasta = forms.DateField(
        required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    calificacion = forms.UUIDField(
        required=False, widget=forms.HiddenInput,
        error_messages={'invalid': 'El registro indicado no es válido.'})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['corredora'].choices = [
            TODAS, (BOLSA, 'Bolsa'),
            *((str(c.pk), c.nombre)
              for c in Corredora.objects.order_by('nombre'))]

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get('desde'), datos.get('hasta')
        if desde and hasta and desde > hasta:
            self.add_error('hasta', 'Es anterior a la fecha «Desde».')
        return datos


def filtrar(datos):
    registros = Auditoria.objects.all()
    simples = {
        'accion': 'accion', 'fuente': 'fuente',
        'usuario': 'usuario_nombre__icontains',
        'instrumento': 'valores_nuevos__instrumento__iexact',
        'desde': 'fecha_hora__date__gte', 'hasta': 'fecha_hora__date__lte',
        'calificacion': 'calificacion_id'}
    for campo, busqueda in simples.items():
        if datos.get(campo):
            registros = registros.filter(**{busqueda: datos[campo]})
    corredora = datos.get('corredora')
    if corredora == BOLSA:
        registros = registros.filter(valores_nuevos__origen=BOLSA)
    elif corredora:
        registros = registros.filter(corredora_afectada_id=corredora)
    # El identificador desempata y deja estable la paginación.
    return registros.order_by('-fecha_hora', '-id')


def carga_de(registro):
    """Identificador de la carga CSV a la que apunta la referencia."""
    encontrada = REFERENCIA_DE_CARGA.fullmatch(registro.referencia_archivo)
    if not encontrada:
        return None
    try:
        return uuid.UUID(encontrada[1])
    except ValueError:
        return None


def _mostrar(valor):
    if valor is None or valor == '':
        return '—'
    if isinstance(valor, bool):
        return 'Sí' if valor else 'No'
    return str(valor)


def _legible(clave, valor):
    if clave == 'fecha_pago' and valor:
        try:
            return date.fromisoformat(valor).strftime('%d-%m-%Y')
        except (TypeError, ValueError):
            return _mostrar(valor)
    return _mostrar(NOMBRES.get(clave, {}).get(valor, valor))


def comparar(anteriores, nuevos):
    """(campos, columnas) con el antes, el después y si cambió."""
    def fila(nombre, antes, despues, clave=None):
        # El cambio se decide sobre el valor guardado, no sobre su nombre.
        return {
            'nombre': nombre, 'antes': _legible(clave, antes),
            'despues': _legible(clave, despues),
            'cambio': anteriores is not None and antes != despues}

    previo, actual = anteriores or {}, nuevos or {}
    campos = [
        fila(etiqueta, previo.get(clave), actual.get(clave), clave)
        for clave, etiqueta in ETIQUETAS]
    columnas = []
    for numero in COLUMNAS:
        antes = previo.get('detalles', {}).get(str(numero))
        despues = actual.get('detalles', {}).get(str(numero))
        if antes is None and despues is None:
            continue
        monto = fila('', (antes or {}).get('monto'),
                     (despues or {}).get('monto'))
        factor = fila('', (antes or {}).get('factor'),
                      (despues or {}).get('factor'))
        columnas.append({
            'numero': numero, 'monto': monto, 'factor': factor,
            'cambio': monto['cambio'] or factor['cambio']})
    return campos, columnas
