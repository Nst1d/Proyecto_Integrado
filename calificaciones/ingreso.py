"""Asistente en 3 pasos (ING-01 a ING-06). Quien pueda gestionar (D-30).

Sirve para ingresar y, con edicion.AsistenteEdicion, para modificar. No guarda
borradores en el servidor: cada envío trae todos los datos, que se vuelven a
validar. Nada calculado en el navegador se da por bueno, y solo se graba lo que
se mostró en la revisión (firma del servidor). La escritura la hace el módulo
servicios.
"""
from django.contrib import messages
from django.core import signing
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from cuentas.permisos import requiere_gestion

from .calculo import DivisorCero, calcular_factores, columnas_ajustadas
from .formularios import (
    METODO_FACTORES, METODO_MONTOS, DatosForm, FactoresForm, MontosForm)
from .servicios import (
    CalificacionDuplicada, ConflictoEdicion, ErrorIngreso, SinCambios,
    crear_calificacion)
from .validaciones import (
    COLUMNAS, ErrorValidacion, formatear, normalizar_monto, suma_8_19,
    validar_factores)

PLANTILLAS = 'calificaciones/ingreso/'
SAL_REVISION = 'calificaciones.ingreso.revision'

SIGUIENTE, ATRAS, GRABAR = 'siguiente', 'atras', 'grabar'


def _sin_validar(clase, request):
    """Formulario con lo ya escrito, sin mostrar errores todavía."""
    return clase(initial={
        clave: valor for clave, valor in request.POST.items()
        if clave.startswith(clase.prefijo)})


def _pasos(actual, metodo=None):
    """Indicador de progreso."""
    nombres = ('Antecedentes', 'Montos', 'Factores y confirmación')
    pasos = []
    for numero, nombre in enumerate(nombres, start=1):
        omitido = numero == 2 and metodo == METODO_FACTORES
        pasos.append({
            'numero': numero, 'nombre': nombre, 'actual': numero == actual,
            'hecho': numero < actual and not omitido, 'omitido': omitido})
    return pasos


def _grupos(form):
    """Columnas separadas según entren o no en la regla de la suma."""
    campos = {c: form[form.nombre(c)] for c in COLUMNAS}
    return [
        ('Columnas 8 a 19 (su suma es el divisor)',
         [campos[c] for c in COLUMNAS if c <= 19]),
        ('Columnas 20 a 37', [campos[c] for c in COLUMNAS if c > 19]),
    ]


def _huella_montos(montos):
    """Identifica los montos con que se calcularon los factores mostrados.

    Solo decide si se conservan los ajustes en pantalla: al grabar, el
    servidor vuelve a calcular.
    """
    return ';'.join(f'{montos[c]:f}' for c in COLUMNAS)


def _comparable(valor):
    """Valor de un formulario como texto estable, para firmarlo."""
    if valor is None:
        return ''
    return str(getattr(valor, 'pk', valor))


