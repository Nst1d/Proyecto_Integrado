"""Menú y navegación por rol (HU-09; C10 p.16 y p.18). Datos ficticios."""
import re

from django.test import TestCase, tag
from django.urls import reverse

from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR, CORREDOR

from .test_acceso import CLAVE, crear_usuario

MENU = re.compile(
    r'<nav aria-label="Menú principal">(.*?)</nav>', re.S)
ENLACE = re.compile(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>')


@tag('bd')
class MenuTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        corredora = Corredora.objects.create(nombre='Corredora menú')
        cls.admin = crear_usuario('admin_menu', ADMINISTRADOR, is_staff=True)
        cls.corredor = crear_usuario('corredor_menu', CORREDOR, corredora)

    def menu(self, respuesta):
        bloque = MENU.search(respuesta.content.decode())
        self.assertIsNotNone(bloque)
        return ENLACE.findall(bloque.group(1))

    def recorrer(self, usuario, nombres):
        """Cada enlace abre su pantalla, con el mismo menú y marcado."""
        self.client.force_login(usuario)
        inicio = self.menu(self.client.get('/', follow=True))
        self.assertEqual([n for _, _, n in inicio], nombres)
        for url, _, nombre in inicio:
            if url.startswith(reverse('admin:index')):
                pagina = self.client.get(url)
                # La administración usa su plantilla: permite volver.
                self.assertContains(pagina, 'href="/"')
                continue
            with self.subTest(nombre):
                enlaces = self.menu(self.client.get(url))
                self.assertEqual([n for _, _, n in enlaces], nombres)
                self.assertEqual(
                    [n for _, actual, n in enlaces if actual], [nombre])

    def test_administrador(self):
        self.recorrer(self.admin, [
            'Inicio', 'Consultar calificaciones', 'Ingresar calificación',
            'Carga masiva', 'Auditoría', 'Usuarios', 'Corredoras'])

    def test_corredor(self):
        self.recorrer(self.corredor, [
            'Inicio', 'Consultar calificaciones', 'Ingresar calificación',
            'Carga masiva'])

    def test_tras_ingresar_se_llega_al_panel(self):
        respuesta = self.client.post(reverse('cuentas:ingresar'), {
            'username': 'admin_menu', 'password': CLAVE})
        self.assertRedirects(respuesta, reverse('panel'))
