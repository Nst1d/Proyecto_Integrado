"""Única puerta de escritura de las calificaciones (AUDP-02).

Cada operación verifica el permiso, valida en el servidor, escribe y registra
la auditoría dentro de la misma transacción. Las vistas, y más adelante la
carga CSV, no escriben calificaciones por su cuenta.
"""
import hashlib
import json
import uuid
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from auditoria.models import Auditoria
from auditoria.servicios import capturar, registrar
from cuentas.models import Corredora
from cuentas.permisos import puede_administrar

from .calculo import calcular_factores
from .models import Calificacion, DetalleFactor, EventoCapital, Instrumento
from .validaciones import (
    COLUMNAS, normalizar_monto, normalizar_montos, validar_ejercicio,
    validar_factores, validar_secuencia)

# Nombre de la restricción que impide dos calificaciones activas iguales.
RESTRICCION_UNICA = 'calificacion_activa_unica'


class ErrorIngreso(ValueError):
    """Datos rechazados. `campos` asocia cada campo con su mensaje."""

    def __init__(self, campos):
        super().__init__(' '.join(campos.values()))
        self.campos = campos


class CalificacionDuplicada(Exception):
    """Ya hay una calificación activa para ese evento y corredora."""

    MENSAJE = (
        'Ya existe una calificación activa para este instrumento, ejercicio,'
        ' secuencia y corredora. No se grabó nada.')

    def __init__(self, existente=None):
        super().__init__(self.MENSAJE)
        self.existente = existente


class ConflictoEdicion(Exception):
    """El registro cambió desde que la persona lo abrió."""

    MENSAJE = (
        'La calificación cambió desde que la abrió. No se grabó nada: vuelva'
        ' a cargarla y revise los datos actuales.')

    def __init__(self):
        super().__init__(self.MENSAJE)


class SinCambios(Exception):
    MENSAJE = 'No hay cambios respecto de lo guardado. No se grabó nada.'

    def __init__(self):
        super().__init__(self.MENSAJE)


class CalificacionNoDisponible(Exception):
    """No existe o ya fue eliminada."""


def motivo_de_proteccion(calificacion):
    """Por qué no se puede modificar ni eliminar, o None si se puede."""
    if (calificacion.origen != Calificacion.Origen.CORREDORA
            or calificacion.corredora is None):
        return ('Los registros de la Bolsa no se modifican ni se eliminan'
                ' (D-03).')
    if not calificacion.corredora.activa:
        return 'La corredora de este registro está inactiva.'
    return None


def detalles_de(calificacion):
    """{columna: (monto o None, factor)} de lo grabado."""
    return {
        columna: (monto, factor) for columna, monto, factor in
        calificacion.detalles.values_list('columna', 'monto', 'factor')}


def version_de(calificacion):
    """Huella del estado grabado, para detectar cambios ajenos."""
    def texto(valor):
        return None if valor is None else str(valor)

    estado = [
        calificacion.activa,
        calificacion.modificada_en.isoformat(),
        texto(calificacion.fecha_pago),
        calificacion.numero_dividendo,
        texto(calificacion.valor_historico),
        calificacion.descripcion,
        [[columna, texto(monto), texto(factor)]
         for columna, (monto, factor)
         in sorted(detalles_de(calificacion).items())],
    ]
    return hashlib.sha256(json.dumps(estado).encode()).hexdigest()


def buscar_activa(instrumento, ejercicio, secuencia, corredora):
    """La calificación activa de ese evento y corredora, o None."""
    return Calificacion.objects.filter(
        evento__instrumento=instrumento, evento__ejercicio=ejercicio,
        evento__secuencia=secuencia, corredora=corredora,
        activa=True).first()


def _buscar_por_id(consulta, valor):
    try:
        return consulta.filter(pk=uuid.UUID(str(valor))).first()
    except (ValueError, ValidationError):
        return None


def _antecedentes(instrumento_id, corredora_id, ejercicio, secuencia,
                  fecha_pago, numero_dividendo, valor_historico, descripcion):
    """Valida los datos del paso 1 e informa todos los errores juntos."""
    errores = {}
    instrumento = _buscar_por_id(
        Instrumento.objects.filter(activo=True), instrumento_id)
    if instrumento is None:
        errores['instrumento'] = 'Seleccione un instrumento disponible.'
    # D-03: siempre una corredora activa; los registros de Bolsa no se crean.
    corredora = _buscar_por_id(
        Corredora.objects.filter(activa=True), corredora_id)
    if corredora is None:
        errores['corredora'] = 'Seleccione una corredora activa.'

    numeros = {}
    for campo, valor, funcion in (
            ('ejercicio', ejercicio, validar_ejercicio),
            ('secuencia', secuencia, validar_secuencia)):
        try:
            numeros[campo] = funcion(valor)
        except ValueError as error:
            errores[campo] = str(error)
    datos = _datos_libres(
        errores, fecha_pago, numero_dividendo, valor_historico, descripcion)
    if errores:
        raise ErrorIngreso(errores)
    return instrumento, corredora, numeros, datos


