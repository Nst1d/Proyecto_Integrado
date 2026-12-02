"""Pantallas de modificación y eliminación: flujo y seguridad. Base temporal.

MOD-01 a MOD-05, ELI-01, ELI-04, VAL-01, CP-12-01 a 03, CP-R-01, CP-R-04,
IDOR/BOLA, CSRF y formularios manipulados. Datos ficticios.
"""
from decimal import Decimal

from django.test import Client, tag
from django.urls import reverse

from auditoria.models import Auditoria
from calificaciones.models import Calificacion, EventoCapital
from cuentas.roles import CORREDOR
from cuentas.tests.test_acceso import crear_usuario

from .test_edicion_servicio import DatosEdicion
from .test_ingreso_vistas import LectorFormulario

D = Decimal
LISTA = reverse('calificaciones:lista')


class Pantallas(DatosEdicion):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.url = self.ruta('modificar')
        self.url_eliminar = self.ruta('eliminar')
        self.detalle = self.ruta('detalle')

    def ruta(self, nombre, calificacion=None):
        pk = (calificacion or self.calificacion).pk
        return reverse(f'calificaciones:{nombre}', args=[pk])

    def leer(self, respuesta):
        return LectorFormulario(respuesta.content.decode())

    def abrir(self):
        return self.client.get(self.url)

    def enviar(self, respuesta, accion='siguiente', **cambios):
        datos = self.leer(respuesta).datos
        datos.update(cambios)
        datos['accion'] = accion
        return self.client.post(self.url, datos)

    def paso_2(self, **cambios):
        return self.enviar(self.abrir(), **cambios)

    def paso_3(self, **montos):
        return self.enviar(self.paso_2(), **montos)

    def confirmar(self, respuesta, **cambios):
        cambios.setdefault('confirmo', 'si')
        return self.enviar(respuesta, 'grabar', **cambios)

    def sin_cambios(self, antes):
        self.assertEqual(self.foto(), antes)

    def bolsa(self):
        return Calificacion.objects.create(
            evento=self.calificacion.evento, origen='BOLSA')


