"""Validación única de montos y factores (CAL-02, CAL-04, CAL-05).

La usan el cálculo y, más adelante, el ingreso, la edición y la carga
CSV. No depende de vistas, formularios ni modelos.

Una columna que no se entrega vale 0 (C11 p.12). Un valor entregado pero
vacío es un error. Los supuestos están en D-16, D-17 y D-22
(docs/02_dudas_y_decisiones.md).
"""
import re
from decimal import Context, Decimal, localcontext

from . import reglas

COLUMNAS = range(reglas.PRIMERA_COLUMNA, reglas.ULTIMA_COLUMNA + 1)
COLUMNAS_SUMA = range(
    reglas.PRIMERA_COLUMNA, reglas.ULTIMA_COLUMNA_SUMA + 1)

# Precisión holgada y explícita, ajena al contexto global de Decimal.
CONTEXTO = Context(prec=60)

# Dígitos ASCII, con coma o punto decimal (C12 p.11). No admite separador
# de miles, exponente, NaN ni infinito.
_NUMERO = re.compile(r'-?[0-9]+(?:[.,][0-9]+)?')
_ENTERO = re.compile(r'[0-9]{1,10}')
# D-22: un separador seguido de exactamente 3 cifras. Solo para montos.
_AMBIGUO = re.compile(
    r'-?([0-9]+)[.,]([0-9]{%d})' % reglas.CIFRAS_AMBIGUAS)

_CERO = Decimal(0).scaleb(-reglas.FACTOR_DECIMALES)


