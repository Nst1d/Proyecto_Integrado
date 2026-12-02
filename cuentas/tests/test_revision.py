"""Revisión de cuentas, guardia de datos de demostración y diagnóstico de red."""
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TestCase, override_settings, tag
from django.urls import reverse

from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR, CORREDOR

from .test_acceso import CLAVE, crear_usuario

DIAGNOSTICO = reverse('cuentas:diagnostico_red')


@tag('bd')
class RevisarCuentasTests(TestCase):
    def test_senala_cuentas_sin_exponer_secretos(self):
        corredora = Corredora.objects.create(nombre='Corredora A')
        demo = crear_usuario(
            'demo_admin', ADMINISTRADOR, is_staff=True,
            email='privado@ejemplo.test')
        crear_usuario('corredor_sin', CORREDOR)
        crear_usuario('normal', CORREDOR, corredora)
        crear_usuario('demo_baja', ADMINISTRADOR, is_active=False)
        salida = StringIO()
        call_command('revisar_cuentas', stdout=salida, no_color=True)
        texto = salida.getvalue()
        self.assertEqual(texto.count('cuenta de demostración activa'), 1)
        self.assertEqual(texto.count('corredor sin corredora'), 1)
        for secreto in (CLAVE, demo.password, demo.email):
            self.assertNotIn(secreto, texto)


@tag('bd')
class DemoEnBaseRemotaTests(TestCase):
    def test_se_niega_sin_confirmacion_expresa(self):
        remota = {'HOST': 'bd.ejemplo.test', 'NAME': 'nuam'}
        with override_settings(DEBUG=True), mock.patch.dict(
                connection.settings_dict, remota):
            with self.assertRaisesMessage(CommandError, '--base-remota'):
                call_command('cargar_demo', '--confirmar', stdout=StringIO())


@tag('bd')
class DiagnosticoDeRedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = crear_usuario('admin_red', ADMINISTRADOR)
        corredora = Corredora.objects.create(nombre='Corredora A')
        cls.corredor = crear_usuario('corredor_red', CORREDOR, corredora)

    def test_apagado_por_defecto(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(DIAGNOSTICO).status_code, 404)

    @override_settings(NUAM_DIAGNOSTICO_RED=True, NUAM_PROXIES_CONFIABLES=2)
    def test_solo_administrador(self):
        self.assertEqual(self.client.get(DIAGNOSTICO).status_code, 302)
        self.client.force_login(self.corredor)
        self.assertEqual(self.client.get(DIAGNOSTICO).status_code, 403)
        self.client.force_login(self.admin)
        respuesta = self.client.get(
            DIAGNOSTICO,
            HTTP_X_FORWARDED_FOR='198.51.100.7, 10.0.0.1')
        self.assertContains(
            respuesta, 'Dirección que usa el bloqueo: 198.51.100.7')
