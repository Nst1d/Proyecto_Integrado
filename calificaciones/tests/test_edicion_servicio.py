"""Servicios de modificación y eliminación lógica. Base temporal.

HU-06; MOD-01 a MOD-05, ELI-02, ELI-03, CAL-04, CAL-05, AUD-01, AUD-02,
AUD-05, AUDP-02, CP-12-01, CP-12-03, CP-L-01, CP-L-02. Datos ficticios.
"""
from decimal import Decimal
from unittest import mock

from django.core.exceptions import PermissionDenied
from django.test import SimpleTestCase, tag

from auditoria.models import Auditoria
from calificaciones import servicios
from calificaciones.models import Calificacion, DetalleFactor, EventoCapital
from calificaciones.selectores import calificaciones_visibles
from calificaciones.servicios import (
    CalificacionNoDisponible, ConflictoEdicion, ErrorIngreso, SinCambios,
    eliminar_calificacion, modificar_calificacion, version_de)
from calificaciones.validaciones import (
    ErrorValidacion, normalizar_monto, texto_monto)
from cuentas.roles import CORREDOR
from cuentas.tests.test_acceso import crear_usuario

from .test_ingreso_servicio import DatosIngreso

D = Decimal


@tag('sin_bd')
class TextoDeMontoTests(SimpleTestCase):
    def test_lo_grabado_se_vuelve_a_leer_igual(self):
        """Precargar un monto no puede toparse con la regla D-22."""
        for grabado in (
                '0', '192770580.00000000', '1500.50000000', '0.12500000',
                '1234.56700000', '1.00000001', '9999999999999999.99999999'):
            with self.subTest(grabado=grabado):
                texto = texto_monto(D(grabado))
                self.assertEqual(normalizar_monto(texto), D(grabado))

    def test_tres_decimales_llevan_un_cero(self):
        self.assertEqual(texto_monto(D('0.12500000')), '0,1250')
        self.assertEqual(texto_monto(D('60000.00000000')), '60000')


class DatosEdicion(DatosIngreso):
    def setUp(self):
        self.calificacion = self.crear(
            descripcion='Original', numero_dividendo='1')

    def actual(self):
        return Calificacion.objects.get(pk=self.calificacion.pk)

    def cambios(self, **otros):
        """Datos de una modificación: parte de lo grabado."""
        datos = {
            'usuario': self.admin,
            'calificacion_id': self.calificacion.pk,
            'version': version_de(self.actual()),
            'montos': {8: '75000', 9: '25000'},
            'factores': {8: '0,75', 9: '0,25'},
            'descripcion': 'Original', 'numero_dividendo': '1',
        }
        datos.update(otros)
        return datos

    def modificar(self, **otros):
        return modificar_calificacion(**self.cambios(**otros))

    def eliminar(self, **otros):
        datos = {
            'usuario': self.admin,
            'calificacion_id': self.calificacion.pk,
            'version': version_de(self.actual()),
        }
        datos.update(otros)
        return eliminar_calificacion(**datos)

    def foto(self):
        """Todo lo grabado, para comprobar que nada cambió."""
        return (
            list(Calificacion.objects.order_by('pk').values()),
            list(DetalleFactor.objects.order_by('pk').values()),
            list(EventoCapital.objects.order_by('pk').values()),
            Auditoria.objects.count())

    def rechaza(self, excepcion, funcion, **datos):
        antes = self.foto()
        with self.assertRaises(excepcion) as contexto:
            funcion(**datos)
        self.assertEqual(self.foto(), antes)
        return contexto.exception


