"""Lectura del CSV sin base de datos. CP-S-01, 02, 03, 05 y 06; C12 p.11-15."""
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, tag

from cargas.lectura import (
    ENCABEZADO, FACTORES, MONTOS, ArchivoRechazado, leer_archivo)
from cargas.plantillas import ejemplo
from cargas.servicios import nombre_seguro

from .base import archivo, fila


def leer(contenido, tipo=MONTOS, maximo_bytes=100_000, maximo_filas=10):
    return leer_archivo(
        contenido, tipo, maximo_bytes=maximo_bytes, maximo_filas=maximo_filas)


@tag('sin_bd')
class ArchivoTests(SimpleTestCase):
    def rechaza(self, contenido, texto, **opciones):
        with self.assertRaisesMessage(ArchivoRechazado, texto):
            leer(contenido, **opciones)

    def test_vacio_binario_y_codificacion(self):
        self.rechaza(b'', 'vacío')
        for binario in (b'PK\x03\x04resto', b'%PDF-1.7', b'MZ\x90',
                        b'\x7fELF', b'\x1f\x8b\x08', b'Rar!\x1a', b'GIF89a',
                        b'\x89PNG\r\n', archivo(fila()) + b'\x00'):
            with self.subTest(binario=binario[:6]):
                self.rechaza(binario, 'no es un CSV')
        latino = archivo(fila(descripcion='año')).decode().encode('latin-1')
        self.rechaza(latino, 'UTF-8')

    def test_acepta_bom(self):
        self.assertEqual(
            leer(b'\xef\xbb\xbf' + archivo(fila()))[0].errores, [])

    def test_limites(self):
        self.rechaza(archivo(fila()), 'tamaño', maximo_bytes=50)
        dos = archivo(fila(), fila(secuencia='10002'))
        self.rechaza(dos, 'máximo de 1 filas', maximo_filas=1)
        self.assertEqual(len(leer(dos, maximo_filas=2)), 2)

    def test_encabezado_exacto_y_en_orden(self):
        invertido = list(ENCABEZADO)
        invertido[1], invertido[2] = invertido[2], invertido[1]
        for encabezado in (
                ENCABEZADO[:-1], invertido, (*ENCABEZADO, 'corredora')):
            with self.subTest(len(encabezado)):
                self.rechaza(
                    archivo(fila(), encabezado=encabezado), 'encabezado')
        self.rechaza(archivo(fila()).replace(b';', b','), 'encabezado')

    def test_sin_filas_y_mal_formado(self):
        self.rechaza(archivo(), 'no tiene filas')
        self.rechaza(archivo([''] * len(ENCABEZADO)), 'no tiene filas')
        self.rechaza(archivo() + b'"sin cerrar;1\r\n', 'mal formado')

    def test_tipo_no_elegido(self):
        self.rechaza(archivo(fila()), 'Elija', tipo='OTRO')


