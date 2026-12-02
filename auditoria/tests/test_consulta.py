"""Consulta de auditoría: permisos, filtros, comparación y solo lectura.

AUD-08, D-12 y CP-L-01 a 04. Base temporal.
"""
from datetime import timedelta
from urllib.parse import urlencode

from django.test import SimpleTestCase, TestCase, tag
from django.urls import reverse
from django.utils import timezone

from auditoria.consultas import carga_de, comparar
from auditoria.models import Auditoria
from calificaciones.models import Calificacion, Instrumento
from calificaciones.servicios import (
    crear_calificacion, eliminar_calificacion, modificar_calificacion,
    version_de)
from cargas.lectura import MONTOS
from cargas.servicios import confirmar_carga, preparar_carga
from cargas.tests.base import archivo, fila
from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR, CORREDOR
from cuentas.tests.test_acceso import crear_usuario

LISTA = reverse('auditoria:lista')


@tag('sin_bd')
class ComparacionTests(SimpleTestCase):
    def test_marca_solo_lo_que_cambio(self):
        antes = {'ejercicio': 2025, 'activa': True, 'detalles': {
            '8': {'monto': '60', 'factor': '0.6'}}}
        despues = {'ejercicio': 2025, 'activa': False, 'detalles': {
            '8': {'monto': '60', 'factor': '0.6'},
            '9': {'monto': None, 'factor': '0.1'}}}
        campos, columnas = comparar(antes, despues)
        self.assertEqual(
            [c['nombre'] for c in campos if c['cambio']], ['Activa'])
        self.assertEqual(
            [(c['numero'], c['cambio']) for c in columnas],
            [(8, False), (9, True)])

    def test_al_crear_no_hay_cambios_que_marcar(self):
        campos, columnas = comparar(None, {'activa': True, 'detalles': {}})
        self.assertFalse(any(c['cambio'] for c in campos))
        self.assertEqual(columnas, [])

    def test_codigos_y_fechas_legibles(self):
        antes = {'origen': 'BOLSA', 'fuente': 'MANUAL', 'fecha_pago': None,
                 'origen_factores': 'CALCULADO'}
        despues = {'origen': 'CORREDORA', 'fuente': 'ARCHIVO',
                   'fecha_pago': '2025-05-15', 'origen_factores': 'OTRO'}
        campos = {c['nombre']: (c['antes'], c['despues'])
                  for c in comparar(antes, despues)[0]}
        self.assertEqual(
            [campos[n] for n in (
                'Origen', 'Fuente', 'Fecha de pago',
                'Origen de los factores')],
            [('Bolsa', 'Corredora'), ('Manual', 'Archivo'),
             ('—', '15-05-2025'),
             ('Calculados desde los montos', 'OTRO')])

    def test_referencia_de_carga(self):
        codigo = '3f2b1c9e-0000-4000-8000-000000000001'
        for texto, esperado in (
                (f'carga {codigo}', codigo), ('carga.csv', None),
                ('carga ' + '-' * 36, None), ('', None)):
            resultado = carga_de(Auditoria(referencia_archivo=texto))
            self.assertEqual(
                str(resultado) if resultado else None, esperado, texto)


