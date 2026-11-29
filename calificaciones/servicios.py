"""Única puerta de escritura de las calificaciones (AUDP-02).

Cada operación verifica el permiso, valida en el servidor, escribe y registra
la auditoría dentro de la misma transacción. Las vistas, y más adelante la
carga CSV, no escriben calificaciones por su cuenta.
"""
import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from auditoria.models import Auditoria
from auditoria.servicios import registrar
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

    datos = {
        'fecha_pago': fecha_pago or None,
        'numero_dividendo': (numero_dividendo or '').strip(),
        'valor_historico': None,
        'descripcion': (descripcion or '').strip(),
    }
    numeros = {}
    for campo, valor, funcion in (
            ('ejercicio', ejercicio, validar_ejercicio),
            ('secuencia', secuencia, validar_secuencia)):
        try:
            numeros[campo] = funcion(valor)
        except ValueError as error:
            errores[campo] = str(error)
    if valor_historico not in (None, ''):
        try:
            datos['valor_historico'] = normalizar_monto(valor_historico)
        except ValueError as error:
            errores['valor_historico'] = str(error)
    maximo = Calificacion._meta.get_field('numero_dividendo').max_length
    if len(datos['numero_dividendo']) > maximo:
        errores['numero_dividendo'] = f'Admite hasta {maximo} caracteres.'
    if errores:
        raise ErrorIngreso(errores)
    return instrumento, corredora, numeros, datos


def crear_calificacion(
        *, usuario, instrumento_id, corredora_id, ejercicio, secuencia,
        factores, montos=None, fecha_pago=None, numero_dividendo='',
        valor_historico=None, descripcion=''):
    """Crea una calificación manual con sus 30 detalles y su auditoría.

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

    montos_validos = None
    if montos is not None:
        montos_validos = normalizar_montos(montos)
        # Exige un divisor distinto de 0 y factores representables.
        calcular_factores(montos_validos)
    factores_validos = validar_factores(factores)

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
                fuente=Calificacion.Fuente.MANUAL, **datos)
            DetalleFactor.objects.bulk_create(
                DetalleFactor(
                    calificacion=calificacion, columna=columna,
                    monto=(None if montos_validos is None
                           else montos_validos[columna]),
                    factor=factores_validos[columna])
                for columna in COLUMNAS)
            registrar(
                usuario=usuario, accion=Auditoria.Accion.CREAR,
                fuente=Calificacion.Fuente.MANUAL, calificacion=calificacion)
    except IntegrityError as error:
        # Otra transacción grabó lo mismo entre la comprobación y la escritura.
        if RESTRICCION_UNICA not in str(error):
            raise
        raise CalificacionDuplicada(
            buscar_activa(corredora=corredora, **clave)) from error
    return calificacion
