"""Pruebas del cálculo y la validación de factores. No usan base de datos.

Referencias: HU-03, HU-04, CAL-01 a CAL-06, UT01 a UT03.
"""
import subprocess
import sys
from decimal import ROUND_DOWN, Decimal, localcontext

from django.conf import settings
from django.test import SimpleTestCase, tag

from calificaciones.calculo import DivisorCero, calcular_factores
from calificaciones.validaciones import (
    ErrorValidacion, formatear, normalizar_montos, suma_8_19,
    validar_factores)

D = Decimal

# Ejemplo del HDU (C11 p.15). El material escribe 192.770.580; aquí los
# miles van sin separador.
MONTOS_HDU = {
    8: '192770580',
    9: '64161878',
    10: '0',
    11: '111812860',
    25: '71298705',
    30: '15837333',
}

# Montos ficticios cuyos factores redondeados son los de C11 p.14:
# 0,22202487 + 0,60390764 + 0,17406750 = 1,00000001.
MONTOS_EXCEDE = {8: '222024865', 9: '603907635', 10: '174067500'}


@tag('sin_bd')
class EjemploHDUTests(SimpleTestCase):
    def test_factores_publicados(self):
        factores = calcular_factores(MONTOS_HDU)
        for columna, esperado in (
                (8, '0.52277431'), (9, '0.17400052'),
                (10, '0.00000000'), (11, '0.30322517')):
            with self.subTest(columna=columna):
                self.assertEqual(f'{factores[columna]:f}', esperado)

    def test_columnas_25_y_30_que_el_material_deja_como_ejercicio(self):
        factores = calcular_factores(MONTOS_HDU)
        self.assertEqual(str(factores[25]), '0.19335488')
        self.assertEqual(str(factores[30]), '0.04294924')

    def test_coincide_con_un_calculo_independiente_con_enteros(self):
        divisor = 368745318
        factores = calcular_factores(MONTOS_HDU)
        for columna, monto in MONTOS_HDU.items():
            with self.subTest(columna=columna):
                # Mitad hacia arriba usando solo aritmética entera.
                entero = (2 * int(monto) * 10 ** 8 + divisor) // (2 * divisor)
                self.assertEqual(factores[columna], D(entero).scaleb(-8))

    def test_divisor_y_suma(self):
        montos = normalizar_montos(MONTOS_HDU)
        self.assertEqual(suma_8_19(montos), D('368745318'))
        factores = calcular_factores(MONTOS_HDU)
        self.assertEqual(str(suma_8_19(factores)), '1.00000000')
        validar_factores(factores)


@tag('sin_bd')
class FormulaTests(SimpleTestCase):
    def test_ut01_sesenta_y_cuarenta(self):
        factores = calcular_factores({8: 60, 9: 40})
        self.assertEqual(str(factores[8]), '0.60000000')
        self.assertEqual(str(factores[9]), '0.40000000')

    def test_entrega_las_30_columnas_con_8_decimales(self):
        factores = calcular_factores({8: 1})
        self.assertEqual(list(factores), list(range(8, 38)))
        for factor in factores.values():
            self.assertIs(type(factor), Decimal)
            self.assertEqual(factor.as_tuple().exponent, -8)

    def test_columnas_20_a_37_no_entran_en_el_divisor(self):
        factores = calcular_factores({19: 50, 20: 100, 37: 25})
        self.assertEqual(factores[19], D('1'))
        self.assertEqual(factores[20], D('2'))
        self.assertEqual(factores[37], D('0.5'))

    def test_mitad_exacta_sube(self):
        # 1 / 200000000 = 0,000000005 (regla provisional, D-05).
        factores = calcular_factores({8: 199999999, 9: 1, 20: 1})
        self.assertEqual(f'{factores[20]:f}', '0.00000001')

    def test_texto_entero_y_decimal_dan_lo_mismo(self):
        esperado = calcular_factores({8: 60, 9: 40})
        for montos in ({8: '60', 9: '40'}, {8: D('60'), 9: D('40.00')},
                       {8: ' 60,0 ', 9: '40.00000000'}):
            with self.subTest(montos=montos):
                self.assertEqual(calcular_factores(montos), esperado)

    def test_coma_y_punto_decimal(self):
        self.assertEqual(
            calcular_factores({8: '0,5', 9: '0.5'})[8], D('0.5'))

    def test_no_modifica_la_entrada(self):
        montos = {8: '60', 9: '40'}
        calcular_factores(montos)
        self.assertEqual(montos, {8: '60', 9: '40'})

    def test_no_depende_del_contexto_global_de_decimal(self):
        with localcontext() as contexto:
            contexto.prec = 3
            contexto.rounding = ROUND_DOWN
            factores = calcular_factores(MONTOS_HDU)
            suma = suma_8_19(factores)
        self.assertEqual(str(factores[9]), '0.17400052')
        self.assertEqual(str(suma), '1.00000000')

    def test_monto_maximo_admitido(self):
        maximo = '9999999999999999.99999999'
        factores = calcular_factores({8: maximo, 9: maximo})
        self.assertEqual(factores[8], D('0.5'))

    def test_monto_minimo(self):
        factores = calcular_factores({8: '0.00000001'})
        self.assertEqual(factores[8], D('1'))


