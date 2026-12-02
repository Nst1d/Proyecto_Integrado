"""Panel principal (HU-09, criterios 1 a 4). Datos ficticios."""
from django.test import TestCase, tag
from django.urls import reverse

from calificaciones.models import Calificacion, EventoCapital, Instrumento
from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR, CORREDOR

from .test_acceso import crear_usuario

PANEL = reverse('panel')


@tag('bd')
class PanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        a = Corredora.objects.create(nombre='Corredora A')
        b = Corredora.objects.create(nombre='Corredora B')
        cerrada = Corredora.objects.create(nombre='Cerrada', activa=False)
        cls.admin = crear_usuario('admin_panel', ADMINISTRADOR)
        cls.corredor = crear_usuario('corredor_panel', CORREDOR, a)
        cls.inactivo = crear_usuario('cerrada_panel', CORREDOR, cerrada)
        evento = EventoCapital.objects.create(
            instrumento=Instrumento.objects.create(codigo='UNO', mercado='ACN'),
            ejercicio=2025, secuencia=10001)
        for corredora in (None, a, b):
            Calificacion.objects.create(
                evento=evento, corredora=corredora,
                origen='CORREDORA' if corredora else 'BOLSA')

    def abrir(self, usuario):
        self.client.force_login(usuario)
        return self.client.get(PANEL)

    def modulos(self, respuesta):
        cuerpo = respuesta.content.decode().split('class="modulos"')[1]
        nombres = ('calificaciones:lista', 'calificaciones:ingresar',
                   'cargas:inicio', 'auditoria:lista', 'cuentas:usuarios')
        return [n for n in nombres if f'href="{reverse(n)}"' in cuerpo]

    def test_administrador(self):
        respuesta = self.abrir(self.admin)
        self.assertEqual(len(self.modulos(respuesta)), 5)
        self.assertContains(respuesta, '3 calificaciones vigentes')

    def test_corredor_solo_cuenta_y_enlaza_lo_suyo(self):
        respuesta = self.abrir(self.corredor)
        self.assertEqual(self.modulos(respuesta), [
            'calificaciones:lista', 'calificaciones:ingresar',
            'cargas:inicio'])
        self.assertContains(respuesta, '2 calificaciones vigentes')
        self.assertNotContains(respuesta, 'Corredora B')

    def test_corredora_inactiva_solo_consulta(self):
        respuesta = self.abrir(self.inactivo)
        self.assertEqual(self.modulos(respuesta), ['calificaciones:lista'])
        self.assertContains(respuesta, 'inactiva')

    def test_acceso(self):
        self.assertRedirects(
            self.client.get(PANEL),
            f'{reverse("cuentas:ingresar")}?next=/',
            fetch_redirect_response=False)
        self.assertEqual(
            self.abrir(crear_usuario('sin_rol_panel')).status_code, 403)