@tag('bd')
class ModificacionTests(DatosEdicion):
    def test_modifica_montos_y_factores_con_auditoria(self):
        """CP-12-01 y CP-L-01."""
        antes = self.actual()
        self.modificar()
        despues = self.actual()
        detalles = {d.columna: d for d in despues.detalles.all()}
        self.assertEqual(len(detalles), 30)
        self.assertEqual(detalles[8].monto, D('75000'))
        self.assertEqual(detalles[8].factor, D('0.75'))
        self.assertEqual(detalles[9].factor, D('0.25'))
        self.assertGreater(despues.modificada_en, antes.modificada_en)
        self.assertEqual(despues.creada_en, antes.creada_en)

        asiento = Auditoria.objects.get(accion='MODIFICAR')
        self.assertEqual(asiento.usuario, self.admin)
        self.assertEqual(asiento.fuente, 'MANUAL')
        self.assertEqual(asiento.calificacion, despues)
        self.assertEqual(asiento.corredora_afectada, self.a)
        self.assertEqual(
            asiento.valores_anteriores['detalles']['8'],
            {'monto': '60000.00000000', 'factor': '0.60000000'})
        self.assertEqual(
            asiento.valores_nuevos['detalles']['8'],
            {'monto': '75000.00000000', 'factor': '0.75000000'})
        self.assertEqual(
            asiento.valores_nuevos['origen_factores'], 'CALCULADO')

    def test_no_cambia_la_identificacion(self):
        antes = self.actual()
        self.modificar()
        despues = self.actual()
        for campo in ('corredora_id', 'evento_id', 'origen', 'fuente'):
            self.assertEqual(
                getattr(despues, campo), getattr(antes, campo), campo)

    def test_el_servicio_no_admite_campos_identificadores(self):
        """D-07: no existe forma de entregarlos."""
        for campo in (
                'corredora_id', 'instrumento_id', 'ejercicio', 'secuencia',
                'mercado', 'origen', 'fuente', 'activa'):
            with self.subTest(campo=campo):
                self.rechaza(
                    TypeError, modificar_calificacion,
                    **self.cambios(**{campo: 'x'}))

    def test_ajuste_conserva_montos_y_queda_trazado(self):
        self.modificar(factores={8: '0,75', 9: '0,2'})
        self.assertEqual(
            self.actual().detalles.get(columna=9).monto, D('25000'))
        nuevos = Auditoria.objects.get(accion='MODIFICAR').valores_nuevos
        self.assertEqual(nuevos['origen_factores'], 'AJUSTADO')
        self.assertEqual(
            nuevos['factores_calculados_ajustados'], {'9': '0.25000000'})

    def test_cambia_a_factores_directos(self):
        self.modificar(montos=None, factores={8: '0,5'})
        self.assertFalse(
            self.actual().detalles.exclude(monto__isnull=True).exists())
        asiento = Auditoria.objects.get(accion='MODIFICAR')
        self.assertEqual(
            asiento.valores_nuevos['origen_factores'], 'DIRECTO')
        # Los montos anteriores se conservan en la auditoría.
        self.assertEqual(
            asiento.valores_anteriores['detalles']['8']['monto'],
            '60000.00000000')

    def test_solo_antecedentes(self):
        self.modificar(
            montos={8: '60000', 9: '40000'}, factores={8: '0,6', 9: '0,4'},
            descripcion=' Corregida ', valor_historico='1500,5')
        despues = self.actual()
        self.assertEqual(despues.descripcion, 'Corregida')
        self.assertEqual(despues.valor_historico, D('1500.5'))
        self.assertEqual(Auditoria.objects.filter(accion='MODIFICAR').count(), 1)

    def test_sin_cambios_no_escribe_ni_audita(self):
        self.rechaza(SinCambios, modificar_calificacion, **self.cambios(
            montos={8: '60000', 9: '40000'}, factores={8: '0,6', 9: '0,4'}))

    def test_datos_compartidos_no_afectan_a_otra_corredora(self):
        otra = self.crear(corredora_id=self.b.pk, descripcion='De B')
        self.assertEqual(otra.evento_id, self.calificacion.evento_id)
        foto = list(otra.detalles.order_by('columna').values())
        self.modificar(descripcion='Solo A', fecha_pago=None)
        otra.refresh_from_db()
        self.assertEqual(otra.descripcion, 'De B')
        self.assertEqual(list(otra.detalles.order_by('columna').values()), foto)
        self.assertEqual(EventoCapital.objects.count(), 1)

    def test_completa_un_registro_con_pocas_columnas(self):
        """Datos de demostración anteriores: solo algunas columnas."""
        evento = EventoCapital.objects.create(
            instrumento=self.instrumento, ejercicio=2024, secuencia=10002)
        parcial = Calificacion.objects.create(
            evento=evento, corredora=self.a, origen='CORREDORA')
        DetalleFactor.objects.create(
            calificacion=parcial, columna=8, monto=D('60'), factor=D('0.6'))
        iguales = {
            'calificacion_id': parcial.pk, 'version': version_de(parcial),
            'montos': {8: '60'}, 'factores': {8: '0,6'},
            'descripcion': '', 'numero_dividendo': ''}
        self.rechaza(
            SinCambios, modificar_calificacion, **self.cambios(**iguales))
        self.modificar(**{**iguales, 'factores': {8: '0,5'}})
        self.assertEqual(parcial.detalles.count(), 30)

    def test_datos_invalidos_no_cambian_nada(self):
        casos = (
            (ErrorValidacion, {'factores': {8: '0,6', 9: '0,5'}}),
            (ErrorValidacion, {'factores': {8: '0,60000000', 9: '0,40000001'}}),
            (ErrorValidacion, {'factores': {8: '-0,1'}}),
            (ErrorValidacion, {'factores': {38: '0,1'}}),
            (ErrorValidacion, {'montos': {8: '192.770'}}),
            (ErrorValidacion, {'montos': {8: '-1'}}),
            (ErrorValidacion, {'montos': {8: 1.5}}),
            (ErrorValidacion, {'montos': {20: '5'}}),  # Divisor 0.
            (ErrorIngreso, {'valor_historico': '1.000'}),
            (ErrorIngreso, {'numero_dividendo': 'x' * 51}),
        )
        for excepcion, datos in casos:
            with self.subTest(datos=str(datos)[:60]):
                self.rechaza(
                    excepcion, modificar_calificacion, **self.cambios(**datos))

    def test_version_antigua_no_pisa_el_cambio_ajeno(self):
        vieja = version_de(self.actual())
        self.modificar()
        self.rechaza(
            ConflictoEdicion, modificar_calificacion,
            **self.cambios(version=vieja, factores={8: '0,1'}))
        self.rechaza(
            ConflictoEdicion, eliminar_calificacion, usuario=self.admin,
            calificacion_id=self.calificacion.pk, version=vieja)

    def test_version_ausente_o_inventada(self):
        for version in ('', None, 'x' * 64):
            with self.subTest(version=version):
                self.rechaza(
                    ConflictoEdicion, modificar_calificacion,
                    **self.cambios(version=version))

    def test_dos_modificaciones_encadenan_sus_valores(self):
        """AUDP-03: lo anterior del segundo es lo nuevo del primero."""
        self.modificar()
        self.modificar(montos={8: '1'}, factores={8: '1'})
        primero, segundo = Auditoria.objects.filter(
            accion='MODIFICAR').order_by('fecha_hora', 'id')
        if primero.valores_nuevos != segundo.valores_anteriores:
            primero, segundo = segundo, primero
        self.assertEqual(
            segundo.valores_anteriores, primero.valores_nuevos)

    def test_identificador_inexistente_o_invalido(self):
        for valor in ('x', '', None, '00000000-0000-0000-0000-000000000000'):
            with self.subTest(valor=valor):
                self.rechaza(
                    CalificacionNoDisponible, modificar_calificacion,
                    **self.cambios(calificacion_id=valor))