@tag('sin_bd')
class FilaTests(SimpleTestCase):
    def errores(self, *celdas, tipo=MONTOS):
        return ' '.join(leer(archivo(*celdas), tipo)[0].errores)

    def test_montos_calcula_con_el_motor_unico(self):
        """Ejemplo del HDU (C11 p.15)."""
        leida = leer(archivo(fila(columnas={
            8: '192770580', 9: '64161878', 11: '111812860'})))[0]
        self.assertEqual(leida.errores, [])
        self.assertEqual(leida.numero, 2)
        factores = leida.datos['factores']
        self.assertEqual(
            (factores['8'], factores['9'], factores['11']),
            ('0.52277431', '0.17400052', '0.30322517'))
        self.assertEqual(len(factores), 30)

    def test_factores_con_coma_o_punto(self):
        leida = leer(archivo(fila(FACTORES, {8: '0,5', 9: '0.25'})), FACTORES)
        self.assertEqual(leida[0].errores, [])
        self.assertIsNone(leida[0].datos['montos'])
        self.assertEqual(leida[0].datos['factores']['9'], '0.25000000')

    def test_suma_sobre_uno_y_secuencia(self):
        """CP-12-05."""
        self.assertIn('1,05000000', self.errores(
            fila(FACTORES, {8: '0,65', 9: '0,40'}), tipo=FACTORES))
        for secuencia in ('9999', '10000', '9.999', ''):
            with self.subTest(secuencia=secuencia):
                self.assertIn(
                    'secuencia', self.errores(fila(secuencia=secuencia)))

    def test_valores_invalidos(self):
        casos = [
            ({'columnas': {8: '0', 9: '0'}}, 'suman 0'),
            ({'columnas': {8: '-1', 9: '2'}}, 'negativo'),
            ({'columnas': {8: '192.770'}}, 'ambiguo'),
            ({'columnas': {8: 'NaN'}}, 'número'),
            ({'columnas': {8: '=1+1'}}, 'número'),
            ({'columnas': {8: '1', 37: ''}}, 'c37'),
            ({'tipo': FACTORES}, 'tipo'),
            ({'mercado': ''}, 'mercado'),
            ({'instrumento': ' '}, 'instrumento'),
            ({'ejercicio': '25'}, 'ejercicio'),
            ({'fecha_pago': '2025-05-15'}, 'fecha_pago'),
            ({'fecha_pago': '31-02-2025'}, 'fecha_pago'),
            ({'valor_historico': 'abc'}, 'valor_historico'),
            ({'dividendo': 'x' * 51}, 'dividendo'),
            ({'descripcion': 'x' * 1001}, 'descripcion'),
            ({'descripcion': 'a\x07b'}, 'no permitidos'),
        ]
        for cambios, texto in casos:
            with self.subTest(texto=texto, cambios=str(cambios)[:40]):
                self.assertIn(texto, self.errores(fila(**cambios)))

    def test_formulas_rechazadas(self):
        """CP-S-03."""
        for campo in ('dividendo', 'descripcion'):
            for texto in ('=1+1', '+SUMA(A1)', '-2+3', '@cmd', '  =x'):
                with self.subTest(campo=campo, texto=texto):
                    self.assertIn(
                        'fórmula', self.errores(fila(**{campo: texto})))

    def test_controles_en_todas_las_celdas(self):
        casos = (
            ('instrumento', 'U\x01NO'), ('mercado', 'AC‮N'),
            ('ejercicio', '20​25'), ('dividendo', 'uno\r\ndos'),
            ('descripcion', 'texto � dañado'))
        for campo, valor in casos:
            with self.subTest(campo=campo):
                self.assertIn(
                    f'{campo}: tiene caracteres no permitidos',
                    self.errores(fila(**{campo: valor})))
        self.assertEqual(
            self.errores(fila(descripcion='primera\r\nsegunda')), '')

    def test_codigos_sin_formulas_y_con_largo_maximo(self):
        for campo in ('mercado', 'instrumento'):
            with self.subTest(campo=campo):
                self.assertIn(
                    'fórmula', self.errores(fila(**{campo: '=CMD()'})))
                self.assertIn(
                    'hasta 50', self.errores(fila(**{campo: 'X' * 51})))

    def test_formulas_de_ancho_completo(self):
        for signo in ('＝', '＋', '－', '＠'):
            with self.subTest(signo=signo):
                self.assertIn(
                    'fórmula',
                    self.errores(fila(descripcion=f'{signo}SUMA(A1)')))

    def test_columnas_de_mas_o_de_menos(self):
        for celdas in (fila()[:-1], [*fila(), '1']):
            self.assertIn('columnas', self.errores(celdas))

    def test_repetidas_quedan_todas_con_error(self):
        """D-15."""
        filas = leer(archivo(
            fila(), fila(secuencia='10002'), fila(instrumento='uno')))
        self.assertEqual(
            [bool(f.errores) for f in filas], [True, False, True])
        self.assertIn('filas 2, 4', filas[0].errores[0])

    def test_numera_como_la_planilla_y_salta_vacias(self):
        filas = leer(archivo(
            fila(), [''] * len(ENCABEZADO), fila(secuencia='10002')))
        self.assertEqual([f.numero for f in filas], [2, 4])


@tag('sin_bd')
class EjemplosTests(SimpleTestCase):
    def test_los_ejemplos_descargables_son_validos(self):
        for tipo in (MONTOS, FACTORES):
            leidas = leer(ejemplo(tipo, 'ACN', 'UNO').encode('utf-8-sig'), tipo)
            self.assertEqual(leidas[0].errores, [], tipo)

    def test_archivos_de_prueba_del_repositorio(self):
        """CSV-12: filas válidas y erróneas."""
        carpeta = Path(settings.BASE_DIR) / 'cargas' / 'ejemplos'
        for nombre, tipo, esperado in (
                ('prueba_montos.csv', MONTOS, [False] * 3),
                ('prueba_factores_con_errores.csv', FACTORES,
                 [False, False, False, True, True])):
            with self.subTest(nombre):
                leidas = leer((carpeta / nombre).read_bytes(), tipo)
                self.assertEqual(
                    [bool(f.errores) for f in leidas], esperado)

    def test_nombre_sin_rutas(self):
        for entrada, salida in (
                ('../../etc/passwd.csv', 'passwd.csv'),
                ('C:\\datos\\mi carga (1).csv', 'mi carga (1).csv'),
                ('a<script>.csv', 'a_script_.csv'),
                ('x";\r\n.csv', 'x____.csv'),
                ('..', 'carga.csv'), ('', 'carga.csv')):
            with self.subTest(entrada):
                self.assertEqual(nombre_seguro(entrada), salida)
        self.assertEqual(len(nombre_seguro('a' * 300 + '.csv')), 100)