class ErrorValidacion(ValueError):
    """Datos rechazados.

    `errores` asocia cada columna con su mensaje, para marcar el campo.
    Queda vacío si el problema es del conjunto (por ejemplo, la suma).
    """

    def __init__(self, mensaje, errores=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.errores = dict(errores or {})


def formatear(valor):
    """Decimal con 8 decimales y coma, como en los mensajes del HDU."""
    return f'{valor:.{reglas.FACTOR_DECIMALES}f}'.replace('.', ',')


def texto_monto(valor):
    """Monto grabado como texto que vuelve a leerse igual (D-22)."""
    texto = f'{valor:f}'
    if '.' in texto:
        texto = texto.rstrip('0').rstrip('.')
    entero, _, decimales = texto.partition('.')
    if len(decimales) == reglas.CIFRAS_AMBIGUAS:
        decimales += '0'
    return f'{entero},{decimales}' if decimales else entero


def _rechazar_ambiguo(texto):
    coincidencia = _AMBIGUO.fullmatch(texto)
    if coincidencia:
        entero, cifras = coincidencia.groups()
        raise ValueError(
            f'«{texto}» es ambiguo. Si son miles, escriba {entero}{cifras};'
            f' si son decimales, escriba {entero},{cifras}0.')


def _a_decimal(valor, es_monto=False):
    """Convierte texto, entero o Decimal. Nunca float.

    `es_monto` aplica la regla D-22 al texto escrito por una persona; un
    Decimal ya interpretado no se vuelve a juzgar.
    """
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            raise ValueError('Falta el valor.')
        if not _NUMERO.fullmatch(texto):
            raise ValueError(
                'No es un número válido (sin separador de miles).')
        if es_monto:
            _rechazar_ambiguo(texto)
        return Decimal(texto.replace(',', '.'))
    if isinstance(valor, bool) or not isinstance(valor, (int, Decimal)):
        raise ValueError(
            'Tipo no admitido: use texto, entero o Decimal, nunca float.')
    numero = Decimal(valor)
    if not numero.is_finite():
        raise ValueError('No es un número válido.')
    return numero


def _normalizar_valor(valor, digitos, decimales, es_monto=False):
    """Valor no negativo que cabe en NUMERIC(digitos, decimales)."""
    numero = _a_decimal(valor, es_monto)
    if numero < 0:
        raise ValueError('No puede ser negativo.')
    limite = Decimal(1).scaleb(digitos - decimales)
    if numero >= limite:
        raise ValueError(f'Debe ser menor que {limite:f}.')
    ajustado = numero.quantize(Decimal(1).scaleb(-decimales))
    if ajustado != numero:
        raise ValueError(f'Admite como máximo {decimales} decimales.')
    # copy_abs evita devolver «-0».
    return ajustado.copy_abs()


def _normalizar(valores, nombre, digitos, decimales, es_monto=False):
    """Devuelve las 30 columnas (8 a 37) o informa todos los errores."""
    errores = {}
    resultado = dict.fromkeys(COLUMNAS, _CERO)
    with localcontext(CONTEXTO):
        for columna, valor in valores.items():
            if type(columna) is not int or columna not in COLUMNAS:
                errores[columna] = (
                    f'Columna fuera del rango {reglas.PRIMERA_COLUMNA}'
                    f' a {reglas.ULTIMA_COLUMNA}.')
                continue
            try:
                resultado[columna] = _normalizar_valor(
                    valor, digitos, decimales, es_monto)
            except ValueError as error:
                errores[columna] = str(error)
    if errores:
        detalle = ' '.join(
            f'Columna {columna}: {texto}'
            for columna, texto in errores.items())
        raise ErrorValidacion(f'Hay {nombre} no válidos. {detalle}', errores)
    return resultado


def normalizar_montos(montos):
    """Montos {columna: valor} validados, como Decimal."""
    return _normalizar(
        montos, 'montos', reglas.MONTO_DIGITOS, reglas.MONTO_DECIMALES,
        es_monto=True)


def normalizar_monto(valor):
    """Un monto suelto (valor histórico). Lanza `ValueError`."""
    with localcontext(CONTEXTO):
        return _normalizar_valor(
            valor, reglas.MONTO_DIGITOS, reglas.MONTO_DECIMALES,
            es_monto=True)


def _entero(valor):
    texto = str(valor).strip()
    if isinstance(valor, (bool, float)) or not _ENTERO.fullmatch(texto):
        raise ValueError('Escriba un número entero, sin puntos ni comas.')
    return int(texto)


def validar_ejercicio(valor):
    """Año de 4 cifras (provisional, D-16). Lanza `ValueError`."""
    ejercicio = _entero(valor)
    if not reglas.EJERCICIO_MINIMO <= ejercicio <= reglas.EJERCICIO_MAXIMO:
        raise ValueError('Escriba el año con 4 cifras.')
    return ejercicio


def validar_secuencia(valor):
    """Entero mayor que 10000 (D-06). Lanza `ValueError`."""
    secuencia = _entero(valor)
    if secuencia <= reglas.SECUENCIA_MAYOR_QUE:
        raise ValueError(
            f'La secuencia debe ser mayor que {reglas.SECUENCIA_MAYOR_QUE}.')
    if secuencia > reglas.SECUENCIA_MAXIMA:
        raise ValueError('La secuencia es demasiado grande.')
    return secuencia


def normalizar_factores(factores):
    """Factores {columna: valor} con formato válido, sin revisar la suma."""
    return _normalizar(
        factores, 'factores', reglas.FACTOR_DIGITOS, reglas.FACTOR_DECIMALES)


def suma_8_19(valores):
    """Suma exacta de las columnas 8 a 19; las ausentes valen 0."""
    with localcontext(CONTEXTO):
        return sum(
            (valores.get(columna, _CERO) for columna in COLUMNAS_SUMA), _CERO)


def validar_factores(factores):
    """Regla para grabar factores, calculados o ingresados a mano.

    Devuelve las 30 columnas. Rechaza formato inválido y una suma 8 a 19
    mayor que 1, sin ninguna tolerancia (C11 p.7, p.13).
    """
    resultado = normalizar_factores(factores)
    suma = suma_8_19(resultado)
    if suma > reglas.SUMA_MAXIMA:
        raise ErrorValidacion(
            f'La suma de los factores {reglas.PRIMERA_COLUMNA} a'
            f' {reglas.ULTIMA_COLUMNA_SUMA} es {formatear(suma)};'
            f' no puede superar {reglas.SUMA_MAXIMA}.')
    return resultado