@tag('bd')
class EliminacionTests(DatosEdicion):
    def test_eliminacion_logica_conserva_el_historico(self):
        """CP-12-03 y CP-L-01."""
        factores = list(self.calificacion.detalles.order_by('columna').values())
        self.eliminar()
        eliminada = self.actual()
        self.assertFalse(eliminada.activa)
        self.assertEqual(
            list(eliminada.detalles.order_by('columna').values()), factores)
        self.assertNotIn(eliminada, calificaciones_visibles(self.admin))
        self.assertNotIn(eliminada, calificaciones_visibles(self.corredor))

        asiento = Auditoria.objects.get(accion='ELIMINAR')
        self.assertTrue(asiento.valores_anteriores['activa'])
        self.assertFalse(asiento.valores_nuevos['activa'])
        self.assertEqual(asiento.corredora_afectada, self.a)
        self.assertEqual(asiento.usuario, self.admin)
        self.assertEqual(Auditoria.objects.filter(
            calificacion=eliminada).count(), 2)

    def test_permite_ingresar_de_nuevo(self):
        """D-07: identificación errónea = eliminar y crear otra."""
        self.eliminar()
        nueva = self.crear()
        self.assertNotEqual(nueva.pk, self.calificacion.pk)
        self.assertEqual(Calificacion.objects.count(), 2)

    def test_no_se_elimina_ni_modifica_dos_veces(self):
        version = version_de(self.actual())
        self.eliminar()
        self.rechaza(
            CalificacionNoDisponible, eliminar_calificacion,
            usuario=self.admin, calificacion_id=self.calificacion.pk,
            version=version)
        self.rechaza(
            CalificacionNoDisponible, modificar_calificacion,
            **self.cambios())

    def test_no_afecta_a_otra_corredora(self):
        otra = self.crear(corredora_id=self.b.pk)
        self.eliminar()
        otra.refresh_from_db()
        self.assertTrue(otra.activa)


