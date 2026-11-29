"""Asistente de ingreso en 3 pasos (ING-01 a ING-06). Solo Administrador.

No guarda borradores en el servidor: cada envío trae todos los datos, que se
vuelven a validar. Nada calculado en el navegador se da por bueno, y solo se
graba lo que se mostró en la revisión (firma del servidor). La escritura la
hace servicios.crear_calificacion.
"""
from django.contrib import messages
from django.core import signing
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from cuentas.permisos import requiere_administrador

from .calculo import DivisorCero, calcular_factores, columnas_ajustadas
from .formularios import (
    METODO_FACTORES, METODO_MONTOS, DatosForm, FactoresForm, MontosForm)
from .servicios import CalificacionDuplicada, ErrorIngreso, crear_calificacion
from .validaciones import (
    COLUMNAS, ErrorValidacion, formatear, normalizar_monto, suma_8_19,
    validar_factores)

PLANTILLAS = 'calificaciones/ingreso/'
SAL_REVISION = 'calificaciones.ingreso.revision'
CAMPOS_PASO_1 = tuple(DatosForm.base_fields)

SIGUIENTE, ATRAS, GRABAR = 'siguiente', 'atras', 'grabar'


@requiere_administrador
@require_http_methods(['GET', 'HEAD', 'POST'])
def ingresar(request):
    if request.method != 'POST':
        return _paso_1(request, DatosForm())
    paso = request.POST.get('paso')
    accion = request.POST.get('accion', SIGUIENTE)

    if accion == ATRAS:
        return _volver(request, paso)

    datos = DatosForm(request.POST)
    if not datos.is_valid():
        return _paso_1(request, datos)
    con_montos = datos.cleaned_data['metodo'] == METODO_MONTOS

    montos = None
    if con_montos:
        # Desde el paso 1 todavía no hay montos que revisar.
        if paso == '1':
            return _paso_2(request, _sin_validar(MontosForm, request))
        montos = MontosForm(request.POST)
        if not montos.is_valid():
            return _paso_2(request, montos)
        try:
            calculados = calcular_factores(montos.normalizados)
        except DivisorCero as error:
            # CAL-03: avisar y no calcular.
            montos.add_error(None, error.mensaje)
            return _paso_2(request, montos)
        except ErrorValidacion as error:
            for columna, mensaje in error.errores.items():
                montos.add_error(montos.nombre(columna), mensaje)
            return _paso_2(request, montos)
    else:
        calculados = None

    return _paso_3(request, datos, montos, calculados, paso, accion)


def _sin_validar(clase, request):
    """Formulario con lo ya escrito, sin mostrar errores todavía."""
    return clase(initial={
        clave: valor for clave, valor in request.POST.items()
        if clave.startswith(clase.prefijo)})


def _volver(request, paso):
    """Retrocede sin validar ni perder lo escrito (ING-06)."""
    metodo = request.POST.get('metodo')
    if paso == '3' and metodo == METODO_MONTOS:
        return _paso_2(request, _sin_validar(MontosForm, request))
    return _paso_1(request, DatosForm(initial={
        campo: request.POST.get(campo) for campo in CAMPOS_PASO_1
        if request.POST.get(campo) is not None}))


def _ocultos(request, *prefijos):
    """Datos de otros pasos que viajan en el formulario actual."""
    def pertenece(clave):
        return clave in prefijos or (
            clave[:1] in prefijos and clave[1:].isdigit())

    nombres = [*CAMPOS_PASO_1, *(
        f'{p}{c}' for p in ('m', 'f') for c in COLUMNAS), 'base_montos']
    return [
        (clave, request.POST[clave]) for clave in nombres
        if pertenece(clave) and clave in request.POST]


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


def _paso_1(request, form):
    metodo = form['metodo'].value()
    return render(request, PLANTILLAS + 'paso1.html', {
        'form': form,
        'ocultos': _ocultos(request, 'm', 'f', 'base_montos'),
        'pasos': _pasos(1, metodo),
        'existente': getattr(form, 'existente', None),
    })


