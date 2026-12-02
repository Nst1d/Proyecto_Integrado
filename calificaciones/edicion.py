"""Modificación y eliminación lógica (MOD-01 a 05, ELI-01 a 04).

Quien pueda gestionar la corredora (D-30). La modificación reutiliza el asistente del ingreso,
precargado con lo grabado. Los campos que identifican la calificación no se
pueden enviar (D-07, provisional). La escritura la hace el módulo servicios,
que vuelve a comprobar permisos, protección y cambios ajenos.
"""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from cuentas.permisos import requiere_gestion

from .filtros import ruta_de_consulta
from .formularios import METODO_FACTORES, METODO_MONTOS, AntecedentesForm
from .ingreso import Asistente
from .selectores import calificaciones_visibles
from .servicios import (
    CalificacionNoDisponible, ConflictoEdicion, detalles_de,
    eliminar_calificacion, modificar_calificacion, motivo_de_proteccion,
    version_de)
from .validaciones import (
    COLUMNAS, formatear, normalizar_monto, suma_8_19, texto_monto)

PLANTILLAS = 'calificaciones/edicion/'

# D-07: identifican la calificación, y los que decide el sistema. Un envío que
# los traiga se rechaza entero, aunque repitan el valor grabado.
NO_MODIFICABLES = (
    'corredora', 'corredora_id', 'instrumento', 'instrumento_id', 'mercado',
    'ejercicio', 'secuencia', 'evento', 'evento_id', 'origen', 'fuente',
    'activa', 'id', 'pk')


class AsistenteEdicion(Asistente):
    formulario_datos = AntecedentesForm
    plantilla_paso_1 = PLANTILLAS + 'paso1.html'
    titulo = 'Modificar calificación'
    sal = 'calificaciones.edicion.revision'
    campos_extra = ('version',)

    def __init__(self, request, calificacion):
        super().__init__(request)
        self.calificacion = calificacion
        self.grabados = detalles_de(calificacion)

    def url(self):
        return reverse(
            'calificaciones:modificar', args=[self.calificacion.pk])

    @property
    def con_montos_grabados(self):
        return any(monto is not None for monto, _ in self.grabados.values())

    def _antecedentes_grabados(self):
        c = self.calificacion
        return {
            'fecha_pago': c.fecha_pago,
            'numero_dividendo': c.numero_dividendo,
            'valor_historico': (
                '' if c.valor_historico is None
                else texto_monto(c.valor_historico)),
            'descripcion': c.descripcion,
            'metodo': (METODO_MONTOS if self.con_montos_grabados
                       else METODO_FACTORES),
        }

    def crear_formulario(self, *args, **kwargs):
        # Al modificar no se elige corredora (D-07).
        return self.formulario_datos(*args, **kwargs)

    def datos_iniciales(self):
        return self.crear_formulario(initial=self._antecedentes_grabados())

    def datos_ocultos(self):
        """En la primera pantalla, lo grabado viaja como si ya estuviera
        escrito: así los factores ajustados se conservan mientras los montos
        no cambien."""
        if self.request.method == 'POST':
            return self.request.POST
        datos = {'version': version_de(self.calificacion)}
        montos = {}
        for columna, (monto, factor) in self.grabados.items():
            datos[f'f{columna}'] = formatear(factor)
            if monto is not None:
                montos[columna] = monto
                if monto:
                    datos[f'm{columna}'] = texto_monto(monto)
        if montos:
            datos['base_montos'] = ';'.join(
                f'{montos.get(c, 0):.8f}' for c in COLUMNAS)
        return datos

    def contexto(self, paso, metodo):
        c = self.calificacion
        return {
            **super().contexto(paso, metodo),
            'modificando': True, 'calificacion': c,
            'quita_montos': (
                self.con_montos_grabados and metodo == METODO_FACTORES),
        }

    def identificacion(self):
        evento = self.calificacion.evento
        return {
            'corredora': self.calificacion.corredora,
            'instrumento': evento.instrumento,
            'ejercicio': evento.ejercicio,
            'secuencia': evento.secuencia,
        }

    def contenido_revisado(self, datos, montos, factores):
        return {
            **super().contenido_revisado(datos, montos, factores),
            'calificacion': str(self.calificacion.pk),
            'version': self.request.POST.get('version', ''),
        }

    def revision_extra(self, datos, montos, factores):
        """Compara lo que se va a guardar con lo grabado."""
        if factores is None:
            return {'hay_cambios': False}
        limpio = datos.cleaned_data
        c = self.calificacion
        nuevo_historico = (
            normalizar_monto(limpio['valor_historico'])
            if limpio['valor_historico'] else None)
        cambios = []
        for etiqueta, antes, despues in (
                ('Fecha de pago', c.fecha_pago, limpio['fecha_pago']),
                ('Número de dividendo', c.numero_dividendo,
                 limpio['numero_dividendo']),
                ('Valor histórico', c.valor_historico, nuevo_historico),
                ('Descripción', c.descripcion, limpio['descripcion'])):
            if antes != despues:
                cambios.append({
                    'campo': etiqueta, 'antes': _mostrar(antes),
                    'despues': _mostrar(despues)})

        columnas = []
        sin_monto = None if not self.con_montos_grabados else 0
        for columna in COLUMNAS:
            antes = self.grabados.get(columna, (sin_monto, 0))
            despues = (
                montos.normalizados[columna] if montos else None,
                factores[columna])
            if antes != despues:
                columnas.append({
                    'columna': columna,
                    'monto_antes': _mostrar(antes[0]),
                    'monto_despues': _mostrar(despues[0]),
                    'factor_antes': formatear(antes[1]),
                    'factor_despues': formatear(despues[1])})
        suma_antes = formatear(suma_8_19(
            {col: factor for col, (_, factor) in self.grabados.items()}))
        return {
            'cambios': cambios, 'columnas_cambiadas': columnas,
            'suma_anterior': suma_antes,
            'hay_cambios': bool(cambios or columnas),
        }

    def grabar(self, datos, montos, factores):
        limpio = datos.cleaned_data
        modificar_calificacion(
            usuario=self.request.user,
            calificacion_id=self.calificacion.pk,
            version=self.request.POST.get('version', ''),
            fecha_pago=limpio['fecha_pago'],
            numero_dividendo=limpio['numero_dividendo'],
            valor_historico=limpio['valor_historico'],
            descripcion=limpio['descripcion'],
            montos=montos.valores() if montos else None,
            factores=factores.valores())
        messages.success(
            self.request,
            'Calificación modificada y registrada en la auditoría.')
        return redirect(
            'calificaciones:detalle', pk=self.calificacion.pk)

    def conflicto(self, mensaje):
        return _conflicto(self.request, self.calificacion, mensaje)


