from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

OCHO_DECIMALES = Decimal("0.00000001")
DOS_DECIMALES = Decimal("0.01")
UNO = Decimal("1.00000000")
CERO = Decimal("0.00000000")
COLUMNAS_FACTORES = [f"c{i}" for i in range(8, 38)]
COLUMNAS_DIVISOR = [f"c{i}" for i in range(8, 20)]


def sanear_texto_formula(valor: str) -> str:
    texto = (valor or "").strip()
    if texto and texto[0] in ("=", "+", "-", "@"):
        return "'" + texto
    return texto


def parsear_decimal_estricto(valor, permitir_negativo: bool = False, max_decimales: int | None = None) -> Decimal:
    if isinstance(valor, Decimal):
        dec = valor
    elif isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if isinstance(valor, float):
            raise ValueError("No se permiten valores flotantes binarios; use texto o Decimal.")
        dec = Decimal(str(valor))
    else:
        s = str(valor).strip()
        if not s:
            raise ValueError("Valor numérico vacío.")
        if re.match(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$", s):
            raise ValueError(f"Formato numérico ambiguo con separador de miles: '{s}'.")
        s_norm = s.replace(",", ".")
        try:
            dec = Decimal(s_norm)
        except InvalidOperation as exc:
            raise ValueError(f"Valor numérico inválido: '{s}'.") from exc

    if not dec.is_finite():
        raise ValueError("Valor numérico no finito.")
    if not permitir_negativo and dec < Decimal("0"):
        raise ValueError(f"No se permiten valores negativos: '{dec}'.")
    if max_decimales is not None:
        exponente = dec.as_tuple().exponent
        if isinstance(exponente, int) and exponente < -max_decimales:
            raise ValueError(f"Excede el máximo de {max_decimales} decimales: '{dec}'.")
    return dec


def calcular_factores_desde_montos(montos_por_columna: dict) -> dict[str, Decimal]:
    montos: dict[str, Decimal] = {}
    for col in COLUMNAS_FACTORES:
        raw = montos_por_columna.get(col, "0")
        montos[col] = parsear_decimal_estricto(raw, permitir_negativo=False)

    divisor = sum((montos[col] for col in COLUMNAS_DIVISOR), Decimal("0"))
    if divisor <= Decimal("0"):
        raise ValueError("Divisor cero: la suma de montos de las columnas c8 a c19 debe ser mayor que 0.")

    factores: dict[str, Decimal] = {}
    for col in COLUMNAS_FACTORES:
        idx = col[1:]
        factor = (montos[col] / divisor).quantize(OCHO_DECIMALES, rounding=ROUND_HALF_UP)
        factores[f"f{idx}"] = factor

    validar_suma_factores_8_19(factores)
    return factores


def normalizar_factores_directos(factores_por_columna: dict) -> dict[str, Decimal]:
    factores: dict[str, Decimal] = {}
    for i in range(8, 38):
        raw = factores_por_columna.get(f"c{i}", factores_por_columna.get(f"f{i}", "0.00000000"))
        val = parsear_decimal_estricto(raw, permitir_negativo=False, max_decimales=8)
        factores[f"f{i}"] = val.quantize(OCHO_DECIMALES, rounding=ROUND_HALF_UP)

    validar_suma_factores_8_19(factores)
    return factores


def validar_suma_factores_8_19(factores: dict[str, Decimal]) -> Decimal:
    suma = sum((factores[f"f{i}"] for i in range(8, 20)), CERO).quantize(
        OCHO_DECIMALES, rounding=ROUND_HALF_UP
    )
    if suma > UNO:
        raise ValueError(f"La suma de los factores f8 a f19 ({suma}) supera el máximo permitido de 1,00000000.")
    return suma


def validar_secuencia(secuencia) -> int:
    dec = parsear_decimal_estricto(secuencia, permitir_negativo=False, max_decimales=0)
    valor = int(dec)
    if valor <= 10000:
        raise ValueError(f"Secuencia inválida ({valor}): debe ser mayor a 10.000.")
    return valor
