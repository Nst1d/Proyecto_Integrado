"""Archivo de ejemplo descargable (CSV-11). Datos ficticios."""
import csv
import io

from calificaciones.validaciones import COLUMNAS

from .lectura import ENCABEZADO, FACTORES, MONTOS, SEPARADOR

EJEMPLOS = {
    MONTOS: {8: '70000', 9: '30000', 20: '5000'},
    FACTORES: {8: '0,5', 9: '0,25', 20: '0,1'},
}


def ejemplo(tipo, mercado, instrumento):
    """Texto CSV con el encabezado y una fila válida."""
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=SEPARADOR, lineterminator='\r\n')
    escritor.writerow(ENCABEZADO)
    valores = EJEMPLOS[tipo]
    escritor.writerow([
        tipo, mercado, instrumento, 2025, 99001, '15-05-2025', 'EJ-1', '',
        'Fila de ejemplo', *(valores.get(c, '0') for c in COLUMNAS)])
    return salida.getvalue()