def _mostrar(valor):
    if valor is None or valor == '':
        return '—'
    if hasattr(valor, 'strftime'):
        return valor.strftime('%d-%m-%Y')
    if isinstance(valor, str):
        return valor
    return texto_monto(valor)


def _conflicto(request, calificacion, mensaje, estado=409):
    return render(request, PLANTILLAS + 'conflicto.html', {
        'calificacion': calificacion, 'mensaje': mensaje}, status=estado)


def _modificable(usuario, pk):
    """Registro visible, activo y no protegido; si no, 404 o 403."""
    calificacion = get_object_or_404(calificaciones_visibles(usuario), pk=pk)
    motivo = motivo_de_proteccion(calificacion)
    if motivo:
        raise PermissionDenied(motivo)
    return calificacion


@requiere_gestion
@require_http_methods(['GET', 'HEAD', 'POST'])
def modificar(request, pk):
    calificacion = _modificable(request.user, pk)
    if request.method == 'POST':
        if any(campo in request.POST for campo in NO_MODIFICABLES):
            return _conflicto(
                request, calificacion,
                'El envío incluye campos que no se pueden modificar. No se'
                ' grabó nada. Si la identificación está mal, elimine la'
                ' calificación e ingrésela de nuevo.', estado=400)
        # Aviso temprano; el servicio lo vuelve a comprobar con la fila
        # bloqueada.
        if request.POST.get('version') != version_de(calificacion):
            return _conflicto(
                request, calificacion, ConflictoEdicion.MENSAJE)
    try:
        return AsistenteEdicion(request, calificacion).responder()
    except CalificacionNoDisponible as error:
        raise Http404(str(error))


@requiere_gestion
@require_http_methods(['GET', 'HEAD', 'POST'])
def eliminar(request, pk):
    """GET muestra qué se eliminará; solo POST confirmado elimina."""
    calificacion = _modificable(request.user, pk)
    error = None
    if request.method == 'POST':
        if request.POST.get('confirmo') != 'si':
            error = 'Marque la casilla de confirmación para eliminar.'
        else:
            try:
                eliminar_calificacion(
                    usuario=request.user, calificacion_id=calificacion.pk,
                    version=request.POST.get('version', ''))
            except ConflictoEdicion as conflicto:
                return _conflicto(request, calificacion, str(conflicto))
            except CalificacionNoDisponible as ausente:
                raise Http404(str(ausente))
            messages.success(
                request,
                'Calificación eliminada. El registro se conserva y la'
                ' operación quedó en la auditoría.')
            return redirect(ruta_de_consulta(request))
    factores = {
        columna: factor
        for columna, (_, factor) in detalles_de(calificacion).items()}
    return render(request, PLANTILLAS + 'eliminar.html', {
        'calificacion': calificacion,
        'version': version_de(calificacion),
        'suma': formatear(suma_8_19(factores)),
        'error': error,
    })
