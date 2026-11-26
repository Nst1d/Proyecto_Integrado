"""Pruebas que no usan la base de datos: definición de modelos y normalización.

    manage.py test --tag sin_bd
"""
from importlib import import_module

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, tag

from calificaciones import reglas
from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)


def restricciones(modelo):
    return {c.name: c for c in modelo._meta.constraints}


@tag('sin_bd')
class DefinicionModeloTests(SimpleTestCase):
    def test_llave_del_evento(self):
        self.assertEqual(
            restricciones(EventoCapital)['evento_unico'].fields,
            ('instrumento', 'ejercicio', 'secuencia'))

    def test_llave_de_la_calificacion_solo_activas_e_incluye_bolsa(self):
        llave = restricciones(Calificacion)['calificacion_activa_unica']
        self.assertEqual(llave.fields, ('evento', 'corredora'))
        self.assertIs(llave.nulls_distinct, False)
        self.assertEqual(llave.condition.children, [('activa', True)])

    def test_precision_del_factor(self):
        campo = DetalleFactor._meta.get_field('factor')
        self.assertEqual((campo.max_digits, campo.decimal_places), (12, 8))

    def test_limite_de_secuencia(self):
        self.assertEqual(reglas.SECUENCIA_MAYOR_QUE, 10000)
        self.assertIn(
            'evento_secuencia_mayor_10000', restricciones(EventoCapital))

    def test_trigger_de_suma_declarado(self):
        modulo = import_module(
            'calificaciones.migrations.0002_suma_factores_trigger')
        self.assertIn('DEFERRABLE INITIALLY DEFERRED', modulo.CREAR_TRIGGER)
        self.assertIn(
            f'columna BETWEEN {reglas.PRIMERA_COLUMNA} '
            f'AND {reglas.ULTIMA_COLUMNA_SUMA}', modulo.CREAR_FUNCION)


@tag('sin_bd')
class NormalizacionTests(SimpleTestCase):
    def test_codigo_y_mercado_sin_espacios_y_en_mayusculas(self):
        instrumento = Instrumento(codigo='  instr-01 ', mercado=' acn ')
        instrumento.clean_fields()
        self.assertEqual(
            (instrumento.codigo, instrumento.mercado), ('INSTR-01', 'ACN'))

    def test_codigo_con_solo_espacios_es_invalido(self):
        with self.assertRaises(ValidationError) as error:
            Instrumento(codigo='   ', mercado='ACN').clean_fields()
        self.assertIn('codigo', error.exception.message_dict)