@tag('bd')
class ConsultaAuditoriaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Corredora.objects.create(nombre='Corredora A')
        cls.uno = Instrumento.objects.create(codigo='UNO', mercado='ACN')
        cls.admin = crear_usuario('admin_audit', ADMINISTRADOR)
        cls.corredor = crear_usuario('corredor_audit', CORREDOR, cls.a)
        creada = crear_calificacion(
            usuario=cls.admin, instrumento_id=cls.uno.pk,
            corredora_id=cls.a.pk, ejercicio='2025', secuencia='10001',
            montos={8: '60', 9: '40'}, factores={8: '0.6', 9: '0.4'})
        modificar_calificacion(
            usuario=cls.admin, calificacion_id=creada.pk,
            version=version_de(creada), numero_dividendo='7',
            montos={8: '50', 9: '50'}, factores={8: '0.5', 9: '0.5'})
        creada.refresh_from_db()
        eliminar_calificacion(
            usuario=cls.admin, calificacion_id=creada.pk,
            version=version_de(creada))
        cls.manual = creada
        cls.carga = preparar_carga(
            usuario=cls.admin, corredora_id=cls.a.pk, tipo=MONTOS,
            nombre='a.csv',
            contenido=archivo(fila(secuencia='20001')))
        confirmar_carga(usuario=cls.admin, carga_id=cls.carga.pk)

    def setUp(self):
        self.client.force_login(self.admin)

    def acciones(self, **filtros):
        respuesta = self.client.get(LISTA, filtros)
        self.assertEqual(respuesta.status_code, 200)
        return sorted(r.accion for r in respuesta.context['pagina'])

    def test_lista_todo_con_responsable_y_operacion(self):
        respuesta = self.client.get(LISTA)
        for texto in ('admin_audit', 'Crear', 'Modificar', 'Eliminar',
                      'Cargar', 'Manual', 'Archivo', 'Corredora A',
                      'UNO · 2025 · 10001'):
            self.assertContains(respuesta, texto)

    def test_filtros(self):
        hoy = timezone.localdate()
        todas = ['CARGAR', 'CREAR', 'CREAR', 'ELIMINAR', 'MODIFICAR']
        casos = (
            ({}, todas),
            ({'accion': 'MODIFICAR'}, ['MODIFICAR']),
            ({'fuente': 'ARCHIVO'}, ['CARGAR', 'CREAR']),
            ({'fuente': 'MANUAL'}, ['CREAR', 'ELIMINAR', 'MODIFICAR']),
            ({'usuario': 'ADMIN_AU'}, todas),
            ({'usuario': 'nadie'}, []),
            ({'corredora': str(self.a.pk)},
             ['CREAR', 'CREAR', 'ELIMINAR', 'MODIFICAR']),
            ({'corredora': 'BOLSA'}, []),
            ({'instrumento': 'uno'},
             ['CREAR', 'CREAR', 'ELIMINAR', 'MODIFICAR']),
            ({'desde': hoy, 'hasta': hoy}, todas),
            ({'desde': hoy + timedelta(days=1)}, []),
            ({'hasta': hoy - timedelta(days=1)}, []),
            ({'calificacion': self.manual.pk},
             ['CREAR', 'ELIMINAR', 'MODIFICAR']),
        )
        for filtros, esperado in casos:
            with self.subTest(filtros=filtros):
                self.assertEqual(self.acciones(**filtros), esperado)

    def test_parametros_manipulados(self):
        for filtros in (
                {'accion': 'BORRAR'}, {'corredora': 'x'},
                {'desde': 'ayer'}, {'calificacion': "1' OR '1'='1"},
                {'desde': '2026-02-02', 'hasta': '2026-01-01'}):
            with self.subTest(filtros=filtros):
                respuesta = self.client.get(LISTA, filtros)
                self.assertContains(respuesta, 'No se puede buscar')
                self.assertNotContains(respuesta, 'admin_audit</td>')
        escapado = self.client.get(LISTA, {'usuario': '<script>x</script>'})
        self.assertNotContains(escapado, '<script>x')

    def test_comparacion_antes_y_despues(self):
        registro = Auditoria.objects.get(accion='MODIFICAR')
        respuesta = self.client.get(
            reverse('auditoria:registro', args=[registro.pk]))
        for texto in ('Antes', 'Después', '0.60000000', '0.50000000',
                      'Cambió', 'Igual'):
            self.assertContains(respuesta, texto)
        cambiados = {
            c['nombre'] for c in respuesta.context['campos'] if c['cambio']}
        self.assertEqual(cambiados, {'Número de dividendo'})

    def test_registro_de_carga_enlaza_al_archivo(self):
        registro = Auditoria.objects.get(accion='CARGAR')
        respuesta = self.client.get(
            reverse('auditoria:registro', args=[registro.pk]))
        self.assertContains(
            respuesta, reverse('cargas:carga', args=[self.carga.pk]))
        self.assertNotContains(respuesta, 'Montos y factores')

    def test_paginacion_conserva_filtros(self):
        for numero in range(30001, 30026):
            crear_calificacion(
                usuario=self.admin, instrumento_id=self.uno.pk,
                corredora_id=self.a.pk, ejercicio='2025',
                secuencia=str(numero), factores={8: '0.5'})
        respuesta = self.client.get(LISTA, {'fuente': 'MANUAL'})
        self.assertEqual(len(respuesta.context['pagina']), 25)
        siguiente = '?' + urlencode({'fuente': 'MANUAL'}) + '&amp;pagina=2'
        self.assertContains(respuesta, siguiente)
        dos = self.client.get(LISTA, {'fuente': 'MANUAL', 'pagina': '2'})
        self.assertEqual(len(dos.context['pagina']), 3)
        self.assertEqual(
            self.client.get(LISTA, {'pagina': 'x'}).status_code, 200)

    def test_solo_administrador(self):
        registro = Auditoria.objects.first()
        rutas = [LISTA, reverse('auditoria:registro', args=[registro.pk])]
        self.client.force_login(self.corredor)
        for ruta in rutas:
            respuesta = self.client.get(ruta)
            self.assertEqual(respuesta.status_code, 403)
            self.assertNotContains(
                respuesta, 'admin_audit', status_code=403)
        self.client.logout()
        for ruta in rutas:
            self.assertEqual(self.client.get(ruta).status_code, 302)

    def test_solo_lectura(self):
        """CP-L-03: ningún método de escritura, ni del administrador."""
        registro = Auditoria.objects.first()
        antes = list(Auditoria.objects.order_by('pk').values())
        for ruta in (LISTA,
                     reverse('auditoria:registro', args=[registro.pk])):
            for metodo in ('post', 'put', 'patch', 'delete'):
                with self.subTest(ruta=ruta, metodo=metodo):
                    self.assertEqual(
                        getattr(self.client, metodo)(ruta).status_code, 405)
        self.assertEqual(
            list(Auditoria.objects.order_by('pk').values()), antes)
        self.assertEqual(self.client.get(reverse(
            'auditoria:registro', args=[self.uno.pk])).status_code, 404)
        self.assertEqual(Calificacion.objects.count(), 2)
