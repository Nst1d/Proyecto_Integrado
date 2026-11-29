"""Confirmaciones simultáneas con COMMIT real, en la base temporal."""
from django.test import TransactionTestCase, tag

from auditoria.models import Auditoria
from calificaciones.models import Calificacion, Instrumento
from calificaciones.tests.test_ingreso_concurrencia import en_paralelo
from cargas.lectura import MONTOS
from cargas.servicios import CargaYaGrabada, confirmar_carga, preparar_carga
from cuentas.models import Corredora
from cuentas.roles import ADMINISTRADOR
from cuentas.tests.test_acceso import crear_usuario

from .base import archivo, fila


@tag('bd', 'concurrencia')
class ConfirmacionSimultaneaTests(TransactionTestCase):
    def _fixture_teardown(self):
        # La auditoría impide TRUNCATE: se trabaja con nombres propios.
        pass

    def test_dos_confirmaciones_a_la_vez_graban_una(self):
        corredora = Corredora.objects.create(nombre='Carga simultánea')
        Instrumento.objects.create(codigo='CARGA-SIM', mercado='ACN')
        admin = crear_usuario('admin_carga_simultanea', ADMINISTRADOR)
        carga = preparar_carga(
            usuario=admin, corredora_id=corredora.pk, tipo=MONTOS,
            nombre='a.csv',
            contenido=archivo(fila(instrumento='CARGA-SIM')))

        def confirmar():
            return confirmar_carga(usuario=admin, carga_id=carga.pk)

        resultados = en_paralelo(confirmar, confirmar)
        self.assertEqual(
            sum(isinstance(r, CargaYaGrabada) for r in resultados), 1,
            resultados)
        self.assertEqual(
            Calificacion.objects.filter(corredora=corredora).count(), 1)
        self.assertEqual(sorted(
            Auditoria.objects.filter(referencia_archivo=carga.referencia)
            .values_list('accion', flat=True)), ['CARGAR', 'CREAR'])