def _datos_libres(errores, fecha_pago, numero_dividendo, valor_historico,
                  descripcion):
    """Antecedentes que no identifican la calificación (D-07)."""
    datos = {
        'fecha_pago': fecha_pago or None,
        'numero_dividendo': (numero_dividendo or '').strip(),
        'valor_historico': None,
        'descripcion': (descripcion or '').strip(),
    }
    if valor_historico not in (None, ''):
        try:
            datos['valor_historico'] = normalizar_monto(valor_historico)
        except ValueError as error:
            errores['valor_historico'] = str(error)
    maximo = Calificacion._meta.get_field('numero_dividendo').max_length
    if len(datos['numero_dividendo']) > maximo:
        errores['numero_dividendo'] = f'Admite hasta {maximo} caracteres.'
    return datos


def _validar_valores(montos, factores):
    """Misma validación para ingresar y modificar (CAL-05)."""
    montos_validos = None
    if montos is not None:
        montos_validos = normalizar_montos(montos)
        # Exige un divisor distinto de 0 y factores representables.
        calcular_factores(montos_validos)
    return montos_validos, validar_factores(factores)


def crear_calificacion(
        *, usuario, instrumento_id, corredora_id, ejercicio, secuencia,
        factores, montos=None, fecha_pago=None, numero_dividendo='',
        valor_historico=None, descripcion='', referencia_archivo=''):
    """Crea una calificación con sus 30 detalles y su auditoría.

    Con `referencia_archivo` (carga CSV) la fuente es «Archivo»; sin ella,
    «Manual».

    `montos` {columna: valor} o None si los factores se ingresan directamente.
    `factores` {columna: valor} son los revisados por la persona: pueden
    diferir del cálculo (ajuste), pero siempre se validan aquí.

    Lanza `PermissionDenied`, `ErrorIngreso`,
    `validaciones.ErrorValidacion` (montos o factores) o
    `CalificacionDuplicada`. Si algo falla, no queda nada grabado.
    """
    if not puede_administrar(usuario):
        raise PermissionDenied('Solo el Administrador ingresa calificaciones.')
    instrumento, corredora, numeros, datos = _antecedentes(
        instrumento_id, corredora_id, ejercicio, secuencia, fecha_pago,
        numero_dividendo, valor_historico, descripcion)

    montos_validos, factores_validos = _validar_valores(montos, factores)

    fuente = _fuente(referencia_archivo)
    clave = {'instrumento': instrumento, **numeros}
    try:
        with transaction.atomic():
            existente = buscar_activa(corredora=corredora, **clave)
            if existente:
                raise CalificacionDuplicada(existente)
            evento, _ = EventoCapital.objects.get_or_create(**clave)
            calificacion = Calificacion.objects.create(
                evento=evento, corredora=corredora,
                origen=Calificacion.Origen.CORREDORA,
                fuente=fuente, **datos)
            DetalleFactor.objects.bulk_create(
                DetalleFactor(
                    calificacion=calificacion, columna=columna,
                    monto=(None if montos_validos is None
                           else montos_validos[columna]),
                    factor=factores_validos[columna])
                for columna in COLUMNAS)
            registrar(
                usuario=usuario, accion=Auditoria.Accion.CREAR,
                fuente=fuente, calificacion=calificacion,
                referencia_archivo=referencia_archivo)
    except IntegrityError as error:
        # Otra transacción grabó lo mismo entre la comprobación y la escritura.
        if RESTRICCION_UNICA not in str(error):
            raise
        raise CalificacionDuplicada(
            buscar_activa(corredora=corredora, **clave)) from error
    return calificacion


def _fuente(referencia_archivo):
    return (Calificacion.Fuente.ARCHIVO if referencia_archivo
            else Calificacion.Fuente.MANUAL)


