"""Consulta y aislamiento entre corredoras, y comando de demostración."""
import os
import secrets
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings, tag
from django.urls import reverse

from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)
from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR, CORREDOR
from cuentas.tests.test_acceso import crear_usuario

LISTA = reverse('calificaciones:lista')
# Filtros obligatorios (D-21) que abarcan los datos de estas pruebas.
BUSQUEDA = {'mercado': 'ACN', 'origen': 'TODOS', 'ejercicio': '2025'}


def detalle_de(calificacion):
    return reverse('calificaciones:detalle', args=[calificacion.pk])


@tag('bd')
class ConsultaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Corredora.objects.create(nombre='Corredora A')
        cls.b = Corredora.objects.create(nombre='Corredora B')
        cls.instrumento = Instrumento.objects.create(
            codigo='INSTR-01', mercado='ACN')
        cls.admin = crear_usuario('admin_prueba', ADMINISTRADOR)
        cls.usuario_a = crear_usuario('corredor_a', CORREDOR, cls.a)
        cls.usuario_b = crear_usuario('corredor_b', CORREDOR, cls.b)
        cls.de_bolsa = cls.registro(10001)
        cls.de_a = cls.registro(10001, cls.a)
        cls.de_b = cls.registro(10002, cls.b)
        cls.eliminada = cls.registro(10003, cls.a, activa=False)

    @classmethod
    def registro(cls, secuencia, corredora=None, **campos):
        evento, _ = EventoCapital.objects.get_or_create(
            instrumento=cls.instrumento, ejercicio=2025, secuencia=secuencia)
        return Calificacion.objects.create(
            evento=evento, corredora=corredora,
            origen='CORREDORA' if corredora else 'BOLSA', **campos)

    def visibles(self, usuario):
        self.client.force_login(usuario)
        respuesta = self.client.get(LISTA, BUSQUEDA)
        return set(respuesta.context['pagina'].object_list)

    def test_corredor_ve_lo_propio_y_la_bolsa(self):
        # D-04: la propia del mismo evento reemplaza a la de la Bolsa.
        self.assertEqual(self.visibles(self.usuario_a), {self.de_a})
        self.assertEqual(
            self.visibles(self.usuario_b), {self.de_bolsa, self.de_b})

    def test_administrador_ve_todas_las_activas(self):
        self.assertEqual(
            self.visibles(self.admin),
            {self.de_bolsa, self.de_a, self.de_b})

    def test_parametros_en_la_url_no_amplian_el_acceso(self):
        self.client.force_login(self.usuario_b)
        respuesta = self.client.get(
            LISTA, {**BUSQUEDA, 'corredora': self.a.pk, 'pagina': 'x'})
        self.assertNotIn(
            self.de_a, respuesta.context['pagina'].object_list)

    def test_detalle_de_otra_corredora_responde_404(self):
        """CP-10-01."""
        self.client.force_login(self.usuario_b)
        self.assertEqual(
            self.client.get(detalle_de(self.de_a)).status_code, 404)

    def test_detalle_propio_y_de_bolsa(self):
        self.client.force_login(self.usuario_a)
        for calificacion in (self.de_a, self.de_bolsa):
            self.assertEqual(
                self.client.get(detalle_de(calificacion)).status_code, 200)

    def test_eliminada_logicamente_no_se_ve(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(detalle_de(self.eliminada)).status_code, 404)

    def test_detalle_sin_sesion(self):
        self.assertEqual(
            self.client.get(detalle_de(self.de_a)).status_code, 302)

    def test_la_consulta_no_admite_escritura(self):
        self.client.force_login(self.admin)
        for ruta in (LISTA, detalle_de(self.de_a)):
            self.assertEqual(self.client.post(ruta).status_code, 405)

    def test_factores_con_ocho_decimales_y_coma(self):
        DetalleFactor.objects.create(
            calificacion=self.de_a, columna=9, factor=Decimal('0.17400052'),
            monto=Decimal('64161878'))
        DetalleFactor.objects.create(
            calificacion=self.de_a, columna=10, factor=Decimal('0'))
        self.client.force_login(self.usuario_a)
        respuesta = self.client.get(detalle_de(self.de_a))
        self.assertContains(respuesta, '0,17400052')
        self.assertContains(respuesta, '0,00000000')
        self.assertContains(respuesta, '64.161.878')

    def test_paginacion(self):
        for secuencia in range(10010, 10040):
            self.registro(secuencia)
        self.client.force_login(self.admin)
        pagina = self.client.get(LISTA, BUSQUEDA).context['pagina']
        self.assertEqual(len(pagina.object_list), 25)
        self.assertEqual(pagina.paginator.num_pages, 2)


@tag('bd')
@override_settings(DEBUG=True)
class DemostracionTests(TestCase):
    def cargar(self, *opciones):
        clave = secrets.token_urlsafe(16)
        with mock.patch.dict(os.environ, {'NUAM_DEMO_PASSWORD': clave}):
            call_command('cargar_demo', *opciones, stdout=StringIO())
        return clave

    def ingresar(self, usuario, clave):
        # Por la pantalla real: el bloqueo de accesos exige la petición.
        self.client.post(
            reverse('cuentas:ingresar'),
            {'username': usuario, 'password': clave})
        self.assertIn('_auth_user_id', self.client.session)

    def test_exige_confirmacion(self):
        with self.assertRaises(CommandError):
            self.cargar()
        self.assertEqual(User.objects.count(), 0)

    @override_settings(DEBUG=False)
    def test_no_se_ejecuta_fuera_de_desarrollo(self):
        with self.assertRaises(CommandError):
            self.cargar('--confirmar')

    def test_carga_y_se_puede_repetir(self):
        clave = self.cargar('--confirmar')
        self.cargar('--confirmar')
        self.assertEqual(User.objects.count(), 3)
        self.assertEqual(Corredora.objects.count(), 2)
        self.assertEqual(Calificacion.objects.count(), 4)
        self.ingresar('demo_corredor_a', clave)
        respuesta = self.client.get(LISTA, BUSQUEDA)
        # 10001 propia (reemplaza a la de la Bolsa, D-04) y 10002 de la Bolsa.
        self.assertEqual(len(respuesta.context['pagina'].object_list), 2)

    def test_administrador_de_demostracion_gestiona_usuarios(self):
        clave = self.cargar('--confirmar')
        self.ingresar('demo_admin', clave)
        self.assertEqual(
            self.client.get(reverse('admin:auth_user_add')).status_code, 200)
        self.assertFalse(User.objects.get(username='demo_admin').is_superuser)