@tag('sin_bd')
class DivisorCeroTests(SimpleTestCase):
    def test_ut02_no_calcula(self):
        for montos in ({}, {8: 0, 19: '0.00000000'}, {20: 100, 37: 5},
                       {8: '-0'}):
            with self.subTest(montos=montos):
                with self.assertRaisesMessage(DivisorCero, 'suman 0'):
                    calcular_factores(montos)


@tag('sin_bd')
class ValoresInvalidosTests(SimpleTestCase):
    def rechaza(self, funcion, valor, mensaje):
        with self.assertRaises(ErrorValidacion) as contexto:
            funcion({8: '1', 9: valor})
        self.assertEqual(list(contexto.exception.errores), [9])
        self.assertIn(mensaje, contexto.exception.errores[9])

    def test_tipos_no_admitidos(self):
        for valor in (0.1, 1.0, float('nan'), True, None, [1], b'1'):
            for funcion in (calcular_factores, validar_factores):
                with self.subTest(valor=valor, funcion=funcion.__name__):
                    self.rechaza(funcion, valor, 'Tipo no admitido')

    def test_texto_no_numerico(self):
        for valor in ('abc', '1e5', 'NaN', 'Infinity', '1_000', '+1', '.5',
                      '5.', '1 000', '192.770.580', '1.000,50', '$100', '١'):
            for funcion in (calcular_factores, validar_factores):
                with self.subTest(valor=valor, funcion=funcion.__name__):
                    self.rechaza(funcion, valor, 'No es un número válido')

    def test_valor_vacio(self):
        for valor in ('', '   '):
            with self.subTest(valor=valor):
                self.rechaza(calcular_factores, valor, 'Falta el valor')

    def test_decimal_no_finito(self):
        for valor in (D('NaN'), D('sNaN'), D('Infinity'), D('-Infinity')):
            with self.subTest(valor=str(valor)):
                self.rechaza(calcular_factores, valor, 'No es un número')

    def test_negativos(self):
        for valor in ('-1', -1, D('-0.00000001')):
            for funcion in (calcular_factores, validar_factores):
                with self.subTest(valor=valor, funcion=funcion.__name__):
                    self.rechaza(funcion, valor, 'negativo')

    def test_mas_de_8_decimales_no_se_redondea_en_silencio(self):
        for funcion in (calcular_factores, validar_factores):
            with self.subTest(funcion=funcion.__name__):
                self.rechaza(funcion, '0.000000001', '8 decimales')

    def test_ceros_sobrantes_si_se_aceptan(self):
        self.assertEqual(
            validar_factores({8: '0.5000000000'})[8], D('0.5'))

    def test_monto_demasiado_grande(self):
        for valor in ('10000000000000000', D('1E+1000000')):
            with self.subTest(valor=str(valor)):
                self.rechaza(calcular_factores, valor, 'menor que')

    def test_columnas_fuera_de_rango(self):
        for columna in (7, 38, 0, -8, '8', 8.0, True):
            for funcion in (calcular_factores, validar_factores):
                with self.subTest(columna=columna, funcion=funcion.__name__):
                    with self.assertRaisesMessage(
                            ErrorValidacion, 'fuera del rango'):
                        funcion({columna: '1'})

    def test_informa_todos_los_campos_con_error(self):
        with self.assertRaises(ErrorValidacion) as contexto:
            calcular_factores({8: 'x', 9: '1', 10: -1, 40: 1})
        self.assertEqual(sorted(contexto.exception.errores), [8, 10, 40])

    def test_factor_calculado_fuera_de_numeric_12_8(self):
        with self.assertRaises(ErrorValidacion) as contexto:
            calcular_factores({8: 1, 20: 10000, 21: 9999})
        self.assertEqual(list(contexto.exception.errores), [20])

    def test_el_redondeo_tambien_puede_salirse_del_rango(self):
        # 9999,999999999 redondea a 10000.
        with self.assertRaises(ErrorValidacion):
            calcular_factores({8: '10', 20: '99999.99999999'})