@tag('bd')
class FlujoDeModificacionTests(Pantallas):
    def test_paso_1_precargado_sin_campos_de_identificacion(self):
        respuesta = self.abrir()
        datos = self.leer(respuesta).datos
        self.assertContains(respuesta, 'Identificación (no se modifica)')
        self.assertContains(respuesta, 'Corredora A')
        self.assertEqual(datos['descripcion'], 'Original')
        self.assertEqual(datos['numero_dividendo'], '1')
        self.assertEqual(datos['metodo'], 'montos')
        self.assertEqual(datos['m8'], '60000')
        self.assertEqual(datos['f8'], '0,60000000')
        self.assertTrue(datos['version'])
        for campo in (
                'corredora', 'instrumento', 'ejercicio', 'secuencia',
                'mercado'):
            self.assertNotIn(campo, datos)

    def test_paso_2_muestra_los_montos_actuales(self):
        datos = self.leer(self.paso_2()).datos
        self.assertEqual((datos['m8'], datos['m9']), ('60000', '40000'))

    def test_sin_cambios_no_ofrece_confirmar(self):
        respuesta = self.paso_3()
        self.assertNotIn('grabar', self.leer(respuesta).botones)
        self.assertContains(respuesta, 'Todavía no hay cambios')

    def test_envio_forzado_sin_cambios(self):
        antes = self.foto()
        respuesta = self.confirmar(self.paso_3())
        self.assertEqual(respuesta.status_code, 200)
        self.sin_cambios(antes)

    def test_recalcula_muestra_cambios_y_graba(self):
        """CP-12-01."""
        respuesta = self.paso_3(m8='75000', m9='25000')
        self.assertEqual(self.leer(respuesta).datos['f8'], '0,75000000')
        self.assertContains(respuesta, 'Cambios respecto de lo guardado')
        self.assertContains(respuesta, 'Confirmar modificación')
        self.assertEqual(
            [c['columna'] for c in respuesta.context['columnas_cambiadas']],
            [8, 9])
        self.assertEqual(Auditoria.objects.count(), 1)

        final = self.confirmar(respuesta)
        self.assertRedirects(final, self.detalle, fetch_redirect_response=False)
        self.assertEqual(
            self.actual().detalles.get(columna=8).factor, D('0.75'))
        self.assertEqual(
            Auditoria.objects.filter(accion='MODIFICAR').count(), 1)
        self.assertContains(
            self.client.get(self.detalle), 'Calificación modificada')

    def test_conserva_ajustes_si_los_montos_no_cambian(self):
        self.modificar(factores={8: '0,75', 9: '0,2'})
        respuesta = self.paso_3()
        self.assertEqual(self.leer(respuesta).datos['f9'], '0,20000000')
        self.assertContains(respuesta, 'Columnas ajustadas a mano')

    def test_solo_descripcion(self):
        respuesta = self.enviar(self.abrir(), descripcion='Nueva')
        respuesta = self.enviar(respuesta)
        self.assertEqual(
            [c['campo'] for c in respuesta.context['cambios']],
            ['Descripción'])
        self.confirmar(respuesta)
        self.assertEqual(self.actual().descripcion, 'Nueva')

    def test_suma_mayor_que_uno_no_se_puede_confirmar(self):
        """CP-11-02 aplicado a la modificación."""
        antes = self.foto()
        respuesta = self.enviar(self.paso_3(), f8='0,6', f9='0,5')
        self.assertContains(respuesta, '1,10000000')
        self.assertNotIn('grabar', self.leer(respuesta).botones)
        self.confirmar(respuesta)
        self.sin_cambios(antes)

    def test_montos_ambiguos(self):
        respuesta = self.paso_3(m8='192.770')
        self.assertEqual(self.leer(respuesta).datos['paso'], '2')
        self.assertContains(respuesta, 'es ambiguo')

    def test_exige_la_casilla(self):
        antes = self.foto()
        respuesta = self.confirmar(self.paso_3(m8='1'), confirmo='')
        self.assertContains(respuesta, 'Marque la casilla')
        self.sin_cambios(antes)

    def test_solo_graba_lo_revisado(self):
        antes = self.foto()
        respuesta = self.confirmar(self.paso_3(m8='1'), f8='0,00000001')
        self.assertContains(respuesta, 'cambiaron desde la última revisión')
        self.sin_cambios(antes)

    def test_revision_falsificada(self):
        antes = self.foto()
        self.confirmar(self.paso_3(m8='1'), revision='falsa')
        self.sin_cambios(antes)

    def test_volver_no_pierde_lo_escrito(self):
        respuesta = self.paso_3(m8='1')
        atras = self.enviar(respuesta, 'atras')
        self.assertEqual(self.leer(atras).datos['m8'], '1')
        inicio = self.enviar(atras, 'atras')
        datos = self.leer(inicio).datos
        self.assertEqual((datos['paso'], datos['m8']), ('1', '1'))
        self.assertEqual(datos['descripcion'], 'Original')

    def test_registro_de_factores_directos(self):
        self.modificar(montos=None, factores={8: '0,5'})
        inicial = self.abrir()
        self.assertEqual(self.leer(inicial).datos['metodo'], 'factores')
        respuesta = self.enviar(inicial)
        self.assertEqual(self.leer(respuesta).datos['paso'], '3')
        respuesta = self.enviar(respuesta, f8='0,4')
        self.confirmar(respuesta)
        self.assertEqual(
            self.actual().detalles.get(columna=8).factor, D('0.4'))

    def test_avisa_al_quitar_montos(self):
        respuesta = self.enviar(self.abrir(), metodo='factores')
        self.assertContains(respuesta, 'se dejan de guardar los montos')


@tag('bd')
class ConflictoTests(Pantallas):
    def test_cambio_ajeno_durante_la_edicion(self):
        revisado = self.paso_3(m8='1')
        self.modificar(descripcion='Cambio de otra sesión')
        antes = self.foto()
        respuesta = self.confirmar(revisado)
        self.assertContains(respuesta, 'cambió desde que', status_code=409)
        self.sin_cambios(antes)

    def test_version_reemplazada_no_sirve(self):
        revisado = self.paso_3(m8='1')
        self.modificar(descripcion='Cambio de otra sesión')
        antes = self.foto()
        # Con la versión nueva, la firma de la revisión ya no coincide.
        from calificaciones.servicios import version_de
        respuesta = self.confirmar(
            revisado, version=version_de(self.actual()))
        self.assertContains(respuesta, 'cambiaron desde la última revisión')
        self.sin_cambios(antes)

    def test_cambio_ajeno_antes_de_eliminar(self):
        pantalla = self.client.get(self.url_eliminar)
        version = pantalla.context['version']
        self.modificar()
        antes = self.foto()
        respuesta = self.client.post(
            self.url_eliminar, {'confirmo': 'si', 'version': version})
        self.assertContains(respuesta, 'cambió desde que', status_code=409)
        self.sin_cambios(antes)


