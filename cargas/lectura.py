"""Lectura y validación del archivo CSV, sin base de datos (CSV-02 a 05).

Usa las mismas funciones de validación y cálculo que el ingreso manual
(CSV-04, CAL-05). Formato y límites provisionales: D-08, D-10, D-15 y D-22.
"""
import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime

from calificaciones.calculo import calcular_factores
from calificaciones.validaciones import (
    COLUMNAS, ErrorValidacion, normalizar_monto, normalizar_montos,
    validar_ejercicio, validar_factores, validar_secuencia)

MONTOS = 'MONTOS'
FACTORES = 'FACTORES'
TIPOS = (MONTOS, FACTORES)

SEPARADOR = ';'
CAMPOS_FIJOS = (
    'tipo', 'mercado', 'instrumento', 'ejercicio', 'secuencia', 'fecha_pago',
    'dividendo', 'valor_historico', 'descripcion')
ENCABEZADO = (*CAMPOS_FIJOS, *(f'c{columna}' for columna in COLUMNAS))

MAXIMO_DIVIDENDO = 50
MAXIMO_DESCRIPCION = 1000
# Un texto que empieza así puede ejecutarse como fórmula en una planilla.
INICIOS_DE_FORMULA = ('=', '+', '-', '@')
_FECHA = re.compile(r'[0-9]{2}-[0-9]{2}-[0-9]{4}')
# Firmas de archivos que no son texto aunque se llamen .csv.
_FIRMAS_BINARIAS = (b'PK\x03\x04', b'\xd0\xcf\x11\xe0', b'%PDF', b'MZ')


class ArchivoRechazado(ValueError):
    """El archivo completo no se puede usar. El mensaje es para la persona."""


@dataclass
class Fila:
    numero: int  # La 1 es el encabezado, como en una planilla.
    datos: dict = field(default_factory=dict)
    errores: list = field(default_factory=list)

    @property
    def llave(self):
        """Identifica el evento, o None si no se pudo leer."""
        partes = tuple(
            self.datos.get(c) for c in ('instrumento', 'ejercicio',
                                        'secuencia'))
        return None if None in partes or '' in partes else partes


def leer_archivo(contenido, tipo, *, maximo_bytes, maximo_filas):
    """Devuelve las filas leídas, válidas o con errores.

    Lanza `ArchivoRechazado` si falla el tamaño, la codificación, la
    estructura o el encabezado.
    """
    if tipo not in TIPOS:
        raise ArchivoRechazado('Elija el tipo de carga: montos o factores.')
    registros = _registros(contenido, maximo_bytes)
    if not registros or tuple(c.strip() for c in registros[0]) != ENCABEZADO:
        raise ArchivoRechazado(
            'El encabezado no corresponde al formato. Deben estar todas las'
            ' columnas, en orden y separadas por punto y coma. Descargue el'
            ' archivo de ejemplo.')
    filas = []
    for numero, celdas in enumerate(registros[1:], start=2):
        if not any(c.strip() for c in celdas):
            continue
        if len(filas) == maximo_filas:
            raise ArchivoRechazado(
                f'El archivo supera el máximo de {maximo_filas} filas.')
        filas.append(_fila(numero, celdas, tipo))
    if not filas:
        raise ArchivoRechazado('El archivo no tiene filas de datos.')
    _marcar_repetidas(filas)
    return filas


def _registros(contenido, maximo_bytes):
    if not contenido:
        raise ArchivoRechazado('El archivo está vacío.')
    if len(contenido) > maximo_bytes:
        raise ArchivoRechazado(mensaje_de_tamano(maximo_bytes))
    if contenido.startswith(_FIRMAS_BINARIAS) or b'\x00' in contenido:
        raise ArchivoRechazado(
            'El archivo no es un CSV de texto. Guárdelo como «CSV UTF-8».')
    try:
        texto = contenido.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ArchivoRechazado(
            'El archivo no está en UTF-8. Guárdelo como «CSV UTF-8».')
    try:
        return list(csv.reader(
            io.StringIO(texto, newline=''), delimiter=SEPARADOR, strict=True))
    except csv.Error:
        raise ArchivoRechazado(
            'El CSV está mal formado: revise las comillas y los saltos de'
            ' línea.')


