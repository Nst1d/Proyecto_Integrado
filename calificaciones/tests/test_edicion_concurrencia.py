"""Cambios simultáneos con COMMIT real (AUDP-03). Base temporal.

Igual que el ingreso, no vacía tablas: usa datos propios y la base se elimina
completa al final.
"""
import threading
import time
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase, tag

from auditoria.models import Auditoria
from calificaciones import servicios
from calificaciones.models import Calificacion
from calificaciones.servicios import (
    CalificacionNoDisponible, ConflictoEdicion, eliminar_calificacion,
    modificar_calificacion, version_de)

from . import test_ingreso_concurrencia as base


@tag('bd', 'concurrencia')
class EdicionConCommitTests(TransactionTestCase):
    _fixture_teardown = base.IngresoConCommitTests._fixture_teardown
    setUp = base.IngresoConCommitTests.setUp
    crear = base.IngresoConCommitTests.crear

    def modificar(self, version, factor='0.5'):
        return modificar_calificacion(
            usuario=self.admin, calificacion_id=self.calificacion.pk,
            version=version, montos={8: '60', 9: '40'},
            factores={8: factor, 9: '0.4'})

    def eliminar(self, version):
        return eliminar_calificacion(
            usuario=self.admin, calificacion_id=self.calificacion.pk,
            version=version)

    def preparar(self):
        self.calificacion = self.crear()
        return version_de(
            Calificacion.objects.get(pk=self.calificacion.pk))

    def a_la_vez(self, *acciones):
        """Quien bloquea primero retiene la fila mientras los demás llegan."""
        barrera = threading.Barrier(len(acciones), timeout=base.ESPERA)
        capturar = servicios.capturar

        def lento(calificacion):
            resultado = capturar(calificacion)
            time.sleep(2)
            return resultado

        def tras_la_barrera(accion):
            def ejecutar():
                barrera.wait()
                return accion()
            return ejecutar

        with mock.patch.object(servicios, 'capturar', lento):
            return base.en_paralelo(*map(tras_la_barrera, acciones))

    def registros(self, accion):
        return Auditoria.objects.filter(
            calificacion=self.calificacion.pk, accion=accion)

    def test_dos_modificaciones_no_se_pisan(self):
        version = self.preparar()
        resultados = self.a_la_vez(
            lambda: self.modificar(version, '0.5'),
            lambda: self.modificar(version, '0.3'))
        grabadas = [r for r in resultados if isinstance(r, Calificacion)]
        conflictos = [
            r for r in resultados if isinstance(r, ConflictoEdicion)]
        self.assertEqual(
            (len(grabadas), len(conflictos)), (1, 1), resultados)
        asiento = self.registros('MODIFICAR').get()
        factor = self.calificacion.detalles.get(columna=8).factor
        self.assertEqual(
            asiento.valores_nuevos['detalles']['8']['factor'], f'{factor:f}')

    def test_el_segundo_cambio_parte_de_lo_que_dejo_el_primero(self):
        """AUDP-03: dos conexiones; la rechazada recarga y vuelve a grabar."""
        version = self.preparar()
        rechazos = []

        def con_recarga(factor):
            try:
                return self.modificar(version, factor)
            except ConflictoEdicion as conflicto:
                rechazos.append(conflicto)
                nueva = version_de(
                    Calificacion.objects.get(pk=self.calificacion.pk))
                return self.modificar(nueva, factor)

        resultados = self.a_la_vez(
            lambda: con_recarga('0.5'), lambda: con_recarga('0.3'))
        self.assertTrue(
            all(isinstance(r, Calificacion) for r in resultados), resultados)
        self.assertEqual(len(rechazos), 1)
        primero, segundo = self.registros('MODIFICAR').order_by('fecha_hora')
        self.assertEqual(
            primero.valores_anteriores['detalles']['8']['factor'],
            '0.60000000')
        self.assertEqual(
            segundo.valores_anteriores, primero.valores_nuevos)
        factor = self.calificacion.detalles.get(columna=8).factor
        self.assertEqual(
            segundo.valores_nuevos['detalles']['8']['factor'], f'{factor:f}')

    def test_modificar_y_eliminar_a_la_vez(self):
        version = self.preparar()
        resultados = self.a_la_vez(
            lambda: self.modificar(version),
            lambda: self.eliminar(version))
        errores = [r for r in resultados if isinstance(r, Exception)]
        self.assertEqual(len(errores), 1, resultados)
        self.assertIsInstance(
            errores[0], (ConflictoEdicion, CalificacionNoDisponible))
        self.assertEqual(
            self.registros('MODIFICAR').count()
            + self.registros('ELIMINAR').count(), 1)

    def test_dos_eliminaciones_a_la_vez(self):
        version = self.preparar()
        resultados = self.a_la_vez(
            lambda: self.eliminar(version), lambda: self.eliminar(version))
        errores = [r for r in resultados if isinstance(r, Exception)]
        self.assertEqual(len(errores), 1, resultados)
        self.assertIsInstance(errores[0], CalificacionNoDisponible)
        self.assertEqual(self.registros('ELIMINAR').count(), 1)

    def test_fallo_de_auditoria_no_confirma_nada(self):
        version = self.preparar()
        self.assertFalse(connection.in_atomic_block)
        for accion in (self.modificar, self.eliminar):
            with mock.patch(
                    'auditoria.servicios.Auditoria.objects.create',
                    side_effect=RuntimeError('fallo simulado')):
                with self.assertRaisesMessage(RuntimeError, 'fallo simulado'):
                    accion(version)

        def leer():
            calificacion = Calificacion.objects.get(pk=self.calificacion.pk)
            return version_de(calificacion), calificacion.activa

        [resultado] = base.en_paralelo(leer)
        self.assertEqual(resultado, (version, True))
