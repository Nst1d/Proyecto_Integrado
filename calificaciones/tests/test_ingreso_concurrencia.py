"""Confirmación real y concurrencia del ingreso (AUDP-03 y AUDP-04).

Cada prueba hace COMMIT de verdad y usa conexiones simultáneas, siempre en la
base temporal. La auditoría no admite TRUNCATE, así que estas pruebas no
vacían tablas: usan datos propios y la base se elimina completa al final. El
trigger de la auditoría no se toca.
"""
import itertools
import threading
from decimal import Decimal
from unittest import mock

from django.db import IntegrityError, connection, connections, transaction
from django.test import TransactionTestCase, tag

from auditoria.models import Auditoria
from calificaciones import servicios
from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)
from calificaciones.servicios import CalificacionDuplicada, crear_calificacion
from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR
from cuentas.tests.test_acceso import crear_usuario

ESPERA = 60  # segundos
_numeros = itertools.count(1)


def en_paralelo(*acciones):
    """Ejecuta cada acción en su propia conexión y devuelve los resultados."""
    resultados = [None] * len(acciones)

    def ejecutar(indice, accion):
        try:
            resultados[indice] = accion()
        except Exception as error:  # se examina en la prueba
            resultados[indice] = error
        finally:
            connections.close_all()

    hilos = [
        threading.Thread(target=ejecutar, args=par, daemon=True)
        for par in enumerate(acciones)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(ESPERA)
        if hilo.is_alive():
            raise AssertionError('Una operación simultánea no terminó.')
    return resultados


@tag('bd', 'concurrencia')
class IngresoConCommitTests(TransactionTestCase):
    def _fixture_teardown(self):
        """Sin vaciado: flush fallaría contra la auditoría (docs/08)."""

    def setUp(self):
        n = next(_numeros)
        self.a = Corredora.objects.create(nombre=f'Concurrencia A{n}')
        self.b = Corredora.objects.create(nombre=f'Concurrencia B{n}')
        self.instrumento = Instrumento.objects.create(
            codigo=f'CONC-{n}', mercado='ACN')
        self.admin = crear_usuario(f'admin_conc_{n}', ADMINISTRADOR)

    def crear(self, corredora=None):
        return crear_calificacion(
            usuario=self.admin, instrumento_id=self.instrumento.pk,
            corredora_id=(corredora or self.a).pk, ejercicio='2025',
            secuencia='10001', montos={8: '60', 9: '40'},
            factores={8: '0.6', 9: '0.4'})

    def propias(self):
        return Calificacion.objects.filter(
            evento__instrumento=self.instrumento)

    def cuenta(self):
        """(eventos, calificaciones, detalles, auditoría) ya confirmados."""
        return (
            EventoCapital.objects.filter(
                instrumento=self.instrumento).count(),
            self.propias().count(),
            DetalleFactor.objects.filter(
                calificacion__evento__instrumento=self.instrumento).count(),
            Auditoria.objects.filter(usuario=self.admin).count())

    def desde_otra_conexion(self):
        [resultado] = en_paralelo(self.cuenta)
        return resultado

    def cruzar(self, *acciones):
        """Hace que todas pasen la comprobación previa antes de escribir."""
        barrera = threading.Barrier(len(acciones), timeout=ESPERA)
        real = servicios.buscar_activa
        local = threading.local()

        def comprobar(*args, **kwargs):
            resultado = real(*args, **kwargs)
            if not getattr(local, 'cruzado', False):
                local.cruzado = True
                barrera.wait()
            return resultado

        with mock.patch.object(servicios, 'buscar_activa', comprobar):
            return en_paralelo(*acciones)

    def test_tras_confirmar_quedan_operacion_y_registro(self):
        self.assertFalse(connection.in_atomic_block)
        self.crear()
        self.assertEqual(self.desde_otra_conexion(), (1, 1, 30, 1))

    def test_fallo_de_auditoria_no_deja_nada_confirmado(self):
        with mock.patch(
                'auditoria.servicios.Auditoria.objects.create',
                side_effect=RuntimeError('fallo simulado')):
            with self.assertRaisesMessage(RuntimeError, 'fallo simulado'):
                self.crear()
        self.assertEqual(self.desde_otra_conexion(), (0, 0, 0, 0))

    def test_la_base_rechaza_al_confirmar_y_no_queda_nada(self):
        """Aunque fallara la validación, el control diferido revierte todo."""
        factores = {c: Decimal('0') for c in range(8, 38)}
        factores.update({8: Decimal('0.6'), 9: Decimal('0.5')})
        with mock.patch.object(
                servicios, 'validar_factores', return_value=factores):
            with self.assertRaisesMessage(
                    IntegrityError, 'no puede superar 1'):
                self.crear()
        self.assertEqual(self.desde_otra_conexion(), (0, 0, 0, 0))

    def test_dos_ingresos_iguales_a_la_vez(self):
        """Envío duplicado: se graba uno y el otro recibe el aviso."""
        resultados = self.cruzar(self.crear, self.crear)
        grabadas = [r for r in resultados if isinstance(r, Calificacion)]
        rechazos = [
            r for r in resultados if isinstance(r, CalificacionDuplicada)]
        self.assertEqual((len(grabadas), len(rechazos)), (1, 1), resultados)
        self.assertEqual(rechazos[0].existente, grabadas[0])
        self.assertEqual(self.cuenta(), (1, 1, 30, 1))

    def test_dos_corredoras_comparten_un_evento_nuevo(self):
        resultados = self.cruzar(
            lambda: self.crear(self.a), lambda: self.crear(self.b))
        self.assertTrue(
            all(isinstance(r, Calificacion) for r in resultados), resultados)
        self.assertEqual(self.cuenta(), (1, 2, 60, 2))

    def test_la_suma_resiste_cambios_simultaneos(self):
        """Dos cambios válidos por separado no pueden superar juntos 1."""
        calificacion = self.crear()
        calificacion.detalles.filter(columna=8).update(factor=Decimal('0.2'))
        barrera = threading.Barrier(2, timeout=ESPERA)

        def subir(columna):
            def accion():
                with transaction.atomic():
                    DetalleFactor.objects.filter(
                        calificacion=calificacion, columna=columna
                    ).update(factor=Decimal('0.3') + (
                        Decimal('0.4') if columna == 9 else 0))
                    barrera.wait()
                return 'confirmado'
            return accion

        resultados = en_paralelo(subir(9), subir(10))
        self.assertEqual(
            sorted(type(r).__name__ for r in resultados),
            ['IntegrityError', 'str'], resultados)
        suma = sum(
            d.factor for d in calificacion.detalles.filter(columna__lte=19))
        self.assertLessEqual(suma, Decimal('1'))