def mensaje_de_tamano(maximo_bytes):
    return (f'El archivo supera el tamaño máximo de'
            f' {maximo_bytes // 1024} KB.')


def _fila(numero, celdas, tipo):
    fila = Fila(numero)
    if len(celdas) != len(ENCABEZADO):
        fila.errores.append(
            f'La fila tiene {len(celdas)} columnas y deben ser'
            f' {len(ENCABEZADO)}.')
        return fila
    valores = {n: c.strip() for n, c in zip(ENCABEZADO, celdas)}
    datos, errores = fila.datos, fila.errores

    if valores['tipo'].upper() != tipo:
        errores.append(f'tipo: debe decir {tipo}, el tipo elegido al subir.')
    for nombre in ('mercado', 'instrumento'):
        datos[nombre] = valores[nombre].upper()
        if not datos[nombre]:
            errores.append(f'{nombre}: falta el valor.')
    for nombre, funcion in (
            ('ejercicio', validar_ejercicio),
            ('secuencia', validar_secuencia)):
        try:
            datos[nombre] = funcion(valores[nombre])
        except ValueError as error:
            errores.append(f'{nombre}: {error}')

    datos['fecha_pago'] = None
    if valores['fecha_pago']:
        try:
            if not _FECHA.fullmatch(valores['fecha_pago']):
                raise ValueError
            datos['fecha_pago'] = datetime.strptime(
                valores['fecha_pago'], '%d-%m-%Y').date().isoformat()
        except ValueError:
            errores.append(
                'fecha_pago: use una fecha real con formato dd-mm-aaaa.')

    for nombre, maximo in (
            ('dividendo', MAXIMO_DIVIDENDO),
            ('descripcion', MAXIMO_DESCRIPCION)):
        texto = valores[nombre]
        datos[nombre] = texto
        if texto.startswith(INICIOS_DE_FORMULA):
            errores.append(
                f'{nombre}: no puede empezar con =, +, - ni @ (podría'
                ' ejecutarse como fórmula).')
        elif not all(c.isprintable() or c in '\r\n' for c in texto):
            errores.append(f'{nombre}: tiene caracteres no permitidos.')
        elif len(texto) > maximo:
            errores.append(f'{nombre}: admite hasta {maximo} caracteres.')

    datos['valor_historico'] = None
    if valores['valor_historico']:
        try:
            datos['valor_historico'] = _texto(
                normalizar_monto(valores['valor_historico']))
        except ValueError as error:
            errores.append(f'valor_historico: {error}')

    _numeros(fila, valores, tipo)
    return fila


def _numeros(fila, valores, tipo):
    """Montos y factores. Una celda vacía es un error, no un 0 (D-22)."""
    entregados = {columna: valores[f'c{columna}'] for columna in COLUMNAS}
    vacias = [f'c{c}' for c, v in entregados.items() if not v]
    if vacias:
        fila.errores.append(
            f'Faltan valores en {", ".join(vacias)}: escriba 0 si no aplica.')
        return
    try:
        if tipo == MONTOS:
            montos = normalizar_montos(entregados)
            factores = validar_factores(calcular_factores(montos))
        else:
            montos = None
            factores = validar_factores(entregados)
    except ErrorValidacion as error:
        fila.errores.append(error.mensaje)
        return
    fila.datos['montos'] = None if montos is None else {
        str(c): _texto(v) for c, v in montos.items()}
    fila.datos['factores'] = {str(c): _texto(v) for c, v in factores.items()}


def _texto(numero):
    return f'{numero:f}'


def _marcar_repetidas(filas):
    """D-15: todas las repeticiones del mismo evento quedan con error."""
    grupos = {}
    for fila in filas:
        if fila.llave:
            grupos.setdefault(fila.llave, []).append(fila)
    for grupo in grupos.values():
        if len(grupo) > 1:
            numeros = ', '.join(str(f.numero) for f in grupo)
            for fila in grupo:
                fila.errores.append(
                    'El mismo instrumento, ejercicio y secuencia aparece en'
                    f' las filas {numeros}.')
