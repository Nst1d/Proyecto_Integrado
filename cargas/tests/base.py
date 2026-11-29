"""Armado de archivos CSV ficticios para las pruebas."""
import csv
import io

from calificaciones.validaciones import COLUMNAS
from cargas.lectura import ENCABEZADO, MONTOS


def fila(tipo=MONTOS, columnas=None, **campos):
    """Celdas de una fila válida; `campos` y `columnas` la modifican."""
    if columnas is None:
        columnas = ({8: '60', 9: '40'} if tipo == MONTOS
                    else {8: '0,6', 9: '0,4'})
    datos = {
        'tipo': tipo, 'mercado': 'ACN', 'instrumento': 'UNO',
        'ejercicio': '2025', 'secuencia': '10001', 'fecha_pago': '',
        'dividendo': '', 'valor_historico': '', 'descripcion': '', **campos}
    return [*datos.values(),
            *(columnas.get(c, '0') for c in COLUMNAS)]


def archivo(*filas, encabezado=ENCABEZADO):
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=';', lineterminator='\r\n')
    escritor.writerow(encabezado)
    escritor.writerows(filas)
    return salida.getvalue().encode('utf-8')