@tag('bd')
class ProteccionTests(DatosEdicion):
    def operaciones(self, **datos):
        base = {
            'usuario': self.admin, 'calificacion_id': self.calificacion.pk,
            'version': version_de(self.actual()), **datos}
        yield modificar_calificacion, {**self.cambios(), **base}
        yield eliminar_calificacion, base

    def test_corredor_ajeno_y_usuario_sin_rol(self):
        """D-30: lo de otra corredora se trata como inexistente."""
        de_b = crear_usuario('corredor_b', CORREDOR, self.b)
        sin_rol = crear_usuario('sin_rol')
        for usuario, error in ((de_b, CalificacionNoDisponible),
                               (sin_rol, PermissionDenied)):
            for funcion, datos in self.operaciones(usuario=usuario):
                with self.subTest(usuario=usuario, funcion=funcion.__name__):
                    self.rechaza(error, funcion, **datos)

    def test_corredor_modifica_y_elimina_la_propia(self):
        self.modificar(usuario=self.corredor)
        self.eliminar(usuario=self.corredor)
        self.assertFalse(self.actual().activa)
        self.assertEqual(
            sorted(Auditoria.objects.filter(usuario_nombre='corredor_a')
                   .values_list('accion', flat=True)),
            ['ELIMINAR', 'MODIFICAR'])

    def test_corredor_no_toca_la_bolsa(self):
        bolsa = Calificacion.objects.create(
            evento=self.calificacion.evento, origen='BOLSA')
        for funcion, datos in self.operaciones(
                usuario=self.corredor, calificacion_id=bolsa.pk,
                version=version_de(bolsa)):
            with self.subTest(funcion=funcion.__name__):
                self.rechaza(PermissionDenied, funcion, **datos)

    def test_registro_de_bolsa(self):
        bolsa = Calificacion.objects.create(
            evento=self.calificacion.evento, origen='BOLSA')
        for funcion, datos in self.operaciones(
                calificacion_id=bolsa.pk, version=version_de(bolsa)):
            with self.subTest(funcion=funcion.__name__):
                self.rechaza(PermissionDenied, funcion, **datos)

    def test_corredora_inactiva(self):
        self.a.activa = False
        self.a.save()
        for funcion, datos in self.operaciones():
            with self.subTest(funcion=funcion.__name__):
                self.rechaza(PermissionDenied, funcion, **datos)

    def test_fallo_de_auditoria_revierte(self):
        """CP-L-02 y AUD-05."""
        for funcion, datos in self.operaciones():
            with self.subTest(funcion=funcion.__name__):
                antes = self.foto()
                with mock.patch(
                        'auditoria.servicios.Auditoria.objects.create',
                        side_effect=RuntimeError('fallo simulado')):
                    with self.assertRaisesMessage(
                            RuntimeError, 'fallo simulado'):
                        funcion(**datos)
                self.assertEqual(self.foto(), antes)

    def test_fallo_al_capturar_o_escribir_revierte(self):
        for objetivo in (
                'calificaciones.servicios.capturar',
                'calificaciones.servicios.registrar'):
            for funcion, datos in self.operaciones():
                with self.subTest(objetivo=objetivo, f=funcion.__name__):
                    antes = self.foto()
                    with mock.patch(
                            objetivo, side_effect=servicios.ErrorIngreso(
                                {'x': 'fallo'})):
                        with self.assertRaises(ErrorIngreso):
                            funcion(**datos)
                    self.assertEqual(self.foto(), antes)