def _grupos(form):
    """Columnas separadas según entren o no en la regla de la suma."""
    campos = {c: form[form.nombre(c)] for c in COLUMNAS}
    return [
        ('Columnas 8 a 19 (su suma es el divisor)',
         [campos[c] for c in COLUMNAS if c <= 19]),
        ('Columnas 20 a 37', [campos[c] for c in COLUMNAS if c > 19]),
    ]


def _paso_2(request, form):
    return render(request, PLANTILLAS + 'paso2.html', {
        'form': form,
        'grupos': _grupos(form),
        'ocultos': _ocultos(request, *CAMPOS_PASO_1, 'f', 'base_montos'),
        'pasos': _pasos(2, METODO_MONTOS),
    })


def _huella_montos(montos):
    """Identifica los montos con que se calcularon los factores mostrados.

    Solo decide si se conservan los ajustes en pantalla: al grabar, el
    servidor vuelve a calcular.
    """
    return ';'.join(f'{montos[c]:f}' for c in COLUMNAS)


def _contenido_revisado(request, datos, montos, factores):
    """Lo que se mostró para confirmar, en forma comparable."""
    limpio = datos.cleaned_data
    return {
        'usuario': request.user.pk,
        'datos': [
            str(limpio['corredora'].pk), str(limpio['instrumento'].pk),
            limpio['ejercicio'], limpio['secuencia'],
            str(limpio['fecha_pago'] or ''), limpio['numero_dividendo'],
            limpio['valor_historico'], limpio['descripcion'],
            limpio['metodo']],
        'montos': (None if montos is None
                   else _huella_montos(montos.normalizados)),
        'factores': [f'{factores[c]:f}' for c in COLUMNAS],
    }


def _revisado(request, contenido):
    try:
        firmado = signing.loads(
            request.POST.get('revision', ''), salt=SAL_REVISION)
    except signing.BadSignature:
        return False
    return firmado == contenido


def _paso_3(request, datos, montos, calculados, paso, accion):
    """Factores editables, revisión de lo interpretado y confirmación."""
    avisos = []
    envio = request.POST.copy()
    # Primera llegada desde un paso anterior: aún no hay factores revisados.
    llegada = paso != '3'
    if calculados is not None:
        base = _huella_montos(montos.normalizados)
        anterior = request.POST.get('base_montos')
        if llegada and anterior != base:
            if anterior:
                avisos.append(
                    'Los montos cambiaron: los factores se calcularon de nuevo'
                    ' y se descartaron los ajustes anteriores.')
            for columna in COLUMNAS:
                envio[f'f{columna}'] = formatear(calculados[columna])
    else:
        base = None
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
        contenido = _contenido_revisado(request, datos, montos, validos)

    existente = None
    if accion == GRABAR and contenido is not None:
        if not _revisado(request, contenido):
            avisos.append(
                'Los datos cambiaron desde la última revisión. Revíselos y'
                ' confirme nuevamente.')
        elif request.POST.get('confirmo') != 'si':
            factores.add_error(
                None, 'Marque la casilla de confirmación para grabar.')
        else:
            try:
                calificacion = _grabar(request, datos, montos, factores)
            except CalificacionDuplicada as error:
                existente = error.existente
                factores.add_error(None, str(error))
            except (ErrorIngreso, ErrorValidacion) as error:
                factores.add_error(None, str(error))
            else:
                messages.success(
                    request,
                    'Calificación grabada y registrada en la auditoría.')
                return redirect(
                    'calificaciones:detalle', pk=calificacion.pk)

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
    puede_confirmar = contenido is not None and existente is None

    return render(request, PLANTILLAS + 'paso3.html', {
        'datos': datos.cleaned_data,
        'valor_historico': (
            normalizar_monto(valor_historico) if valor_historico else None),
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
        'revision': (signing.dumps(contenido, salt=SAL_REVISION)
                     if puede_confirmar else ''),
        'ocultos': _ocultos(request, *CAMPOS_PASO_1, 'm')
        + ([('base_montos', base)] if base else []),
        'pasos': _pasos(3, datos.cleaned_data['metodo']),
    })


def _grabar(request, datos, montos, factores):
    limpio = datos.cleaned_data
    return crear_calificacion(
        usuario=request.user,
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