def _diferencias(calificacion, datos, montos, factores):
    """(detalles cambiados, detalles nuevos, si hay algún cambio real)."""
    existentes = {d.columna: d for d in calificacion.detalles.all()}
    sin_monto = all(d.monto is None for d in existentes.values())
    nuevos, cambiados = [], []
    for columna in COLUMNAS:
        monto = None if montos is None else montos[columna]
        factor = factores[columna]
        detalle = existentes.get(columna)
        if detalle is None:
            nuevos.append(DetalleFactor(
                calificacion=calificacion, columna=columna,
                monto=monto, factor=factor))
        elif (detalle.monto, detalle.factor) != (monto, factor):
            detalle.monto, detalle.factor = monto, factor
            cambiados.append(detalle)
    # Completar con ceros una columna que no estaba no es un cambio.
    vacio = None if sin_monto else Decimal(0)
    completa = [
        d for d in nuevos if (d.monto, d.factor) != (vacio, Decimal(0))]
    hay = bool(cambiados or completa or any(
        getattr(calificacion, campo) != valor
        for campo, valor in datos.items()))
    return cambiados, nuevos, hay


def hay_cambios(calificacion, datos, montos, factores):
    """Si grabar estos valores cambiaría algo. No escribe ni los valida.

    Modifica los detalles en memoria: usar un objeto que no se vaya a grabar.
    """
    return _diferencias(calificacion, datos, montos, factores)[2]


def _bloquear(calificacion_id, version):
    """Bloquea la fila hasta el fin de la transacción y comprueba que se pueda
    escribir sobre ella y que siga como la vio la persona."""
    calificacion = _buscar_por_id(
        Calificacion.objects.select_for_update(of=('self',))
        .select_related('evento__instrumento', 'corredora')
        .filter(activa=True), calificacion_id)
    if calificacion is None:
        raise CalificacionNoDisponible(
            'La calificación no existe o ya fue eliminada.')
    motivo = motivo_de_proteccion(calificacion)
    if motivo:
        raise PermissionDenied(motivo)
    if version != version_de(calificacion):
        raise ConflictoEdicion
    return calificacion


def modificar_calificacion(
        *, usuario, calificacion_id, version, factores, montos=None,
        fecha_pago=None, numero_dividendo='', valor_historico=None,
        descripcion='', referencia_archivo=''):
    """Modifica montos, factores y antecedentes libres, con su auditoría.

    Con `referencia_archivo` (carga CSV) la calificación pasa a fuente
    «Archivo»; la auditoría conserva la anterior.

    No recibe los campos que identifican la calificación (D-07): corredora,
    instrumento (y su mercado), ejercicio y secuencia. Los datos editables son
    propios de la calificación, no del evento compartido.

    `version` es `version_de()` del registro que la persona revisó. Lanza
    `PermissionDenied`, `CalificacionNoDisponible`, `ConflictoEdicion`,
    `SinCambios`, `ErrorIngreso` o `validaciones.ErrorValidacion`. Si algo
    falla, no cambia nada.
    """
    if not puede_administrar(usuario):
        raise PermissionDenied(
            'Solo el Administrador modifica calificaciones.')
    errores = {}
    datos = _datos_libres(
        errores, fecha_pago, numero_dividendo, valor_historico, descripcion)
    if errores:
        raise ErrorIngreso(errores)
    montos_validos, factores_validos = _validar_valores(montos, factores)

    with transaction.atomic():
        calificacion = _bloquear(calificacion_id, version)
        cambiados, nuevos, hay = _diferencias(
            calificacion, datos, montos_validos, factores_validos)
        if not hay:
            raise SinCambios

        antes = capturar(calificacion)
        DetalleFactor.objects.bulk_update(cambiados, ['monto', 'factor'])
        DetalleFactor.objects.bulk_create(nuevos)
        for campo, valor in datos.items():
            setattr(calificacion, campo, valor)
        campos = [*datos, 'modificada_en']
        if referencia_archivo:
            calificacion.fuente = _fuente(referencia_archivo)
            campos.append('fuente')
        calificacion.save(update_fields=campos)
        registrar(
            usuario=usuario, accion=Auditoria.Accion.MODIFICAR,
            fuente=_fuente(referencia_archivo), calificacion=calificacion,
            anterior=antes, referencia_archivo=referencia_archivo)
    return calificacion


def eliminar_calificacion(*, usuario, calificacion_id, version):
    """Eliminación lógica (C12 p.7): deja la calificación inactiva.

    Conserva el registro y sus factores. Mismas excepciones y garantías que
    `modificar_calificacion`.
    """
    if not puede_administrar(usuario):
        raise PermissionDenied('Solo el Administrador elimina calificaciones.')
    with transaction.atomic():
        calificacion = _bloquear(calificacion_id, version)
        antes = capturar(calificacion)
        calificacion.activa = False
        calificacion.save(update_fields=['activa', 'modificada_en'])
        registrar(
            usuario=usuario, accion=Auditoria.Accion.ELIMINAR,
            fuente=Calificacion.Fuente.MANUAL, calificacion=calificacion,
            anterior=antes)
    return calificacion
