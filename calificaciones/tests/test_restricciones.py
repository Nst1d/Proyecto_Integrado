"""Pruebas de restricciones. Requieren PostgreSQL (crean una base temporal).

Todos los datos son ficticios.
"""
from decimal import Decimal

from django.db import IntegrityError, connection, transaction
from django.test import TestCase, tag

from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)
from cuentas.models import Corredora


@tag('bd')
class BaseDatos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corredora_a = Corredora.objects.create(nombre='Corredora A')
        cls.corredora_b = Corredora.objects.create(nombre='Corredora B')
        cls.instrumento = Instrumento.objects.create(
            codigo='INSTR-01', mercado='ACN')
        cls.evento = EventoCapital.objects.create(
            instrumento=cls.instrumento, ejercicio=2025, secuencia=10001)

    def calificacion(self, corredora=None, **campos):
        origen = (Calificacion.Origen.CORREDORA if corredora
                  else Calificacion.Origen.BOLSA)
        campos.setdefault('origen', origen)
        return Calificacion.objects.create(
            evento=self.evento, corredora=corredora, **campos)

    def detalle(self, calificacion, columna, factor, monto=None):
        return DetalleFactor.objects.create(
            calificacion=calificacion, columna=columna,
            factor=Decimal(factor), monto=monto)

    def validar_diferidas(self):
        """Fuerza ahora los controles que se ejecutan al confirmar."""
        with connection.cursor() as cursor:
            cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
            cursor.execute('SET CONSTRAINTS ALL DEFERRED')

    def rechaza(self, restriccion, accion):
        with self.assertRaisesMessage(IntegrityError, restriccion):
            with transaction.atomic():
                accion()
                self.validar_diferidas()


class EventoTests(BaseDatos):
    def crear_evento(self, secuencia, ejercicio=2025):
        return EventoCapital.objects.create(
            instrumento=self.instrumento, ejercicio=ejercicio,
            secuencia=secuencia)

    def test_secuencia_10000_y_menores_rechazadas(self):
        for secuencia in (9999, 10000):
            with self.subTest(secuencia=secuencia):
                self.rechaza('evento_secuencia_mayor_10000',
                             lambda: self.crear_evento(secuencia))

    def test_evento_repetido(self):
        self.rechaza('evento_unico', lambda: self.crear_evento(10001))

    def test_mismo_numero_en_otro_ejercicio(self):
        self.crear_evento(10001, ejercicio=2026)


class CalificacionTests(BaseDatos):
    def test_bolsa_y_dos_corredoras_comparten_evento(self):
        self.calificacion()
        self.calificacion(self.corredora_a)
        self.calificacion(self.corredora_b)
        self.assertEqual(self.evento.calificaciones.count(), 3)

    def test_corredora_repetida(self):
        self.calificacion(self.corredora_a)
        self.rechaza('calificacion_activa_unica',
                     lambda: self.calificacion(self.corredora_a))

    def test_bolsa_repetida(self):
        self.calificacion()
        self.rechaza('calificacion_activa_unica', self.calificacion)

    def test_tras_eliminacion_logica_se_puede_reingresar(self):
        anterior = self.calificacion(self.corredora_a)
        anterior.activa = False
        anterior.save()
        self.calificacion(self.corredora_a)

    def test_origen_incoherente(self):
        self.rechaza('calificacion_origen_coherente', lambda: self.calificacion(
            self.corredora_a, origen=Calificacion.Origen.BOLSA))
        self.rechaza('calificacion_origen_coherente', lambda: self.calificacion(
            origen=Calificacion.Origen.CORREDORA))

    def test_fuente_invalida(self):
        self.rechaza('calificacion_fuente_valida',
                     lambda: self.calificacion(fuente='OTRA'))

    def test_clave_foranea_inexistente(self):
        """CP-10-02."""
        self.rechaza('corredora_id', lambda: Calificacion.objects.create(
            evento=self.evento,
            corredora_id='00000000-0000-0000-0000-000000000000',
            origen=Calificacion.Origen.CORREDORA))


class DetalleFactorTests(BaseDatos):
    def setUp(self):
        self.registro = self.calificacion(self.corredora_a)

    def test_columnas_limite(self):
        self.detalle(self.registro, 8, '0.5')
        self.detalle(self.registro, 37, '0.5')
        for columna in (7, 38):
            with self.subTest(columna=columna):
                self.rechaza('detalle_columna_8_a_37', lambda: self.detalle(
                    self.registro, columna, '0'))

    def test_columna_repetida(self):
        self.detalle(self.registro, 8, '0.1')
        self.rechaza('detalle_columna_unica',
                     lambda: self.detalle(self.registro, 8, '0.1'))

    def test_monto_negativo(self):
        self.rechaza('detalle_monto_no_negativo', lambda: self.detalle(
            self.registro, 8, '0', monto=Decimal('-1')))

    def test_factor_conserva_ocho_decimales(self):
        detalle = self.detalle(self.registro, 9, '0.17400052')
        detalle.refresh_from_db()
        self.assertEqual(detalle.factor, Decimal('0.17400052'))

    def test_suma_exactamente_uno(self):
        self.detalle(self.registro, 8, '0.60000000')
        self.detalle(self.registro, 19, '0.40000000')
        self.validar_diferidas()

    def test_suma_sobre_uno_por_un_decimal(self):
        def accion():
            self.detalle(self.registro, 8, '0.60000000')
            self.detalle(self.registro, 19, '0.40000001')

        self.rechaza('La suma de factores', accion)
        self.assertEqual(self.registro.detalles.count(), 0)

    def test_columnas_20_a_37_no_entran_en_la_suma(self):
        self.detalle(self.registro, 8, '1')
        self.detalle(self.registro, 20, '1')
        self.validar_diferidas()

    def test_actualizacion_que_supera_uno(self):
        self.detalle(self.registro, 8, '0.5')
        otro = self.detalle(self.registro, 9, '0.5')
        self.validar_diferidas()

        def accion():
            otro.factor = Decimal('0.6')
            otro.save()

        self.rechaza('La suma de factores', accion)

    def test_traspaso_entre_columnas_en_una_transaccion(self):
        primero = self.detalle(self.registro, 8, '0.7')
        segundo = self.detalle(self.registro, 9, '0.3')
        self.validar_diferidas()
        # Estado intermedio 1,4; el estado final es válido.
        segundo.factor = Decimal('0.7')
        segundo.save()
        primero.factor = Decimal('0.3')
        primero.save()
        self.validar_diferidas()
