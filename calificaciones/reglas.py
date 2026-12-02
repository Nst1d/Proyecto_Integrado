"""Constantes de las reglas respaldadas por las fuentes del proyecto."""
from decimal import ROUND_HALF_UP, Decimal

# D-06: la secuencia debe ser mayor que este valor (C11 p.12; informe EVA 2 §7.1).
# La secuencia de la Bolsa sigue en duda: ver docs/02_dudas_y_decisiones.md.
SECUENCIA_MAYOR_QUE = 10000

# Columnas con monto y factor (C11 p.12).
PRIMERA_COLUMNA = 8
ULTIMA_COLUMNA = 37

# Columnas cuya suma de factores no puede superar 1 (C11 p.7, p.13).
ULTIMA_COLUMNA_SUMA = 19

# Máximo de esa suma, sin tolerancia (C11 p.7, p.13).
SUMA_MAXIMA = Decimal('1')

# NUMERIC(12,8) para factores (C11 p.14).
FACTOR_DIGITOS = 12
FACTOR_DECIMALES = 8

# PROVISIONAL (D-05): pendiente de validación del profesor. C11 p.14 usa
# ROUND_HALF_UP solo en un ejemplo de otro dominio y pide definir la regla
# con el docente.
REDONDEO_FACTOR = ROUND_HALF_UP

# Precisión provisional de montos y valor histórico (D-17, sin definir).
# Es amplia para no redondear valores al guardarlos.
MONTO_DIGITOS = 24
MONTO_DECIMALES = 8

# PROVISIONAL (D-22): en montos, un separador seguido de exactamente estas
# cifras se rechaza, porque «192.770» podría querer decir 192770.
CIFRAS_AMBIGUAS = 3

# PROVISIONAL (D-16): el ejercicio es un año escrito con 4 cifras.
EJERCICIO_MINIMO = 1000
EJERCICIO_MAXIMO = 9999

# Límite de la columna entera de la base.
SECUENCIA_MAXIMA = 2147483647
