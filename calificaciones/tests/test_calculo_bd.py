"""Cálculo y base de datos aplican la misma regla. Datos ficticios."""
from decimal import Decimal

from calificaciones.calculo import calcular_factores
from calificaciones.models import DetalleFactor
from calificaciones.validaciones import normalizar_montos, validar_factores

from .test_calculo import MONTOS_EXCEDE, MONTOS_HDU
from .test_restricciones import BaseDatos


class CalculoEnBaseTests(BaseDatos):
    def grabar(self, calificacion, factores, montos):
        for columna, factor in factores.items():
            DetalleFactor.objects.create(
                calificacion=calificacion, columna=columna,
                factor=factor, monto=montos[columna])

    def leer(self, calificacion, campo):
        return dict(calificacion.detalles.values_list('columna', campo))

    def test_ejemplo_hdu_se_guarda_y_recupera_sin_cambios(self):
        calificacion = self.calificacion(self.corredora_a)
        montos = normalizar_montos(MONTOS_HDU)
        factores = validar_factores(calcular_factores(montos))
        self.grabar(calificacion, factores, montos)
        self.validar_diferidas()
        self.assertEqual(self.leer(calificacion, 'factor'), factores)
        self.assertEqual(self.leer(calificacion, 'monto'), montos)
        self.assertEqual(
            str(self.leer(calificacion, 'factor')[9]), '0.17400052')

    def test_limites_numericos_caben_en_las_columnas(self):
        calificacion = self.calificacion(self.corredora_a)
        maximo = Decimal('9999999999999999.99999999')
        montos = normalizar_montos({8: maximo, 20: maximo})
        factores = validar_factores({8: '1', 20: '9999.99999999'})
        self.grabar(calificacion, factores, montos)
        self.validar_diferidas()
        self.assertEqual(self.leer(calificacion, 'monto')[20], maximo)
        self.assertEqual(
            self.leer(calificacion, 'factor')[20], Decimal('9999.99999999'))

    def test_la_base_tambien_rechaza_el_exceso_por_redondeo(self):
        calificacion = self.calificacion(self.corredora_a)
        montos = normalizar_montos(MONTOS_EXCEDE)
        factores = calcular_factores(montos)
        self.rechaza(
            'es 1.00000001 y no puede superar 1',
            lambda: self.grabar(calificacion, factores, montos))
        self.assertEqual(calificacion.detalles.count(), 0)
