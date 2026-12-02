"""Formatos de entrada: regla D-22 y datos del paso 1. Sin base de datos."""
from decimal import Decimal

from django.test import SimpleTestCase, tag

from calificaciones.calculo import (
    calcular_factores, columnas_ajustadas, referencia_de_calculo)
from calificaciones.validaciones import (
    ErrorValidacion, normalizar_factores, normalizar_monto,
    normalizar_montos, validar_ejercicio, validar_secuencia)

D = Decimal


@tag('sin_bd')
class MontosAmbiguosTests(SimpleTestCase):
    def test_un_separador_y_tres_cifras_se_rechaza(self):
        for texto in ('192.770', '1,000', '0,125', '1234.567', ' 5.000 ',
                      '-1.000'):
            with self.subTest(texto=texto):
                with self.assertRaisesMessage(ValueError, 'ambiguo'):
                    normalizar_monto(texto)
                with self.assertRaises(ErrorValidacion) as contexto:
                    normalizar_montos({8: texto})
                self.assertEqual(list(contexto.exception.errores), [8])

    def test_el_mensaje_propone_las_dos_escrituras(self):
        with self.assertRaises(ValueError) as contexto:
            normalizar_monto('192.770')
        mensaje = str(contexto.exception)
        self.assertIn('escriba 192770;', mensaje)
        self.assertIn('escriba 192,7700.', mensaje)

    def test_las_escrituras_propuestas_se_aceptan(self):
        self.assertEqual(normalizar_monto('192770'), D('192770'))
        self.assertEqual(normalizar_monto('192,7700'), D('192.77'))

    def test_otros_formatos_se_aceptan_con_coma_o_punto(self):
        for texto, valor in (
                ('0', '0'), ('0,5', '0.5'), ('0.50', '0.5'),
                ('1500,5', '1500.5'), ('1234.56', '1234.56'),
                ('192770580', '192770580'), ('1,0000', '1'),
                ('0.00000001', '0.00000001')):
            with self.subTest(texto=texto):
                self.assertEqual(normalizar_monto(texto), D(valor))

    def test_separadores_de_miles_se_rechazan(self):
        for texto in ('192.770.580', '1.000,50', '1,000.50', '1 000'):
            with self.subTest(texto=texto):
                with self.assertRaisesMessage(ValueError, 'No es un número'):
                    normalizar_monto(texto)

    def test_un_decimal_ya_interpretado_no_se_rechaza(self):
        self.assertEqual(
            normalizar_montos({8: D('192.770')})[8], D('192.77'))

    def test_el_calculo_aplica_la_misma_regla(self):
        with self.assertRaisesMessage(ErrorValidacion, 'ambiguo'):
            calcular_factores({8: '60.000', 9: '40000'})

    def test_los_factores_no_cambian(self):
        self.assertEqual(
            normalizar_factores({8: '0,125', 9: '0.125'})[8], D('0.125'))


@tag('sin_bd')
class DatosDelPasoUnoTests(SimpleTestCase):
    def test_secuencia(self):
        self.assertEqual(validar_secuencia(' 10001 '), 10001)
        for texto in ('9999', '10000', '10.001', '10001,0', '-10001', '',
                      'abc', '2147483648', '١٠٠٠١', True, 10001.0):
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    validar_secuencia(texto)

    def test_ejercicio(self):
        self.assertEqual(validar_ejercicio('2025'), 2025)
        for texto in ('25', '999', '10000', '2.025', ''):
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    validar_ejercicio(texto)


@tag('sin_bd')
class ReferenciaDeCalculoTests(SimpleTestCase):
    def test_sin_montos_o_sin_divisor_no_hay_referencia(self):
        for montos in ({}, {8: None, 9: None}, {8: D('0'), 20: D('5')}):
            with self.subTest(montos=montos):
                self.assertIsNone(referencia_de_calculo(montos))

    def test_detecta_las_columnas_ajustadas(self):
        calculados = referencia_de_calculo({8: D('60'), 9: D('40')})
        self.assertEqual(columnas_ajustadas(calculados, dict(calculados)), [])
        ajustados = {**calculados, 9: D('0.39999999')}
        self.assertEqual(columnas_ajustadas(calculados, ajustados), [9])
        # Una columna no grabada vale 0.
        self.assertEqual(
            columnas_ajustadas(calculados, {8: calculados[8]}), [9])