class Asistente:
    """Los 3 pasos. Cada subclase define su formulario y su escritura."""

    formulario_datos = DatosForm
    plantilla_paso_1 = PLANTILLAS + 'paso1.html'
    titulo = 'Ingresar calificación'
    sal = SAL_REVISION
    # Campos ocultos propios: viajan en todos los pasos.
    campos_extra = ()

    def __init__(self, request):
        self.request = request

    @property
    def campos_paso_1(self):
        return tuple(self.formulario_datos.base_fields)

    def url(self):
        return reverse('calificaciones:ingresar')

    def crear_formulario(self, *args, **kwargs):
        """El formulario del paso 1; el ingreso lo limita al usuario."""
        return self.formulario_datos(
            *args, usuario=self.request.user, **kwargs)

    def datos_iniciales(self):
        return self.crear_formulario()

    def responder(self):
        if self.request.method != 'POST':
            return self.paso_1(self.datos_iniciales())
        envio = self.request.POST
        paso = envio.get('paso')
        accion = envio.get('accion', SIGUIENTE)

        if accion == ATRAS:
            return self.volver(paso)

        datos = self.crear_formulario(envio)
        if not datos.is_valid():
            return self.paso_1(datos)

        montos = calculados = None
        if datos.cleaned_data['metodo'] == METODO_MONTOS:
            # Desde el paso 1 todavía no hay montos que revisar.
            if paso == '1':
                return self.paso_2(_sin_validar(MontosForm, self.request))
            montos = MontosForm(envio)
            if not montos.is_valid():
                return self.paso_2(montos)
            try:
                calculados = calcular_factores(montos.normalizados)
            except DivisorCero as error:
                # CAL-03: avisar y no calcular.
                montos.add_error(None, error.mensaje)
                return self.paso_2(montos)
            except ErrorValidacion as error:
                for columna, mensaje in error.errores.items():
                    montos.add_error(montos.nombre(columna), mensaje)
                return self.paso_2(montos)

        return self.paso_3(datos, montos, calculados, paso, accion)

    def volver(self, paso):
        """Retrocede sin validar ni perder lo escrito (ING-06)."""
        envio = self.request.POST
        if paso == '3' and envio.get('metodo') == METODO_MONTOS:
            return self.paso_2(_sin_validar(MontosForm, self.request))
        return self.paso_1(self.crear_formulario(initial={
            campo: envio.get(campo) for campo in self.campos_paso_1
            if envio.get(campo) is not None}))

    def datos_ocultos(self):
        """De dónde salen los valores que viajan en campos ocultos."""
        return self.request.POST

    def ocultos(self, *prefijos):
        """Datos de otros pasos que viajan en el formulario actual."""
        def pertenece(clave):
            return clave in self.campos_extra or clave in prefijos or (
                clave[:1] in prefijos and clave[1:].isdigit())

        envio = self.datos_ocultos()
        nombres = [*self.campos_extra, *self.campos_paso_1, *(
            f'{p}{c}' for p in ('m', 'f') for c in COLUMNAS), 'base_montos']
        return [
            (clave, envio[clave]) for clave in nombres
            if pertenece(clave) and clave in envio]

    def contexto(self, paso, metodo):
        return {
            'titulo': self.titulo, 'accion_url': self.url(),
            'pasos': _pasos(paso, metodo)}

    def paso_1(self, form):
        return render(self.request, self.plantilla_paso_1, {
            **self.contexto(1, form['metodo'].value()),
            'form': form,
            'ocultos': self.ocultos('m', 'f', 'base_montos'),
            'existente': getattr(form, 'existente', None),
        })

    def paso_2(self, form):
        return render(self.request, PLANTILLAS + 'paso2.html', {
            **self.contexto(2, METODO_MONTOS),
            'form': form,
            'grupos': _grupos(form),
            'ocultos': self.ocultos(*self.campos_paso_1, 'f', 'base_montos'),
        })

    def contenido_revisado(self, datos, montos, factores):
        """Lo que se mostró para confirmar, en forma comparable."""
        return {
            'usuario': self.request.user.pk,
            'datos': [
                _comparable(datos.cleaned_data[campo])
                for campo in self.campos_paso_1],
            'montos': (None if montos is None
                       else _huella_montos(montos.normalizados)),
            'factores': [f'{factores[c]:f}' for c in COLUMNAS],
        }

    def revisado(self, contenido):
        try:
            firmado = signing.loads(
                self.request.POST.get('revision', ''), salt=self.sal)
        except signing.BadSignature:
            return False
        return firmado == contenido

    def paso_3(self, datos, montos, calculados, paso, accion):
        """Factores editables, revisión de lo interpretado y confirmación."""
        request = self.request
        avisos = []
        envio = request.POST.copy()
        # Primera llegada desde un paso anterior: sin factores revisados.
        llegada = paso != '3'
        base = None
        if calculados is not None:
            base = _huella_montos(montos.normalizados)
            anterior = request.POST.get('base_montos')
            if llegada and anterior != base:
                if anterior:
                    avisos.append(
                        'Los montos cambiaron: los factores se calcularon de'
                        ' nuevo y se descartaron los ajustes anteriores.')
                for columna in COLUMNAS:
                    envio[f'f{columna}'] = formatear(calculados[columna])
        sin_factores = llegada and calculados is None and not any(
            envio.get(f'f{c}') for c in COLUMNAS)

        factores = FactoresForm(None if sin_factores else envio)
        validos = None
        if factores.is_valid():
            try:
                validos = validar_factores(factores.valores())
            except ErrorValidacion as error:
                factores.add_error(None, error.mensaje)

        contenido = None
        if validos is not None:
            contenido = self.contenido_revisado(datos, montos, validos)
        extra = self.revision_extra(datos, montos, validos)

        existente = None
        if accion == GRABAR and contenido is not None:
            if not self.revisado(contenido):
                avisos.append(
                    'Los datos cambiaron desde la última revisión. Revíselos y'
                    ' confirme nuevamente.')
            elif request.POST.get('confirmo') != 'si':
                factores.add_error(
                    None, 'Marque la casilla de confirmación para grabar.')
            else:
                try:
                    return self.grabar(datos, montos, factores)
                except CalificacionDuplicada as error:
                    existente = error.existente
                    factores.add_error(None, str(error))
                except (ErrorIngreso, ErrorValidacion, SinCambios) as error:
                    factores.add_error(None, str(error))
                except ConflictoEdicion as error:
                    return self.conflicto(str(error))

        interpretados = factores.normalizados
        ajustadas = []
        if calculados is not None and interpretados:
            ajustadas = columnas_ajustadas(calculados, interpretados)
        filas = [{
            'columna': c,
            'campo': factores[factores.nombre(c)],
            'monto': montos.normalizados[c] if montos else None,
            'calculado': calculados[c] if calculados else None,
            'ajustado': c in ajustadas,
        } for c in COLUMNAS]
        suma = suma_8_19(interpretados) if interpretados else None
        valor_historico = datos.cleaned_data['valor_historico']
        puede_confirmar = (
            contenido is not None and existente is None
            and extra.get('hay_cambios', True))

        return render(request, PLANTILLAS + 'paso3.html', {
            **self.contexto(3, datos.cleaned_data['metodo']),
            'datos': {**datos.cleaned_data, **self.identificacion()},
            'valor_historico': (
                normalizar_monto(valor_historico)
                if valor_historico else None),
            'form': factores,
            'filas': filas,
            'con_montos': montos is not None,
            'ajustadas': ajustadas,
            'suma': None if suma is None else formatear(suma),
            'suma_excedida': suma is not None and suma > 1,
            'todo_cero': validos is not None and not any(validos.values()),
            'avisos': avisos,
            'existente': existente,
            'puede_confirmar': puede_confirmar,
            'revision': (signing.dumps(contenido, salt=self.sal)
                         if puede_confirmar else ''),
            'ocultos': self.ocultos(*self.campos_paso_1, 'm')
            + ([('base_montos', base)] if base else []),
            **extra,
        })

    def identificacion(self):
        """Datos del registro que no vienen del formulario."""
        return {}

    def revision_extra(self, datos, montos, factores):
        """Contexto adicional del paso 3."""
        return {}

    def conflicto(self, mensaje):
        raise NotImplementedError

    def grabar(self, datos, montos, factores):
        limpio = datos.cleaned_data
        calificacion = crear_calificacion(
            usuario=self.request.user,
            corredora_id=limpio['corredora'].pk,
            instrumento_id=limpio['instrumento'].pk,
            ejercicio=limpio['ejercicio'],
            secuencia=limpio['secuencia'],
            fecha_pago=limpio['fecha_pago'],
            numero_dividendo=limpio['numero_dividendo'],
            valor_historico=limpio['valor_historico'],
            descripcion=limpio['descripcion'],
            montos=montos.valores() if montos else None,
            factores=factores.valores())
        messages.success(
            self.request,
            'Calificación grabada y registrada en la auditoría.')
        return redirect('calificaciones:detalle', pk=calificacion.pk)


@requiere_gestion
@require_http_methods(['GET', 'HEAD', 'POST'])
def ingresar(request):
    return Asistente(request).responder()
