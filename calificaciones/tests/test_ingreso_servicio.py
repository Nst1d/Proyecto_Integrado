"""Servicio de ingreso: permisos, validación y auditoría. Base temporal.

HU-03, HU-04, HU-07; ING-02, ING-05, CAL-01 a CAL-05, VAL-01, VAL-03,
AUD-01, AUD-02, AUD-04, AUD-05, AUDP-02 (creación). Datos ficticios.
"""
import re
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase, tag

from auditoria.models import Auditoria
from calificaciones import servicios
from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)
from calificaciones.servicios import (
    CalificacionDuplicada, ErrorIngreso, crear_calificacion)
from calificaciones.validaciones import ErrorValidacion
from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR, CORREDOR
from cuentas.tests.test_acceso import crear_usuario

from .test_calculo import MONTOS_EXCEDE, MONTOS_HDU

D = Decimal


class DatosIngreso(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Corredora.objects.create(nombre='Corredora A')
        cls.b = Corredora.objects.create(nombre='Corredora B')
        cls.inactiva = Corredora.objects.create(
            nombre='Corredora inactiva', activa=False)
        cls.instrumento = Instrumento.objects.create(
            codigo='INSTR-01', mercado='ACN')
        cls.retirado = Instrumento.objects.create(
            codigo='INSTR-02', mercado='ACN', activo=False)
        cls.admin = crear_usuario('admin_prueba', ADMINISTRADOR)
        cls.corredor = crear_usuario('corredor_a', CORREDOR, cls.a)

    def datos(self, **cambios):
        datos = {
            'usuario': self.admin,
            'instrumento_id': self.instrumento.pk,
            'corredora_id': self.a.pk,
            'ejercicio': '2025',
            'secuencia': '10001',
            'montos': {8: '60000', 9: '40000'},
            'factores': {8: '0,6', 9: '0,4'},
        }
        datos.update(cambios)
        return datos

    def crear(self, **cambios):
        return crear_calificacion(**self.datos(**cambios))

    def nada_grabado(self):
        for modelo in (EventoCapital, Calificacion, DetalleFactor, Auditoria):
            self.assertEqual(modelo.objects.count(), 0, modelo.__name__)


@tag('bd')
class CreacionTests(DatosIngreso):
    def test_ejemplo_del_hdu_con_auditoria(self):
        calificacion = self.crear(
            montos=MONTOS_HDU,
            factores={
                8: '0.52277431', 9: '0.17400052', 11: '0.30322517',
                25: '0.19335488', 30: '0.04294924'},
            fecha_pago=date(2025, 5, 15), numero_dividendo=' 7 ',
            valor_historico='1500,5', descripcion=' Prueba ')
        calificacion.refresh_from_db()
        self.assertEqual(calificacion.corredora, self.a)
        self.assertEqual(calificacion.origen, 'CORREDORA')
        self.assertEqual(calificacion.fuente, 'MANUAL')
        self.assertEqual(calificacion.numero_dividendo, '7')
        self.assertEqual(calificacion.descripcion, 'Prueba')
        self.assertEqual(calificacion.valor_historico, D('1500.5'))
        detalles = {d.columna: d for d in calificacion.detalles.all()}
        self.assertEqual(sorted(detalles), list(range(8, 38)))
        self.assertEqual(detalles[8].monto, D('192770580'))
        self.assertEqual(detalles[8].factor, D('0.52277431'))
        self.assertEqual(detalles[37].monto, D('0'))

        asiento = Auditoria.objects.get()
        self.assertEqual(asiento.accion, 'CREAR')
        self.assertEqual(asiento.fuente, 'MANUAL')
        self.assertEqual(asiento.usuario, self.admin)
        self.assertEqual(asiento.calificacion, calificacion)
        self.assertEqual(asiento.corredora_afectada, self.a)
        self.assertIsNone(asiento.valores_anteriores)
        nuevos = asiento.valores_nuevos
        self.assertEqual(nuevos['origen_factores'], 'CALCULADO')
        self.assertEqual(nuevos['factores_calculados_ajustados'], {})
        self.assertEqual(len(nuevos['detalles']), 30)
        self.assertEqual(nuevos['detalles']['8'], {
            'monto': '192770580.00000000', 'factor': '0.52277431'})

    def test_factores_ajustados_conservan_montos_y_calculo(self):
        """D-18 y D-05: el ajuste lo hace la persona y queda trazado."""
        calificacion = self.crear(
            montos=MONTOS_EXCEDE,
            factores={8: '0.22202487', 9: '0.60390763', 10: '0.17406750'})
        self.assertEqual(
            calificacion.detalles.get(columna=9).monto, D('603907635'))
        nuevos = Auditoria.objects.get().valores_nuevos
        self.assertEqual(nuevos['origen_factores'], 'AJUSTADO')
        self.assertEqual(
            nuevos['factores_calculados_ajustados'], {'9': '0.60390764'})
        self.assertEqual(nuevos['detalles']['9']['factor'], '0.60390763')

    def test_factores_directos_sin_montos(self):
        """ING-05 y CP-A-05."""
        calificacion = self.crear(montos=None, factores={8: '0,125', 20: '2'})
        self.assertFalse(
            calificacion.detalles.exclude(monto__isnull=True).exists())
        self.assertEqual(calificacion.detalles.count(), 30)
        self.assertEqual(
            Auditoria.objects.get().valores_nuevos['origen_factores'],
            'DIRECTO')

    def test_reutiliza_el_evento_para_otra_corredora(self):
        self.crear()
        self.crear(corredora_id=self.b.pk)
        self.assertEqual(EventoCapital.objects.count(), 1)
        self.assertEqual(Calificacion.objects.count(), 2)
        self.assertEqual(Auditoria.objects.count(), 2)

    def test_convive_con_el_registro_de_bolsa_sin_tocarlo(self):
        evento = EventoCapital.objects.create(
            instrumento=self.instrumento, ejercicio=2025, secuencia=10001)
        bolsa = Calificacion.objects.create(evento=evento, origen='BOLSA')
        self.crear()
        bolsa.refresh_from_db()
        self.assertTrue(bolsa.activa)
        self.assertIsNone(bolsa.corredora)
        self.assertEqual(Calificacion.objects.count(), 2)


@tag('bd')
class RechazoTests(DatosIngreso):
    def rechaza(self, excepcion, **cambios):
        with self.assertRaises(excepcion) as contexto:
            self.crear(**cambios)
        self.nada_grabado()
        return contexto.exception

    def test_sin_rol_o_sin_corredora_activa_no_ingresan(self):
        """CP-R-01 en el servicio."""
        sin_rol = crear_usuario('sin_rol')
        sin_corredora = crear_usuario('sin_corredora', CORREDOR)
        de_inactiva = crear_usuario('de_inactiva', CORREDOR, self.inactiva)
        for usuario in (sin_rol, sin_corredora, de_inactiva):
            with self.subTest(usuario=usuario.username):
                self.rechaza(PermissionDenied, usuario=usuario)

    def test_corredor_no_ingresa_en_otra_corredora(self):
        """D-30: la corredora enviada no amplía el permiso."""
        error = self.rechaza(
            ErrorIngreso, usuario=self.corredor, corredora_id=self.b.pk)
        self.assertEqual(list(error.campos), ['corredora'])

    def test_corredor_ingresa_en_la_suya(self):
        calificacion = self.crear(usuario=self.corredor)
        self.assertEqual(calificacion.corredora, self.a)
        self.assertEqual(
            Auditoria.objects.get().usuario_nombre, 'corredor_a')

    def test_administrador_desactivado_no_ingresa(self):
        self.admin.is_active = False
        self.rechaza(PermissionDenied)

    def test_corredora_obligatoria_existente_y_activa(self):
        for valor in (None, '', 'x', uuid.uuid4(), self.inactiva.pk):
            with self.subTest(valor=str(valor)):
                error = self.rechaza(ErrorIngreso, corredora_id=valor)
                self.assertEqual(list(error.campos), ['corredora'])

    def test_instrumento_existente_y_activo(self):
        for valor in ('', 'x', uuid.uuid4(), self.retirado.pk):
            with self.subTest(valor=str(valor)):
                error = self.rechaza(ErrorIngreso, instrumento_id=valor)
                self.assertEqual(list(error.campos), ['instrumento'])

    def test_informa_todos_los_campos(self):
        error = self.rechaza(
            ErrorIngreso, secuencia='9999', ejercicio='25',
            valor_historico='1.000', numero_dividendo='x' * 51)
        self.assertEqual(
            sorted(error.campos),
            ['ejercicio', 'numero_dividendo', 'secuencia', 'valor_historico'])

    def test_montos_ambiguos_o_divisor_cero(self):
        for montos in ({8: '60.000'}, {20: '5'}, {}):
            with self.subTest(montos=montos):
                self.rechaza(ErrorValidacion, montos=montos)

    def test_suma_de_factores_mayor_que_1(self):
        """CP-11-02 y CP-A-07: no importa lo que envíe el navegador."""
        for factores in ({8: '0.6', 9: '0.5'}, {8: '1', 9: '0.00000001'}):
            with self.subTest(factores=factores):
                self.rechaza(ErrorValidacion, factores=factores)

    def test_duplicado(self):
        """CP-11-04."""
        primera = self.crear()
        with self.assertRaises(CalificacionDuplicada) as contexto:
            self.crear(factores={8: '0.5'})
        self.assertEqual(contexto.exception.existente, primera)
        self.assertEqual(Calificacion.objects.count(), 1)
        self.assertEqual(DetalleFactor.objects.count(), 30)
        self.assertEqual(Auditoria.objects.count(), 1)

    def test_duplicado_detectado_por_la_base(self):
        primera = self.crear()
        real = servicios.buscar_activa
        # La comprobación previa no ve nada, como en una carrera.
        respuestas = iter([None])
        with mock.patch.object(
                servicios, 'buscar_activa',
                side_effect=lambda **c: next(respuestas, None) or real(**c)):
            with self.assertRaises(CalificacionDuplicada) as contexto:
                self.crear()
        self.assertEqual(contexto.exception.existente, primera)
        self.assertEqual(Calificacion.objects.count(), 1)
        self.assertEqual(Auditoria.objects.count(), 1)

    def test_si_falla_la_auditoria_no_queda_nada(self):
        """CP-L-02 con la operación real."""
        with mock.patch(
                'auditoria.servicios.Auditoria.objects.create',
                side_effect=DatabaseError('fallo simulado')):
            self.rechaza(DatabaseError)

    def test_si_falla_la_escritura_de_detalles_no_queda_nada(self):
        with mock.patch.object(
                DetalleFactor.objects, 'bulk_create',
                side_effect=DatabaseError('fallo simulado')):
            self.rechaza(DatabaseError)


@tag('sin_bd')
class UnicaPuertaDeEscrituraTests(SimpleTestCase):
    """AUDP-02: nadie más escribe calificaciones, eventos ni detalles."""

    # cargar_demo es anterior a la auditoría (AUDP-08) y exige DEBUG.
    PERMITIDOS = {
        'calificaciones/servicios.py',
        'calificaciones/management/commands/cargar_demo.py',
    }
    ESCRITURA = re.compile(
        r'\b(?:Calificacion|DetalleFactor|EventoCapital)(?:'
        r'\(\s*\w+\s*=|'
        r'\.(?:_base_manager|objects)(?:[\w\s.()=\'",*]*?)\.'
        r'(?:create|bulk_create|get_or_create|update_or_create|update|'
        r'bulk_update|delete)\()')

    def archivos(self):
        raiz = Path(settings.BASE_DIR)
        apps = ('auditoria', 'calificaciones', 'cargas', 'config', 'cuentas')
        for app in apps:
            for ruta in (raiz / app).rglob('*.py'):
                relativa = ruta.relative_to(raiz).as_posix()
                if '/tests/' not in relativa and '/migrations/' not in relativa:
                    yield relativa, ruta.read_text(encoding='utf-8')

    def test_el_patron_reconoce_escrituras_y_no_lecturas(self):
        for texto in (
                'Calificacion.objects.create(evento=e)',
                'EventoCapital.objects.get_or_create(**clave)',
                'DetalleFactor.objects.filter(pk=1).update(factor=0)',
                'Calificacion.objects.filter(activa=True).delete()',
                'Calificacion(evento=e).save()'):
            self.assertRegex(texto, self.ESCRITURA)
        for texto in (
                'Calificacion.objects.select_for_update().get(pk=1)',
                'Calificacion.objects.filter(activa=True).first()'):
            self.assertNotRegex(texto, self.ESCRITURA)

    def test_solo_el_servicio_escribe(self):
        escritores = {
            nombre for nombre, texto in self.archivos()
            if nombre != 'calificaciones/models.py'
            and self.ESCRITURA.search(texto)}
        self.assertEqual(escritores, self.PERMITIDOS)