@tag('bd')
class ManipulacionTests(Pantallas):
    def test_campos_identificadores_rechazan_todo_el_envio(self):
        revisado = self.paso_3(m8='1')
        antes = self.foto()
        eventos = EventoCapital.objects.count()
        for campo, valor in (
                ('corredora', str(self.b.pk)), ('corredora_id', 'x'),
                ('instrumento', str(self.retirado.pk)), ('mercado', 'XYZ'),
                ('ejercicio', '2030'), ('secuencia', '99999'),
                ('origen', 'BOLSA'), ('fuente', 'ARCHIVO'), ('activa', ''),
                ('secuencia', '10001')):
            with self.subTest(campo=campo, valor=valor):
                respuesta = self.confirmar(revisado, **{campo: valor})
                self.assertContains(
                    respuesta, 'no se pueden modificar', status_code=400)
        self.sin_cambios(antes)
        self.assertEqual(EventoCapital.objects.count(), eventos)

    def test_parametros_en_la_url_no_cambian_nada(self):
        antes = self.foto()
        self.client.get(self.url, {'secuencia': '99999', 'accion': 'grabar'})
        self.sin_cambios(antes)

    def test_corredor_de_otra_corredora_recibe_404(self):
        """D-30 y CP-12-02: lo ajeno responde igual que lo inexistente."""
        revisado = self.leer(self.paso_3(m8='1')).datos
        version = revisado['version']
        antes = self.foto()
        self.client.force_login(
            crear_usuario('corredor_b_vistas', CORREDOR, self.b))
        inexistente = '00000000-0000-0000-0000-000000000000'
        for pk in (self.calificacion.pk, inexistente):
            for nombre in ('modificar', 'eliminar'):
                url = reverse(f'calificaciones:{nombre}', args=[pk])
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 404)
                    self.assertEqual(self.client.post(url, {
                        **revisado, 'accion': 'grabar', 'confirmo': 'si',
                        'version': version}).status_code, 404)
        self.sin_cambios(antes)

    def test_corredor_modifica_y_elimina_la_propia_por_pantalla(self):
        self.client.force_login(self.corredor)
        respuesta = self.confirmar(self.paso_3(m8='75000', m9='25000'))
        self.assertRedirects(
            respuesta, self.detalle, fetch_redirect_response=False)
        pantalla = self.client.get(self.url_eliminar)
        respuesta = self.client.post(self.url_eliminar, {
            'version': pantalla.context['version'], 'confirmo': 'si'})
        self.assertEqual(respuesta.status_code, 302)
        self.assertFalse(self.actual().activa)
        self.assertEqual(
            Auditoria.objects.filter(usuario_nombre='corredor_a').count(), 2)

    def test_corredor_sigue_leyendo_solo_lo_permitido(self):
        ajena = self.crear(corredora_id=self.b.pk)
        bolsa = self.bolsa()
        self.client.force_login(self.corredor)
        self.assertEqual(self.client.get(self.detalle).status_code, 200)
        self.assertEqual(
            self.client.get(self.ruta('detalle', bolsa)).status_code, 200)
        self.assertEqual(
            self.client.get(self.ruta('detalle', ajena)).status_code, 404)

    def test_sin_sesion_redirige(self):
        antes = self.foto()
        for url in (self.url, self.url_eliminar):
            for respuesta in (
                    Client().get(url),
                    Client().post(url, {'confirmo': 'si'})):
                self.assertEqual(respuesta.status_code, 302)
                self.assertIn(reverse('cuentas:ingresar'), respuesta.url)
        self.sin_cambios(antes)

    def test_exige_csrf(self):
        estricto = Client(enforce_csrf_checks=True)
        estricto.force_login(self.admin)
        antes = self.foto()
        for url in (self.url, self.url_eliminar):
            with self.subTest(url=url):
                respuesta = estricto.post(url, {
                    'paso': '1', 'confirmo': 'si',
                    'version': self.leer(self.abrir()).datos['version']})
                self.assertEqual(respuesta.status_code, 403)
        self.sin_cambios(antes)

    def test_bolsa_403_y_sin_botones(self):
        bolsa = self.bolsa()
        antes = self.foto()
        for nombre in ('modificar', 'eliminar'):
            url = self.ruta(nombre, bolsa)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(
                url, {'confirmo': 'si'}).status_code, 403)
        self.sin_cambios(antes)
        respuesta = self.client.get(self.ruta('detalle', bolsa))
        self.assertContains(respuesta, 'no se modifican ni se eliminan')
        self.assertNotContains(respuesta, self.ruta('modificar', bolsa))

    def test_inexistente_o_eliminada_404(self):
        self.eliminar()
        inexistente = '00000000-0000-0000-0000-000000000000'
        for pk in (inexistente, self.calificacion.pk):
            for nombre in ('modificar', 'eliminar', 'detalle'):
                url = reverse(f'calificaciones:{nombre}', args=[pk])
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 404)

    def test_metodos_no_admitidos_y_sin_cache(self):
        for url in (self.url, self.url_eliminar):
            self.assertIn('no-store', self.client.get(url)['Cache-Control'])
            self.assertEqual(self.client.put(url).status_code, 405)
            self.assertEqual(self.client.delete(url).status_code, 405)
        self.assertTrue(self.actual().activa)

    def test_botones_segun_quien_gestiona(self):
        for usuario in (self.admin, self.corredor):
            self.client.force_login(usuario)
            respuesta = self.client.get(self.detalle)
            self.assertContains(respuesta, self.url)
            self.assertContains(respuesta, self.url_eliminar)
        bolsa = self.bolsa()
        respuesta = self.client.get(self.ruta('detalle', bolsa))
        self.assertNotContains(respuesta, self.ruta('modificar', bolsa))
        self.assertNotContains(respuesta, self.ruta('eliminar', bolsa))


