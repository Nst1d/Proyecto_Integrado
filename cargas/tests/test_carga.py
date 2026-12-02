"""Vista previa, grabación, auditoría y permisos. Base temporal.

CP-12-04 a 06, CP-A-08, CP-R-01, CP-S-02, CP-S-07 y CP-L-01.
"""
import hashlib
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from django.test import Client, TestCase, override_settings, tag
from django.urls import reverse
from django.utils import timezone

from auditoria.models import Auditoria
from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)
from calificaciones.servicios import eliminar_calificacion, version_de
from cargas.lectura import FACTORES, MONTOS, ArchivoRechazado
from cargas.models import CargaCSV, FilaCarga
from cargas.servicios import (
    CargaNoDisponible, CargaNoGrabable, CargaYaGrabada, DemasiadasCargas,
    confirmar_carga, preparar_carga)
from cuentas.models import Corredora, Perfil
from cuentas.roles import ADMINISTRADOR, CORREDOR
from cuentas.tests.test_acceso import crear_usuario

from .base import archivo, fila

INICIO = reverse('cargas:inicio')
TRES = ('10001', '10002', '10003')


class DatosCarga(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Corredora.objects.create(nombre='Corredora A')
        cls.b = Corredora.objects.create(nombre='Corredora B')
        cls.uno = Instrumento.objects.create(codigo='UNO', mercado='ACN')
        cls.admin = crear_usuario('admin_carga', ADMINISTRADOR)
        cls.corredor = crear_usuario('corredor_carga', CORREDOR, cls.a)

    def preparar(self, *filas, tipo=MONTOS, **opciones):
        filas = filas or [fila(secuencia=s) for s in TRES]
        return preparar_carga(**{
            'usuario': self.admin, 'corredora_id': self.a.pk, 'tipo': tipo,
            'nombre': 'prueba.csv', 'contenido': archivo(*filas), **opciones})

    def confirmar(self, carga, usuario=None):
        return confirmar_carga(
            usuario=usuario or self.admin, carga_id=carga.pk)

    def acciones(self, carga):
        return list(carga.filas.values_list('accion', flat=True))

    def foto(self):
        return (
            list(Calificacion.objects.order_by('pk').values()),
            list(DetalleFactor.objects.order_by('pk').values()),
            EventoCapital.objects.count(), Auditoria.objects.count())


@tag('bd')
class VistaPreviaTests(DatosCarga):
    def test_no_toca_calificaciones_y_guarda_el_original(self):
        antes = self.foto()
        contenido = archivo(fila(), fila(secuencia='9999'))
        carga = preparar_carga(
            usuario=self.admin, corredora_id=str(self.a.pk), tipo=MONTOS,
            nombre='../x/mi.csv', contenido=contenido)
        self.assertEqual(self.foto(), antes)
        guardada = CargaCSV.objects.get(pk=carga.pk)
        self.assertEqual(bytes(guardada.contenido), contenido)
        self.assertEqual(
            (guardada.nombre, guardada.tamano, guardada.sha256),
            ('mi.csv', len(contenido), hashlib.sha256(contenido).hexdigest()))
        self.assertEqual(self.acciones(carga), ['CREAR', 'ERROR'])

    def test_el_servicio_exige_extension_csv(self):
        for nombre in ('datos.xlsx', 'datos.csv.exe', 'sin_extension', ''):
            with self.subTest(nombre):
                with self.assertRaisesMessage(ArchivoRechazado, '.csv'):
                    preparar_carga(
                        usuario=self.admin, corredora_id=self.a.pk,
                        tipo=MONTOS, nombre=nombre,
                        contenido=archivo(fila()))
        self.assertFalse(CargaCSV.objects.exists())

    def test_catalogos(self):
        Instrumento.objects.create(codigo='VIEJO', mercado='ACN', activo=False)
        carga = self.preparar(
            fila(instrumento='NOEXISTE'), fila(mercado='CFI'),
            fila(instrumento='VIEJO'))
        self.assertEqual(self.acciones(carga), ['ERROR'] * 3)
        self.assertEqual(Instrumento.objects.count(), 2)

    def test_archivo_rechazado_no_guarda_nada(self):
        with self.assertRaises(ArchivoRechazado):
            self.preparar(contenido=b'PK\x03\x04')
        self.assertFalse(CargaCSV.objects.exists())

    @override_settings(NUAM_CSV_MAXIMO_FILAS=2)
    def test_limite_configurado(self):
        with self.assertRaisesMessage(ArchivoRechazado, 'máximo'):
            self.preparar()

    def test_corredora_manipulada_o_inactiva(self):
        Corredora.objects.filter(pk=self.b.pk).update(activa=False)
        for valor in (self.b.pk, 'x', '', None,
                      '00000000-0000-0000-0000-000000000000'):
            with self.subTest(valor=valor):
                with self.assertRaises(CargaNoGrabable):
                    self.preparar(corredora_id=valor)
        self.assertFalse(CargaCSV.objects.exists())

    def test_sin_rol_no_carga(self):
        sin_rol = crear_usuario('sin_rol_carga')
        with self.assertRaises(PermissionDenied):
            self.preparar(usuario=sin_rol)
        carga = self.preparar()
        with self.assertRaises(PermissionDenied):
            self.confirmar(carga, sin_rol)
        self.assertFalse(Calificacion.objects.exists())

    def test_corredor_carga_solo_en_su_corredora(self):
        """D-30."""
        with self.assertRaises(CargaNoGrabable):
            self.preparar(usuario=self.corredor, corredora_id=self.b.pk)
        self.assertFalse(CargaCSV.objects.exists())
        propia = self.preparar(usuario=self.corredor)
        self.confirmar(propia, self.corredor)
        self.assertEqual(
            set(Calificacion.objects.values_list('corredora', flat=True)),
            {self.a.pk})
        self.assertEqual(
            set(Auditoria.objects.values_list('usuario_nombre', flat=True)),
            {'corredor_carga'})

    def test_solo_graba_quien_subio(self):
        carga = self.preparar()
        with self.assertRaises(CargaNoDisponible):
            self.confirmar(carga, self.corredor)
        self.assertFalse(Calificacion.objects.exists())

    def test_cambiar_de_corredora_impide_grabar_lo_anterior(self):
        carga = self.preparar(usuario=self.corredor)
        Perfil.objects.filter(usuario=self.corredor).update(corredora=self.b)
        movido = User.objects.get(pk=self.corredor.pk)
        with self.assertRaises(CargaNoDisponible):
            self.confirmar(carga, movido)
        self.assertFalse(Calificacion.objects.exists())


@tag('bd')
@override_settings(
    NUAM_CSV_LIMITE_CARGAS=2, NUAM_CSV_VENTANA=timedelta(minutes=10))
class FrecuenciaTests(DatosCarga):
    def envejecer(self, carga, minutos):
        CargaCSV.objects.filter(pk=carga.pk).update(
            creada_en=timezone.now() - timedelta(minutes=minutos))

    def test_rechaza_sin_guardar_e_indica_la_espera(self):
        primera = self.preparar()
        self.preparar()
        self.envejecer(primera, 4)
        with self.assertRaises(DemasiadasCargas) as capturada:
            self.preparar()
        self.assertTrue(350 <= capturada.exception.segundos <= 360)
        self.assertEqual(CargaCSV.objects.count(), 2)

    def test_la_ventana_libera_cupo(self):
        primera = self.preparar()
        self.preparar()
        self.envejecer(primera, 11)
        self.preparar()
        self.assertEqual(CargaCSV.objects.count(), 3)

    def test_cuenta_por_usuario_y_no_impide_confirmar(self):
        otro = crear_usuario('admin_carga_2', ADMINISTRADOR)
        carga = self.preparar()
        self.preparar()
        self.preparar(usuario=otro)
        self.confirmar(carga)

    def test_los_rechazados_no_consumen_cupo(self):
        for _ in range(3):
            with self.assertRaises(ArchivoRechazado):
                self.preparar(contenido=b'x')
        self.preparar()

    def test_pantalla_responde_429_con_reintento(self):
        self.preparar()
        self.preparar()
        self.client.force_login(self.admin)
        respuesta = self.client.post(INICIO, {
            'corredora': self.a.pk, 'tipo': MONTOS,
            'archivo': SimpleUploadedFile('a.csv', archivo(fila()))})
        self.assertContains(
            respuesta, 'Alcanzó el máximo de archivos', status_code=429)
        self.assertTrue(0 < int(respuesta['Retry-After']) <= 600)
        self.assertEqual(CargaCSV.objects.count(), 2)


@tag('bd')
class GrabacionTests(DatosCarga):
    def test_tres_filas_correctas(self):
        """CP-12-04 y CP-L-01."""
        carga = self.preparar()
        grabada = self.confirmar(carga)
        self.assertEqual(grabada.estado, 'GRABADA')
        self.assertIsNotNone(grabada.grabada_en)
        calificaciones = Calificacion.objects.all()
        self.assertEqual(
            [(c.fuente, c.origen, c.corredora_id) for c in calificaciones],
            [('ARCHIVO', 'CORREDORA', self.a.pk)] * 3)
        self.assertEqual(DetalleFactor.objects.count(), 90)
        detalle = DetalleFactor.objects.filter(columna=8).first()
        self.assertEqual(
            (detalle.monto, detalle.factor),
            (Decimal('60'), Decimal('0.60000000')))
        registros = Auditoria.objects.all()
        self.assertEqual(
            sorted(r.accion for r in registros),
            ['CARGAR', 'CREAR', 'CREAR', 'CREAR'])
        self.assertEqual(
            {(r.fuente, r.referencia_archivo, r.usuario_id) for r in registros},
            {('ARCHIVO', carga.referencia, self.admin.pk)})
        self.assertEqual(
            set(carga.filas.values_list('calificacion_id', flat=True)),
            {c.pk for c in calificaciones})

    def test_solo_graba_las_validas(self):
        """CP-12-05 y D-09."""
        carga = self.preparar(
            fila(FACTORES, {8: '0,5'}),
            fila(FACTORES, {8: '0,65', 9: '0,40'}, secuencia='10002'),
            fila(FACTORES, secuencia='9999'), tipo=FACTORES)
        self.confirmar(carga)
        self.assertEqual(Calificacion.objects.count(), 1)
        self.assertEqual(Auditoria.objects.count(), 2)

    def test_recarga_no_duplica_ni_audita_lo_igual(self):
        """CP-12-06 y D-14."""
        self.confirmar(self.preparar())
        segunda = self.preparar()
        self.assertEqual(self.acciones(segunda), ['SIN_CAMBIOS'] * 3)
        antes = self.foto()
        self.confirmar(segunda)
        despues = self.foto()
        self.assertEqual(despues[:3], antes[:3])
        self.assertEqual(despues[3], antes[3] + 1)  # Solo la carga.

    def test_actualiza_con_valores_anteriores(self):
        self.confirmar(self.preparar())
        carga = self.preparar(
            fila(columnas={8: '50', 9: '50'}, dividendo='7'),
            fila(secuencia='10002'))
        self.assertEqual(self.acciones(carga), ['ACTUALIZAR', 'SIN_CAMBIOS'])
        self.confirmar(carga)
        self.assertEqual(Calificacion.objects.count(), 3)
        registro = Auditoria.objects.get(accion='MODIFICAR')
        self.assertEqual(
            (registro.fuente, registro.referencia_archivo),
            ('ARCHIVO', carga.referencia))
        self.assertEqual(
            (registro.valores_anteriores['detalles']['8']['factor'],
             registro.valores_nuevos['detalles']['8']['factor']),
            ('0.60000000', '0.50000000'))

    def test_eliminada_genera_un_registro_nuevo(self):
        """D-14."""
        self.confirmar(self.preparar(fila()))
        vieja = Calificacion.objects.get()
        eliminar_calificacion(
            usuario=self.admin, calificacion_id=vieja.pk,
            version=version_de(vieja))
        carga = self.preparar(fila())
        self.assertEqual(self.acciones(carga), ['CREAR'])
        self.confirmar(carga)
        self.assertEqual(Calificacion.objects.filter(activa=True).count(), 1)
        self.assertFalse(Calificacion.objects.get(pk=vieja.pk).activa)

    def test_otra_corredora_y_la_bolsa_no_cambian(self):
        evento = EventoCapital.objects.create(
            instrumento=self.uno, ejercicio=2025, secuencia=10001)
        Calificacion.objects.create(evento=evento, origen='BOLSA')
        Calificacion.objects.create(
            evento=evento, corredora=self.b, origen='CORREDORA')
        ajenas = list(Calificacion.objects.order_by('pk').values())
        carga = self.preparar(fila())
        self.assertEqual(self.acciones(carga), ['CREAR'])
        self.confirmar(carga)
        self.assertEqual(
            list(Calificacion.objects.exclude(corredora=self.a)
                 .order_by('pk').values()), ajenas)

    def test_no_se_graba_dos_veces(self):
        carga = self.preparar()
        self.confirmar(carga)
        antes = self.foto()
        with self.assertRaises(CargaYaGrabada):
            self.confirmar(carga)
        self.assertEqual(self.foto(), antes)

    def test_solo_quien_subio_confirma(self):
        carga = self.preparar()
        otro = crear_usuario('admin_dos', ADMINISTRADOR)
        with self.assertRaises(CargaNoDisponible):
            self.confirmar(carga, otro)
        self.assertFalse(Calificacion.objects.exists())

    def test_sin_filas_validas(self):
        carga = self.preparar(fila(secuencia='9999'))
        with self.assertRaises(CargaNoGrabable):
            self.confirmar(carga)
        self.assertFalse(Auditoria.objects.exists())

    def assert_nada_grabado(self, carga, antes, error=CargaNoGrabable):
        with self.assertRaises(error):
            self.confirmar(carga)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(
            CargaCSV.objects.get(pk=carga.pk).estado, 'PENDIENTE')
        self.assertFalse(FilaCarga.objects.filter(
            carga=carga, accion='CREAR',
            calificacion__isnull=False).exists())

    def test_creada_por_otra_via_no_graba_nada(self):
        carga = self.preparar()
        self.confirmar(self.preparar(fila(secuencia='10003')))
        self.assert_nada_grabado(carga, self.foto())

    def test_modificada_o_eliminada_tras_la_vista_previa(self):
        self.confirmar(self.preparar(fila(secuencia='10003')))
        # En este orden: la primera repite el estado grabado.
        casos = (
            ('SIN_CAMBIOS', fila(secuencia='10003')),
            ('ACTUALIZAR', fila(secuencia='10003', dividendo='1')))
        for accion, existente in casos:
            with self.subTest(accion):
                carga = self.preparar(fila(), existente)
                self.assertEqual(self.acciones(carga), ['CREAR', accion])
                intermedia = self.preparar(
                    fila(secuencia='10003', descripcion=accion))
                self.confirmar(intermedia)
                self.assert_nada_grabado(carga, self.foto())
        carga = self.preparar(fila(), fila(secuencia='10003', dividendo='9'))
        actual = Calificacion.objects.get()
        eliminar_calificacion(
            usuario=self.admin, calificacion_id=actual.pk,
            version=version_de(actual))
        self.assert_nada_grabado(carga, self.foto())

    def test_corredora_desactivada_tras_la_vista_previa(self):
        carga = self.preparar()
        Corredora.objects.filter(pk=self.a.pk).update(activa=False)
        self.assert_nada_grabado(carga, self.foto())

    def test_fallo_a_mitad_no_graba_nada(self):
        """CP-S-07."""
        carga = self.preparar()
        original = DetalleFactor.objects.bulk_create
        llamadas = []

        def fallar_la_segunda(*args, **kwargs):
            llamadas.append(1)
            if len(llamadas) == 2:
                raise DatabaseError('fallo simulado')
            return original(*args, **kwargs)

        with mock.patch.object(
                DetalleFactor.objects, 'bulk_create',
                side_effect=fallar_la_segunda):
            self.assert_nada_grabado(carga, self.foto(), DatabaseError)

    def test_fallo_de_auditoria_no_graba_nada(self):
        carga = self.preparar()
        with mock.patch(
                'calificaciones.servicios.registrar',
                side_effect=DatabaseError('fallo simulado')):
            self.assert_nada_grabado(carga, self.foto(), DatabaseError)


@tag('bd')
class PantallasTests(DatosCarga):
    def setUp(self):
        self.client.force_login(self.admin)

    def subir(self, contenido=None, nombre='prueba.csv', **campos):
        datos = {
            'corredora': self.a.pk, 'tipo': MONTOS,
            'archivo': SimpleUploadedFile(
                nombre, contenido or archivo(fila(), fila(secuencia='9999'))),
            **campos}
        return self.client.post(INICIO, datos)

    def test_flujo_completo(self):
        respuesta = self.subir()
        carga = CargaCSV.objects.get()
        previa = reverse('cargas:carga', args=[carga.pk])
        self.assertRedirects(respuesta, previa, fetch_redirect_response=False)
        pagina = self.client.get(previa)
        self.assertContains(pagina, 'Se crearán 1')
        self.assertContains(pagina, 'La secuencia debe ser mayor')
        self.assertContains(pagina, 'Grabar 1 fila')
        self.assertEqual(
            [f.resultado for f in pagina.context['filas']],
            ['Crear', 'Con error'])
        confirmar = reverse('cargas:confirmar', args=[carga.pk])
        self.assertEqual(self.client.post(confirmar).status_code, 400)
        self.assertEqual(self.client.get(confirmar).status_code, 405)
        self.assertFalse(Calificacion.objects.exists())
        final = self.client.post(confirmar, {'confirmo': 'si'}, follow=True)
        self.assertContains(final, 'Carga grabada')
        self.assertEqual(
            [f.resultado for f in final.context['filas']],
            ['Creada', 'No grabada: con error'])
        self.assertContains(final, reverse(
            'calificaciones:detalle', args=[Calificacion.objects.get().pk]))
        repetida = self.client.post(confirmar, {'confirmo': 'si'})
        self.assertContains(repetida, 'ya se grabó', status_code=409)
        self.assertEqual(Calificacion.objects.count(), 1)

    def test_errores_de_archivo(self):
        for opciones, texto in (
                ({'nombre': 'datos.xlsx'}, 'debe ser .csv'),
                ({'contenido': b'PK\x03\x04'}, 'no es un CSV'),
                ({'tipo': 'X'}, 'Escoja una opción válida'),
                ({'corredora': 'x'}, 'Seleccione una corredora de la lista')):
            with self.subTest(texto):
                respuesta = self.subir(**opciones)
                self.assertContains(respuesta, texto)
                self.assertNotContains(respuesta, 'Traceback')
        self.assertFalse(CargaCSV.objects.exists())

    @override_settings(NUAM_CSV_MAXIMO_BYTES=100)
    def test_tamano_maximo(self):
        """CP-S-02."""
        self.assertContains(self.subir(), 'tamaño máximo')
        self.assertFalse(CargaCSV.objects.exists())

    def test_peticion_demasiado_grande_no_llega_a_la_vista(self):
        with override_settings(NUAM_PETICION_MAXIMA_BYTES=100):
            self.assertEqual(self.subir().status_code, 413)
        self.assertFalse(CargaCSV.objects.exists())

    def test_contenido_escapado(self):
        self.subir(archivo(fila(instrumento='<script>x</script>')))
        carga = CargaCSV.objects.get()
        pagina = self.client.get(reverse('cargas:carga', args=[carga.pk]))
        self.assertNotContains(pagina, '<SCRIPT>')

    def test_descargas(self):
        self.subir()
        carga = CargaCSV.objects.get()
        original = self.client.get(
            reverse('cargas:original', args=[carga.pk]))
        self.assertEqual(
            hashlib.sha256(original.content).hexdigest(), carga.sha256)
        self.assertIn('attachment', original['Content-Disposition'])
        self.assertEqual(original['X-Content-Type-Options'], 'nosniff')
        for tipo in ('montos', 'factores'):
            ejemplo = self.client.get(
                reverse('cargas:plantilla', args=[tipo]))
            self.subir(ejemplo.content, tipo=tipo.upper())
            nueva = CargaCSV.objects.exclude(pk=carga.pk).first()
            self.assertEqual(
                list(nueva.filas.values_list('accion', flat=True))[:1],
                ['CREAR'])
        self.assertEqual(self.client.get(
            reverse('cargas:plantilla', args=['otro'])).status_code, 404)

    def rutas_de(self, carga):
        return [reverse(f'cargas:{n}', args=[carga.pk])
                for n in ('carga', 'confirmar', 'original')]

    def test_ajeno_sin_rol_y_anonimo_sin_acceso(self):
        """CP-R-01 y D-30."""
        self.subir()
        carga = CargaCSV.objects.get()
        antes = self.foto()
        self.client.force_login(
            crear_usuario('corredor_b_carga', CORREDOR, self.b))
        ver, confirmar, original = self.rutas_de(carga)
        for ruta in (ver, original):
            self.assertEqual(self.client.get(ruta).status_code, 404)
        self.assertEqual(self.client.post(
            confirmar, {'confirmo': 'si'}).status_code, 404)
        self.assertNotContains(self.client.get(INICIO), ver)
        rutas = [INICIO, reverse('cargas:plantilla', args=['montos']),
                 *self.rutas_de(carga)]
        self.client.force_login(crear_usuario('sin_rol_pantallas'))
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code, 403)
        self.client.logout()
        for ruta in rutas:
            self.assertEqual(self.client.get(ruta).status_code, 302)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(CargaCSV.objects.count(), 1)

    def test_corredor_carga_por_pantalla(self):
        self.client.force_login(self.corredor)
        self.assertNotContains(self.client.get(INICIO), str(self.b.pk))
        self.assertContains(self.subir(corredora=self.b.pk), 'Seleccione')
        self.assertFalse(CargaCSV.objects.exists())
        self.subir()
        carga = CargaCSV.objects.get()
        ver, confirmar, original = self.rutas_de(carga)
        self.assertContains(self.client.get(INICIO), ver)
        self.assertEqual(self.client.get(original).status_code, 200)
        self.assertEqual(self.client.post(
            confirmar, {'confirmo': 'si'}).status_code, 302)
        self.assertEqual(Calificacion.objects.get().corredora, self.a)

    def test_enlaces_segun_el_rol(self):
        lista = reverse('calificaciones:lista')
        auditoria = reverse('auditoria:lista')
        for enlace in (INICIO, auditoria):
            self.assertContains(self.client.get(lista), f'href="{enlace}"')
        self.client.force_login(self.corredor)
        self.assertContains(self.client.get(lista), f'href="{INICIO}"')
        self.assertNotContains(self.client.get(lista), f'href="{auditoria}"')
        self.assertEqual(self.client.get(auditoria).status_code, 403)

    def test_exige_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.admin)
        self.subir()
        carga = CargaCSV.objects.get()
        for ruta in (INICIO, reverse('cargas:confirmar', args=[carga.pk])):
            self.assertEqual(cliente.post(
                ruta, {'confirmo': 'si'}).status_code, 403)
        self.assertFalse(Calificacion.objects.exists())
