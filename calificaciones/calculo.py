"""Cálculo único de factores (CAL-01 a CAL-03, CAL-05).

factor(n) = monto(n) / suma(montos 8 a 19), para n de 8 a 37 (C11 p.13).

Funciones puras con Decimal, sin vistas, formularios ni base de datos.
Ingreso, edición y carga CSV deben usar este módulo y no repetir la
fórmula.
"""
from decimal import Decimal, localcontext

from . import reglas
from .validaciones import (
    CONTEXTO, ErrorValidacion, normalizar_montos, suma_8_19)

_UNIDAD_FACTOR = Decimal(1).scaleb(-reglas.FACTOR_DECIMALES)


class DivisorCero(ErrorValidacion):
    """Los montos de las columnas 8 a 19 suman 0: no se calcula."""


def calcular_factores(montos):
    """Calcula los factores 8 a 37 a partir de {columna: monto}.

    Devuelve las 30 columnas como Decimal de 8 decimales, para que el
    usuario las revise (C11 p.12). No aprueba la grabación: antes de
    grabar hay que llamar a `validaciones.validar_factores`, porque el
    redondeo puede dejar la suma 8 a 19 en 1,00000001 (C11 p.14, D-05).

    Lanza `ErrorValidacion` si un monto no es válido o un factor no cabe
    en NUMERIC(12,8), y `DivisorCero` si no hay con qué dividir.
    """
    validos = normalizar_montos(montos)
    divisor = suma_8_19(validos)
    if divisor == 0:
        raise DivisorCero(
            f'Los montos de las columnas {reglas.PRIMERA_COLUMNA} a'
            f' {reglas.ULTIMA_COLUMNA_SUMA} suman 0: no se pueden'
            ' calcular los factores.')

    limite = Decimal(1).scaleb(
        reglas.FACTOR_DIGITOS - reglas.FACTOR_DECIMALES)
    factores = {}
    errores = {}
    with localcontext(CONTEXTO):
        for columna, monto in validos.items():
            # Único punto de redondeo. Regla provisional (D-05).
            factor = (monto / divisor).quantize(
                _UNIDAD_FACTOR, rounding=reglas.REDONDEO_FACTOR)
            if factor >= limite:
                errores[columna] = (
                    f'El factor calculado debe ser menor que {limite:f}.')
            factores[columna] = factor
    if errores:
        columnas = ', '.join(str(columna) for columna in errores)
        raise ErrorValidacion(
            f'Factores fuera de rango en las columnas: {columnas}.', errores)
    return factores


def referencia_de_calculo(montos):
    """Factores que da el cálculo para los montos de un registro.

    `montos` es {columna: Decimal o None}. Devuelve None si no hay con qué
    calcular (factores ingresados directamente).
    """
    presentes = {
        columna: monto for columna, monto in montos.items()
        if monto is not None}
    if not presentes:
        return None
    try:
        return calcular_factores(presentes)
    except ErrorValidacion:
        return None


def columnas_ajustadas(calculados, factores):
    """Columnas cuyo factor difiere del calculado. Ausente vale 0."""
    return sorted(
        columna for columna in calculados
        if factores.get(columna, Decimal(0)) != calculados[columna])
