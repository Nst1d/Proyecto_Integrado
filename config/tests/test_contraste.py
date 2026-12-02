"""Contraste de la hoja de estilos (UI-04, WCAG 2.2 AA). Sin base de datos.

Comprueba los pares de colores declarados; no reemplaza una revisión visual ni
con lector de pantalla.
"""
import re

from django.conf import settings
from django.test import SimpleTestCase, tag

TEXTO = (  # 4,5:1
    ('#1f2937', '#ffffff'), ('#1f2937', '#f2f5fa'), ('#4b5563', '#ffffff'),
    ('#4b5563', '#f2f5fa'), ('#17365d', '#ffffff'), ('#17365d', '#e8eef8'),
    ('#2563a6', '#ffffff'), ('#2563a6', '#f2f5fa'), ('#ffffff', '#2563a6'),
    ('#ffffff', '#17365d'), ('#ffffff', '#a31d1d'), ('#8a1c1c', '#ffffff'),
    ('#8a1c1c', '#fdecec'), ('#6b4300', '#fff6e0'), ('#14532d', '#e7f5ec'),
    ('#1f2937', '#fff4d6'), ('#4b5563', '#e7f5ec'),
)
COMPONENTES = (  # 3:1: bordes de campos, errores y foco
    ('#64748b', '#ffffff'), ('#64748b', '#f2f5fa'), ('#c62828', '#ffffff'),
    ('#c62828', '#f2f5fa'), ('#b45309', '#ffffff'), ('#b45309', '#f2f5fa'),
    ('#fbbf24', '#17365d'),
)


def luminancia(color):
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        for c in canales]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(uno, otro):
    claro, oscuro = sorted(
        (luminancia(uno), luminancia(otro)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


@tag('sin_bd')
class ContrasteTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.css = (settings.BASE_DIR / 'static/css/nuam.css').read_text(
            encoding='utf-8').lower()

    def revisar(self, pares, minimo):
        for color, fondo in pares:
            with self.subTest(color=color, fondo=fondo):
                self.assertGreaterEqual(contraste(color, fondo), minimo)

    def test_texto(self):
        self.revisar(TEXTO, 4.5)

    def test_componentes(self):
        self.revisar(COMPONENTES, 3)

    def test_los_campos_y_el_foco_usan_los_colores_revisados(self):
        bordes = re.findall(
            r'(?:^input|^select, textarea) \{[^}]*border: 1px solid (#\w+)',
            self.css, re.M)
        self.assertEqual(bordes, ['#64748b', '#64748b'])
        self.assertEqual(
            re.findall(r'outline(?:-color)?: (?:3px solid )?(#\w+)', self.css),
            ['#b45309', '#fbbf24'])
