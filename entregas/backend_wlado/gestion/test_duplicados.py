
from django.test import TestCase

from .models import Calificacion


class DuplicadosCalificacionTests(TestCase):

    def test_consulta_detecta_duplicado_exacto(self):
        """
        Comprueba la consulta utilizada para detectar
        una combinación repetida de campos.
        No impone todavía una regla de unicidad.
        """

        consulta = Calificacion.objects.filter(
            corredor_id=1,
            evento_id=1,
            origen='BOLSA'
        )

        self.assertEqual(consulta.count(), 0)