@tag('bd')
class EliminacionPantallaTests(Pantallas):
    def post(self, **datos):
        pantalla = self.client.get(self.url_eliminar)
        datos.setdefault('version', pantalla.context['version'])
        return self.client.post(self.url_eliminar, datos)

    def test_get_muestra_que_se_elimina_y_no_elimina(self):
        """ELI-01 y CP-R-04."""
        antes = self.foto()
        respuesta = self.client.get(self.url_eliminar, {'confirmo': 'si'})
        for texto in (
                'Corredora A', 'INSTR-01', '10001', 'Cancelar',
                'csrfmiddlewaretoken'):
            self.assertContains(respuesta, texto)
        self.sin_cambios(antes)

    def test_sin_confirmacion_no_elimina(self):
        antes = self.foto()
        respuesta = self.post()
        self.assertContains(respuesta, 'Marque la casilla')
        self.sin_cambios(antes)

    def test_confirmada_elimina_y_audita(self):
        """CP-12-03."""
        respuesta = self.post(confirmo='si')
        self.assertRedirects(respuesta, LISTA, fetch_redirect_response=False)
        self.assertFalse(self.actual().activa)
        self.assertEqual(
            Auditoria.objects.filter(accion='ELIMINAR').count(), 1)
        lista = self.client.get(LISTA, {
            'mercado': 'ACN', 'origen': 'TODOS', 'ejercicio': '2025'})
        self.assertContains(lista, 'Calificación eliminada')
        self.assertContains(lista, 'No se encontraron registros')
        self.assertNotContains(lista, self.detalle)

    def test_doble_envio(self):
        pantalla = self.client.get(self.url_eliminar)
        datos = {'confirmo': 'si', 'version': pantalla.context['version']}
        self.client.post(self.url_eliminar, datos)
        segundo = self.client.post(self.url_eliminar, datos)
        self.assertEqual(segundo.status_code, 404)
        self.assertEqual(
            Auditoria.objects.filter(accion='ELIMINAR').count(), 1)
