"""Mantenedor: filtros, prioridad, grilla y paginación. Base temporal.

MAN-01 a 11, ELI-05, CP-11-05, CP-12-03, CP-M-01 a 04. D-04 y D-21 son
provisionales. Datos ficticios.
"""
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

from django.db import connection
from django.test import TestCase, tag
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)
from calificaciones.servicios import eliminar_calificacion, version_de
from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR, CORREDOR
from cuentas.tests.test_acceso import crear_usuario

D = Decimal
LISTA = reverse('calificaciones:lista')
SIN_RESULTADOS = (
    'No se encontraron registros para los filtros seleccionados')


class Mantenedor(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Corredora.objects.create(nombre='Corredora A')
        cls.b = Corredora.objects.create(nombre='Corredora B')
        cls.uno = Instrumento.objects.create(codigo='UNO', mercado='ACN')
        cls.dos = Instrumento.objects.create(codigo='DOS', mercado='ACN')
        cls.otro = Instrumento.objects.create(codigo='OTRO', mercado='CFI')
        cls.admin = crear_usuario('admin_filtros', ADMINISTRADOR)
        cls.usuario_a = crear_usuario('filtros_a', CORREDOR, cls.a)
        cls.usuario_b = crear_usuario('filtros_b', CORREDOR, cls.b)
        # Un evento con registro de la Bolsa y de las dos corredoras.
        cls.bolsa_1 = cls.registro(cls.uno, 10001)
        cls.a_1 = cls.registro(cls.uno, 10001, cls.a)
        cls.b_1 = cls.registro(cls.uno, 10001, cls.b)
        cls.bolsa_2 = cls.registro(cls.uno, 10002)
        # Misma secuencia, otro instrumento: es otro evento.
        cls.bolsa_dos = cls.registro(cls.dos, 10001)
        cls.a_eliminada = cls.registro(cls.dos, 10001, cls.a, activa=False)
        # Mismo instrumento y secuencia, otro ejercicio y otro mercado.
        cls.bolsa_2024 = cls.registro(cls.uno, 10001, ejercicio=2024)
        cls.bolsa_cfi = cls.registro(cls.otro, 10001)

    @classmethod
    def registro(cls, instrumento, secuencia, corredora=None, ejercicio=2025,
                 **campos):
        evento, _ = EventoCapital.objects.get_or_create(
            instrumento=instrumento, ejercicio=ejercicio, secuencia=secuencia)
        return Calificacion.objects.create(
            evento=evento, corredora=corredora,
            origen='CORREDORA' if corredora else 'BOLSA', **campos)

    def buscar(self, usuario=None, **parametros):
        if usuario is not None:
            self.client.force_login(usuario)
        datos = {'mercado': 'ACN', 'origen': 'TODOS', 'ejercicio': '2025'}
        datos.update(parametros)
        return self.client.get(
            LISTA, {k: v for k, v in datos.items() if v is not None})

    def encontrados(self, usuario, **parametros):
        respuesta = self.buscar(usuario, **parametros)
        return set(respuesta.context['pagina'].object_list)

    def sin_busqueda(self, respuesta):
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('pagina', respuesta.context)
        self.assertNotContains(respuesta, '<table')


@tag('bd')
class ValidacionDeFiltrosTests(Mantenedor):
    def setUp(self):
        self.client.force_login(self.admin)

    def test_sin_filtros_no_muestra_registros(self):
        for respuesta in (
                self.client.get(LISTA),
                self.client.get(LISTA, {'pagina': '2', 'corredora': 'x'})):
            self.sin_busqueda(respuesta)
            self.assertContains(respuesta, 'Elija mercado, origen y ejercicio')
            self.assertNotContains(respuesta, 'role="alert"')

    def test_mercado_origen_y_ejercicio_son_obligatorios(self):
        """D-21."""
        for falta in ('mercado', 'origen', 'ejercicio'):
            for valor in (None, ''):
                with self.subTest(falta=falta, valor=valor):
                    respuesta = self.buscar(
                        **{falta: valor, 'instrumento': self.uno.pk})
                    self.sin_busqueda(respuesta)
                    self.assertEqual(
                        list(respuesta.context['filtros'].errors), [falta])

    def test_instrumento_es_opcional(self):
        sin = self.encontrados(self.admin)
        vacio = self.encontrados(self.admin, instrumento='')
        self.assertEqual(sin, vacio)
        self.assertEqual(
            self.encontrados(self.admin, instrumento=self.dos.pk),
            {self.bolsa_dos})

    def test_valores_manipulados(self):
        """MAN-02 y CP-M-02."""
        casos = {
            'mercado': ['XXX', "ACN' OR 1=1 --", 'acn'],
            'origen': ['OTRO', 'todos', '1', 'BOLSA,CORREDORA'],
            'ejercicio': ['25', '20255', 'abcd', '2025.5', '-2025', '2025 OR'],
            'instrumento': [
                '1', 'x', '00000000-0000-0000-0000-000000000000',
                str(self.a.pk)],
        }
        for campo, valores in casos.items():
            for valor in valores:
                with self.subTest(campo=campo, valor=valor):
                    respuesta = self.buscar(**{campo: valor})
                    self.sin_busqueda(respuesta)
                    self.assertIn(campo, respuesta.context['filtros'].errors)
                    self.assertNotContains(respuesta, 'UUID')

    def test_instrumento_de_otro_mercado(self):
        respuesta = self.buscar(instrumento=self.otro.pk)
        self.sin_busqueda(respuesta)
        self.assertContains(respuesta, 'no pertenece al mercado')

    def test_valor_manipulado_no_se_ejecuta_en_la_pagina(self):
        respuesta = self.buscar(ejercicio='<b>"x')
        self.assertNotContains(respuesta, '<b>"x')

    def test_cada_filtro_acota(self):
        self.assertEqual(
            self.encontrados(self.admin, ejercicio='2024'), {self.bolsa_2024})
        self.assertEqual(
            self.encontrados(self.admin, mercado='CFI'), {self.bolsa_cfi})

    def test_sin_resultados(self):
        """MAN-09 y CP-M-01."""
        respuesta = self.buscar(self.usuario_a, ejercicio='2019')
        self.assertContains(respuesta, SIN_RESULTADOS)
        self.assertNotContains(respuesta, '<table')

    def test_los_valores_quedan_en_el_formulario(self):
        respuesta = self.buscar(origen='BOLSA', instrumento=self.uno.pk)
        self.assertContains(respuesta, '<option value="BOLSA" selected>')
        self.assertContains(respuesta, 'value="2025"')
        self.assertContains(
            respuesta, f'<option value="{self.uno.pk}" selected>')


@tag('bd')
class PrioridadYAislamientoTests(Mantenedor):
    def test_la_propia_reemplaza_a_la_de_la_bolsa(self):
        """D-04. La eliminada no reemplaza; otro evento no se ve afectado."""
        self.assertEqual(
            self.encontrados(self.usuario_a),
            {self.a_1, self.bolsa_2, self.bolsa_dos})
        self.assertEqual(
            self.encontrados(self.usuario_b),
            {self.b_1, self.bolsa_2, self.bolsa_dos})

    def test_usa_la_identidad_completa_del_evento(self):
        self.assertEqual(
            self.encontrados(self.usuario_a, ejercicio='2024'),
            {self.bolsa_2024})
        self.assertEqual(
            self.encontrados(self.usuario_a, mercado='CFI'), {self.bolsa_cfi})

    def test_la_corredora_consulta_la_bolsa_por_origen(self):
        self.assertEqual(
            self.encontrados(self.usuario_a, origen='BOLSA'),
            {self.bolsa_1, self.bolsa_2, self.bolsa_dos})
        self.assertEqual(
            self.encontrados(self.usuario_a, origen='CORREDORA'), {self.a_1})
        self.assertEqual(
            self.client.get(reverse(
                'calificaciones:detalle', args=[self.bolsa_1.pk])).status_code,
            200)

    def test_el_administrador_ve_todas_las_procedencias(self):
        bolsa = {self.bolsa_1, self.bolsa_2, self.bolsa_dos}
        self.assertEqual(
            self.encontrados(self.admin), bolsa | {self.a_1, self.b_1})
        self.assertEqual(
            self.encontrados(self.admin, origen='BOLSA'), bolsa)
        self.assertEqual(
            self.encontrados(self.admin, origen='CORREDORA'),
            {self.a_1, self.b_1})

    def test_ningun_parametro_muestra_otra_corredora(self):
        """CP-11-05."""
        for origen in ('TODOS', 'BOLSA', 'CORREDORA'):
            for instrumento in ('', self.uno.pk):
                with self.subTest(origen=origen, instrumento=instrumento):
                    respuesta = self.buscar(
                        self.usuario_b, origen=origen,
                        instrumento=instrumento, corredora=str(self.a.pk),
                        corredora__id=str(self.a.pk), activa='0')
                    visibles = set(respuesta.context['pagina'].object_list)
                    self.assertNotIn(self.a_1, visibles)
                    self.assertNotIn(self.a_eliminada, visibles)
                    self.assertNotContains(
                        respuesta, str(self.a_1.pk))

    def test_corredora_sin_registros_propios(self):
        nueva = Corredora.objects.create(nombre='Corredora C')
        usuario = crear_usuario('filtros_c', CORREDOR, nueva)
        self.assertEqual(
            self.encontrados(usuario),
            {self.bolsa_1, self.bolsa_2, self.bolsa_dos})
        respuesta = self.buscar(origen='CORREDORA')
        self.assertContains(respuesta, SIN_RESULTADOS)

    def test_al_eliminar_la_propia_reaparece_la_de_la_bolsa(self):
        """ELI-05 y CP-M-04. La de la Bolsa no cambia."""
        antes = Calificacion.objects.filter(pk=self.bolsa_1.pk).values().get()
        eliminar_calificacion(
            usuario=self.admin, calificacion_id=self.a_1.pk,
            version=version_de(self.a_1))
        self.assertEqual(
            self.encontrados(self.usuario_a),
            {self.bolsa_1, self.bolsa_2, self.bolsa_dos})
        self.assertEqual(
            Calificacion.objects.filter(pk=self.bolsa_1.pk).values().get(),
            antes)
        # La otra corredora conserva la suya.
        self.assertIn(self.b_1, self.encontrados(self.usuario_b))


@tag('bd')
class GrillaTests(Mantenedor):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        DetalleFactor.objects.bulk_create([
            DetalleFactor(
                calificacion=cls.a_1, columna=columna, factor=D(factor))
            for columna, factor in (
                (8, '0.52277431'), (9, '0.17400052'), (37, '0.00000001'))])

    def fila(self, respuesta, calificacion):
        return next(
            f for f in respuesta.context['filas']
            if f['calificacion'] == calificacion)

    def test_treinta_factores_con_ocho_decimales_y_coma(self):
        """MAN-05 y MAN-07."""
        respuesta = self.buscar(self.usuario_a, origen='CORREDORA')
        for columna in range(8, 38):
            self.assertContains(respuesta, f'>F{columna}</th>', count=1)
        self.assertNotContains(respuesta, '>F7</th>')
        self.assertNotContains(respuesta, '>F38</th>')
        factores = self.fila(respuesta, self.a_1)['factores']
        self.assertEqual(len(factores), 30)
        self.assertEqual(
            (factores[0], factores[1], factores[2], factores[29]),
            (D('0.52277431'), D('0.17400052'), D('0'), D('0.00000001')))
        for texto, veces in (
                ('0,52277431', 1), ('0,17400052', 1), ('0,00000001', 1),
                ('0,00000000', 27)):
            self.assertContains(respuesta, f'>{texto}</td>', count=veces)

    def test_datos_del_evento_origen_y_fuente(self):
        respuesta = self.buscar(self.admin, instrumento=self.uno.pk)
        for texto in (
                'Corredora A', 'Corredora B', 'Bolsa', 'UNO', '10002', 'ACN',
                'Manual', 'class="bolsa"', 'class="propia"', 'fija fija-3'):
            self.assertContains(respuesta, texto)

    def test_acciones_del_administrador(self):
        """MAN-11. La Bolsa no ofrece modificar ni eliminar."""
        respuesta = self.buscar(self.admin)
        self.assertContains(respuesta, reverse('calificaciones:ingresar'))
        for calificacion in (self.a_1, self.b_1, self.bolsa_1):
            ver = reverse('calificaciones:detalle', args=[calificacion.pk])
            self.assertContains(respuesta, f'href="{ver}"')
            comprobar = (
                self.assertContains if calificacion.corredora
                else self.assertNotContains)
            for accion in ('modificar', 'eliminar'):
                comprobar(respuesta, reverse(
                    f'calificaciones:{accion}', args=[calificacion.pk]))

    def test_corredora_inactiva_sin_acciones(self):
        Corredora.objects.filter(pk=self.a.pk).update(activa=False)
        respuesta = self.buscar(self.admin)
        self.assertNotContains(respuesta, reverse(
            'calificaciones:modificar', args=[self.a_1.pk]))
        self.assertContains(respuesta, reverse(
            'calificaciones:modificar', args=[self.b_1.pk]))

    def test_el_corredor_actua_solo_sobre_lo_propio(self):
        respuesta = self.buscar(self.usuario_a)
        self.assertContains(respuesta, 'ingresar/"')
        self.assertContains(respuesta, reverse(
            'calificaciones:modificar', args=[self.a_1.pk]))
        for ajena in (self.bolsa_2, self.b_1):
            for nombre in ('modificar', 'eliminar'):
                self.assertNotContains(respuesta, reverse(
                    f'calificaciones:{nombre}', args=[ajena.pk]))

    def test_consultas_constantes(self):
        """Sin N+1: las mismas consultas con 3 filas que con 25."""
        for usuario in (self.admin, self.usuario_a):
            with self.subTest(usuario=usuario.username):
                self.client.force_login(usuario)
                self.buscar()
                with CaptureQueriesContext(connection) as pocas:
                    self.buscar(ejercicio='2025')
                self.assertLessEqual(len(pocas), 20, pocas.captured_queries)
        eventos = EventoCapital.objects.bulk_create([
            EventoCapital(
                instrumento=self.uno, ejercicio=2023, secuencia=20000 + n)
            for n in range(25)])
        nuevas = Calificacion.objects.bulk_create([
            Calificacion(evento=e, corredora=self.a, origen='CORREDORA')
            for e in eventos])
        DetalleFactor.objects.bulk_create([
            DetalleFactor(calificacion=c, columna=n, factor=D('0.01'))
            for c in nuevas for n in range(8, 38)])
        for usuario in (self.admin, self.usuario_a):
            with self.subTest(usuario=usuario.username, filas=25):
                self.client.force_login(usuario)
                self.buscar()
                with CaptureQueriesContext(connection) as base:
                    pocas = self.buscar(ejercicio='2025')
                with CaptureQueriesContext(connection) as grande:
                    muchas = self.buscar(ejercicio='2023')
                self.assertLess(len(pocas.context['filas']), 6)
                self.assertEqual(len(muchas.context['filas']), 25)
                # La primera consulta de la sesión puede guardar el filtro.
                self.assertLessEqual(len(grande), len(base) + 3)
                detalles = [
                    q for q in grande.captured_queries
                    if 'calificaciones_detallefactor' in q['sql']]
                self.assertEqual(len(detalles), 1)


@tag('bd')
class PaginacionYNavegacionTests(Mantenedor):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for n in range(60):
            cls.registro(cls.uno, 30000 + n, cls.a, ejercicio=2023)

    def setUp(self):
        self.client.force_login(self.admin)

    def pagina(self, numero, **parametros):
        return self.buscar(ejercicio='2023', pagina=numero, **parametros)

    def test_paginas_completas_y_en_orden_estable(self):
        """MAN-04 y CP-M-03."""
        vistos = []
        for numero, cantidad in ((1, 25), (2, 25), (3, 10)):
            filas = self.pagina(numero).context['pagina'].object_list
            self.assertEqual(len(filas), cantidad)
            vistos += [c.evento.secuencia for c in filas]
        self.assertEqual(vistos, list(range(30000, 30060)))
        repetida = self.pagina(2).context['pagina'].object_list
        self.assertEqual(
            [c.evento.secuencia for c in repetida], vistos[25:50])

    def test_numero_de_pagina_manipulado(self):
        for valor, esperada in (
                ('x', 1), ('', 1), ('999', 3), ('0', 3), ('-1', 3)):
            with self.subTest(valor=valor):
                self.assertEqual(
                    self.pagina(valor).context['pagina'].number, esperada)

    def test_los_enlaces_conservan_los_filtros(self):
        respuesta = self.pagina(
            2, origen='CORREDORA', instrumento=self.uno.pk, extra='x')
        consulta = (
            'mercado=ACN&amp;origen=CORREDORA&amp;ejercicio=2023'
            f'&amp;instrumento={self.uno.pk}')
        self.assertContains(respuesta, f'href="?{consulta}&amp;pagina=1"')
        self.assertContains(respuesta, f'href="?{consulta}&amp;pagina=3"')
        self.assertNotContains(respuesta, 'extra=x')

    def volver(self, calificacion):
        respuesta = self.client.get(reverse(
            'calificaciones:detalle', args=[calificacion.pk]))
        return respuesta.context['ruta_consulta']

    def test_volver_a_la_consulta(self):
        self.assertEqual(self.volver(self.a_1), LISTA)
        self.pagina(2, next='//ejemplo.invalid')
        destino = urlsplit(self.volver(self.a_1))
        self.assertEqual((destino.netloc, destino.path), ('', LISTA))
        self.assertEqual(parse_qs(destino.query), {
            'mercado': ['ACN'], 'origen': ['TODOS'], 'ejercicio': ['2023'],
            'pagina': ['2']})

    def test_una_busqueda_invalida_no_reemplaza_la_guardada(self):
        self.pagina(1)
        guardada = self.volver(self.a_1)
        self.buscar(ejercicio='x')
        self.client.get(LISTA)
        self.assertEqual(self.volver(self.a_1), guardada)

    def test_otro_usuario_no_hereda_la_consulta(self):
        self.pagina(1)
        self.client.post(reverse('cuentas:salir'))
        self.client.force_login(self.usuario_a)
        self.assertEqual(self.volver(self.a_1), LISTA)

    def test_eliminar_vuelve_a_la_consulta(self):
        self.pagina(2)
        guardada = self.volver(self.a_1)
        ruta = reverse('calificaciones:eliminar', args=[self.a_1.pk])
        version = self.client.get(ruta).context['version']
        respuesta = self.client.post(
            ruta, {'confirmo': 'si', 'version': version})
        self.assertRedirects(respuesta, guardada, fetch_redirect_response=False)