@tag('sin_bd')
class SumaDeFactoresTests(SimpleTestCase):
    def test_ut03_suma_mayor_que_1(self):
        with self.assertRaisesMessage(ErrorValidacion, '1,10000000'):
            validar_factores({8: '0,60000000', 9: '0,50000000'})

    def test_suma_exactamente_1(self):
        factores = validar_factores({8: '0.6', 19: '0.4'})
        self.assertEqual(suma_8_19(factores), D('1'))

    def test_una_unidad_sobre_el_limite(self):
        with self.assertRaisesMessage(ErrorValidacion, '1,00000001'):
            validar_factores({8: '0.6', 19: '0.40000001'})

    def test_una_unidad_bajo_el_limite(self):
        validar_factores({8: '0.6', 19: '0.39999999'})

    def test_sin_tolerancia(self):
        with self.assertRaisesMessage(ErrorValidacion, '1,00000006'):
            validar_factores({8: '1', 9: '0.00000006'})

    def test_columna_19_cuenta_y_columna_20_no(self):
        validar_factores({8: '1', 20: '1', 37: '9999.99999999'})
        with self.assertRaises(ErrorValidacion):
            validar_factores({8: '1', 19: '0.00000001'})

    def test_las_doce_columnas_se_suman(self):
        for columna in range(9, 20):
            with self.subTest(columna=columna):
                with self.assertRaises(ErrorValidacion):
                    validar_factores({8: '1', columna: '0.00000001'})

    def test_ingreso_directo_devuelve_30_columnas(self):
        factores = validar_factores({})
        self.assertEqual(list(factores), list(range(8, 38)))
        self.assertEqual(suma_8_19(factores), 0)

    def test_redondeo_excede_y_no_se_permite_grabar(self):
        factores = calcular_factores(MONTOS_EXCEDE)
        self.assertEqual(
            [str(factores[c]) for c in (8, 9, 10)],
            ['0.22202487', '0.60390764', '0.17406750'])
        self.assertEqual(formatear(suma_8_19(factores)), '1,00000001')
        with self.assertRaisesMessage(ErrorValidacion, '1,00000001'):
            validar_factores(factores)

    def test_ajuste_manual_permite_revalidar(self):
        factores = calcular_factores(MONTOS_EXCEDE)
        factores[9] -= D('0.00000001')
        validar_factores(factores)


@tag('sin_bd')
class IndependenciaTests(SimpleTestCase):
    def test_el_calculo_no_carga_django(self):
        codigo = (
            'import sys\n'
            'import calificaciones.calculo\n'
            'sys.exit("django" in sys.modules)\n')
        proceso = subprocess.run(
            [sys.executable, '-c', codigo], cwd=settings.BASE_DIR,
            capture_output=True, text=True, timeout=60)
        self.assertEqual(proceso.returncode, 0, proceso.stderr)
