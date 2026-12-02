"""Asistente de ingreso: pantallas, navegación y seguridad. Base temporal.

ING-01 a ING-06, CAL-03, VAL-01 a VAL-03, CP-11-01 a 04, CP-A-05 a 08,
CP-R-01 y CP-R-02. Datos ficticios.

Las pruebas reenvían el formulario tal como lo haría un navegador: leen los
campos del HTML recibido.
"""
from decimal import Decimal
from html.parser import HTMLParser

from django.test import Client, tag
from django.urls import reverse

from auditoria.models import Auditoria
from calificaciones.models import Calificacion
from cuentas.roles import CORREDOR
from cuentas.tests.test_acceso import crear_usuario

from .test_calculo import MONTOS_EXCEDE, MONTOS_HDU
from .test_ingreso_servicio import DatosIngreso

INGRESAR = reverse('calificaciones:ingresar')
LISTA = reverse('calificaciones:lista')


class LectorFormulario(HTMLParser):
    """Valores que enviaría el navegador desde el formulario del asistente."""

    def __init__(self, html):
        super().__init__()
        self.datos = {}
        self.botones = []
        self._dentro = False
        self._area = self._select = None
        self.feed(html)

    def handle_starttag(self, etiqueta, atributos):
        a = dict(atributos)
        if etiqueta == 'form':
            self._dentro = 'ingreso' in (a.get('class') or '')
        if not self._dentro:
            return
        if etiqueta == 'input':
            tipo = a.get('type', 'text')
            if a.get('name') == 'csrfmiddlewaretoken':
                return
            if tipo in ('radio', 'checkbox') and 'checked' not in a:
                return
            self.datos[a['name']] = a.get('value') or ''
        elif etiqueta == 'textarea':
            self._area = a['name']
            self.datos[self._area] = ''
        elif etiqueta == 'select':
            self._select = a['name']
            self.datos[self._select] = ''
        elif etiqueta == 'option' and 'selected' in a:
            self.datos[self._select] = a.get('value') or ''
        elif etiqueta == 'button' and a.get('name') == 'accion':
            self.botones.append(a['value'])

    def handle_data(self, texto):
        if self._area:
            self.datos[self._area] += texto

    def handle_endtag(self, etiqueta):
        if etiqueta == 'form':
            self._dentro = False
        elif etiqueta == 'textarea' and self._area:
            # El navegador ignora el salto inicial del área de texto.
            self.datos[self._area] = self.datos[self._area].removeprefix('\n')
            self._area = None


class Asistente(DatosIngreso):
    def setUp(self):
        self.client.force_login(self.admin)

    def leer(self, respuesta):
        return LectorFormulario(respuesta.content.decode())

    def abrir(self):
        return self.client.get(INGRESAR)

    def enviar(self, respuesta, accion='siguiente', **cambios):
        """Reenvía el formulario recibido con los cambios de la persona."""
        datos = self.leer(respuesta).datos
        datos.update(cambios)
        datos['accion'] = accion
        return self.client.post(INGRESAR, datos)

    def antecedentes(self, metodo='montos', **cambios):
        datos = {
            'corredora': str(self.a.pk),
            'instrumento': str(self.instrumento.pk),
            'ejercicio': '2025', 'secuencia': '10001', 'metodo': metodo,
        }
        datos.update(cambios)
        return datos

    def paso_2(self, **cambios):
        return self.enviar(self.abrir(), **self.antecedentes(**cambios))

    def paso_3(self, montos=None, **cambios):
        montos = {8: '60000', 9: '40000'} if montos is None else montos
        return self.enviar(self.paso_2(**cambios), **{
            f'm{columna}': valor for columna, valor in montos.items()})

    def paso_3_directo(self, **cambios):
        return self.enviar(
            self.abrir(), **self.antecedentes('factores', **cambios))

    def grabar(self, respuesta, **cambios):
        cambios.setdefault('confirmo', 'si')
        return self.enviar(respuesta, 'grabar', **cambios)

    def en_paso(self, respuesta, numero):
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.leer(respuesta).datos['paso'], str(numero))

    def sin_grabar(self):
        self.assertEqual(Calificacion.objects.count(), 0)
        self.assertEqual(Auditoria.objects.count(), 0)


@tag('bd')
class AccesoTests(Asistente):
    def test_sin_sesion_redirige(self):
        respuesta = Client().get(INGRESAR)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse('cuentas:ingresar'), respuesta.url)

    def test_sin_rol_recibe_403_por_get_y_post(self):
        """CP-R-01: aunque envíe un formulario completo y bien formado."""
        revisado = self.leer(self.paso_3()).datos
        self.client.force_login(crear_usuario('sin_rol_vistas'))
        self.assertEqual(self.client.get(INGRESAR).status_code, 403)
        for accion in ('siguiente', 'atras', 'grabar'):
            with self.subTest(accion=accion):
                respuesta = self.client.post(INGRESAR, {
                    **revisado, 'accion': accion, 'confirmo': 'si'})
                self.assertEqual(respuesta.status_code, 403)
        self.sin_grabar()

    def test_corredor_solo_ve_su_corredora(self):
        self.client.force_login(self.corredor)
        respuesta = self.abrir()
        self.assertContains(respuesta, self.a.nombre)
        self.assertNotContains(respuesta, str(self.b.pk))

    def test_corredor_no_ingresa_en_otra_corredora(self):
        """D-30: manipular el formulario no cambia el permiso."""
        self.client.force_login(self.corredor)
        revisado = self.leer(self.paso_3()).datos
        respuesta = self.client.post(INGRESAR, {
            **revisado, 'corredora': str(self.b.pk), 'accion': 'grabar',
            'confirmo': 'si'})
        self.assertContains(respuesta, 'Paso 1')
        self.sin_grabar()

    def test_corredor_ingresa_por_pantalla(self):
        self.client.force_login(self.corredor)
        respuesta = self.grabar(self.paso_3())
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Calificacion.objects.get().corredora, self.a)
        self.assertEqual(
            Auditoria.objects.get().usuario_nombre, 'corredor_a')

    def test_menu_segun_quien_gestiona(self):
        """CP-R-02."""
        for usuario in (self.admin, self.corredor):
            self.client.force_login(usuario)
            self.assertContains(self.client.get(LISTA), INGRESAR)
        self.client.force_login(
            crear_usuario('inactiva_vistas', CORREDOR, self.inactiva))
        self.assertNotContains(self.client.get(LISTA), INGRESAR)

    def test_exige_csrf(self):
        estricto = Client(enforce_csrf_checks=True)
        estricto.force_login(self.admin)
        respuesta = estricto.post(
            INGRESAR, {**self.antecedentes(), 'paso': '1'})
        self.assertEqual(respuesta.status_code, 403)

    def test_sin_cache_y_solo_get_o_post(self):
        self.assertIn('no-store', self.abrir()['Cache-Control'])
        self.assertEqual(self.client.put(INGRESAR).status_code, 405)

    def test_get_con_parametros_no_graba(self):
        self.client.get(INGRESAR, {**self.antecedentes(), 'accion': 'grabar'})
        self.sin_grabar()


@tag('bd')
class PasoUnoTests(Asistente):
    def test_formulario_inicial(self):
        respuesta = self.abrir()
        self.assertContains(respuesta, 'Paso 1')
        self.assertContains(respuesta, 'catálogo provisional')
        self.assertContains(respuesta, 'INSTR-01 · mercado ACN')
        # Ni corredoras inactivas ni instrumentos retirados.
        self.assertNotContains(respuesta, 'Corredora inactiva')
        self.assertNotContains(respuesta, 'INSTR-02')

    def test_secuencia_9999_marca_el_campo(self):
        """CP-11-03."""
        respuesta = self.paso_2(secuencia='9999')
        self.en_paso(respuesta, 1)
        self.assertEqual(
            list(respuesta.context['form'].errors), ['secuencia'])
        self.assertContains(respuesta, 'mayor que 10000')
        self.assertContains(respuesta, 'aria-invalid="true"')

    def test_obligatorios(self):
        respuesta = self.client.post(INGRESAR, {'paso': '1'})
        self.assertEqual(
            sorted(respuesta.context['form'].errors),
            ['corredora', 'ejercicio', 'instrumento', 'metodo', 'secuencia'])

    def test_corredora_falsificada(self):
        """CP-A-08."""
        for valor in (str(self.inactiva.pk), 'x', ''):
            with self.subTest(valor=valor):
                respuesta = self.paso_2(corredora=valor)
                self.en_paso(respuesta, 1)
                self.assertIn('corredora', respuesta.context['form'].errors)

    def test_valor_historico_ambiguo(self):
        respuesta = self.paso_2(valor_historico='1.000')
        self.en_paso(respuesta, 1)
        self.assertContains(respuesta, 'es ambiguo')

    def test_duplicado_avisa_desde_el_paso_1(self):
        existente = self.crear()
        respuesta = self.paso_2()
        self.en_paso(respuesta, 1)
        self.assertContains(respuesta, 'Ya existe una calificación activa')
        self.assertContains(respuesta, reverse(
            'calificaciones:detalle', args=[existente.pk]))


@tag('bd')
class MontosTests(Asistente):
    def test_paso_2_con_ejemplos_y_30_columnas(self):
        respuesta = self.paso_2()
        self.en_paso(respuesta, 2)
        self.assertContains(respuesta, 'No use separador de miles')
        datos = self.leer(respuesta).datos
        self.assertTrue(all(f'm{c}' in datos for c in range(8, 38)))
        self.assertNotIn('class="error"', respuesta.content.decode())

    def test_monto_ambiguo_marca_la_columna(self):
        respuesta = self.paso_3({8: '192.770', 9: '1'})
        self.en_paso(respuesta, 2)
        self.assertEqual(list(respuesta.context['form'].errors), ['m8'])
        self.assertContains(respuesta, 'escriba 192770')

    def test_divisor_cero_avisa_sin_fallar(self):
        """CAL-03."""
        for montos in ({}, {20: '5'}):
            with self.subTest(montos=montos):
                respuesta = self.paso_3(montos)
                self.en_paso(respuesta, 2)
                self.assertContains(respuesta, 'suman 0')

    def test_ejemplo_del_hdu_se_revisa_y_graba(self):
        """CP-11-01."""
        revision = self.paso_3(
            MONTOS_HDU, fecha_pago='2025-05-15', numero_dividendo='7',
            valor_historico='1500,5', descripcion='Línea 1\nLínea 2')
        self.en_paso(revision, 3)
        self.sin_grabar()
        datos = self.leer(revision).datos
        self.assertEqual(datos['f8'], '0,52277431')
        self.assertEqual(datos['f25'], '0,19335488')
        self.assertContains(revision, '192.770.580')
        self.assertContains(revision, '1,00000000')
        self.assertContains(revision, 'Confirmar y grabar')

        respuesta = self.grabar(revision)
        calificacion = Calificacion.objects.get()
        self.assertRedirects(respuesta, reverse(
            'calificaciones:detalle', args=[calificacion.pk]),
            fetch_redirect_response=False)
        self.assertEqual(
            calificacion.detalles.get(columna=8).factor,
            Decimal('0.52277431'))
        self.assertEqual(calificacion.valor_historico, Decimal('1500.5'))
        self.assertEqual(
            calificacion.descripcion.splitlines(), ['Línea 1', 'Línea 2'])
        self.assertEqual(Auditoria.objects.count(), 1)
        final = self.client.get(respuesta.url)
        self.assertContains(final, 'registrada en la auditoría')
        self.assertContains(final, 'Calculado')
        lista = self.client.get(LISTA, {
            'mercado': calificacion.evento.instrumento.mercado,
            'origen': 'TODOS', 'ejercicio': calificacion.evento.ejercicio})
        self.assertContains(lista, final.request['PATH_INFO'])

    def test_redondeo_excedido_exige_ajuste_manual(self):
        """CP-A-03 y D-05: no se compensa."""
        excedida = self.paso_3(MONTOS_EXCEDE)
        self.assertContains(excedida, '1,00000001')
        self.assertNotIn('grabar', self.leer(excedida).botones)
        forzada = self.grabar(excedida)
        self.en_paso(forzada, 3)
        self.sin_grabar()

        ajustada = self.enviar(excedida, f9='0,60390763')
        self.assertContains(ajustada, 'Columnas ajustadas a mano')
        self.assertIn('grabar', self.leer(ajustada).botones)
        self.assertEqual(self.grabar(ajustada).status_code, 302)
        nuevos = Auditoria.objects.get().valores_nuevos
        self.assertEqual(nuevos['origen_factores'], 'AJUSTADO')
        self.assertEqual(
            nuevos['factores_calculados_ajustados'], {'9': '0.60390764'})
        calificacion = Calificacion.objects.get()
        self.assertContains(
            self.client.get(reverse(
                'calificaciones:detalle', args=[calificacion.pk])),
            'calculado: 0,60390764')


@tag('bd')
class DirectoTests(Asistente):
    def test_omite_el_paso_2_y_exige_revision(self):
        """ING-05 y CP-A-05."""
        inicio = self.paso_3_directo()
        self.en_paso(inicio, 3)
        self.assertContains(inicio, 'no aplica')
        self.assertEqual(self.leer(inicio).botones,
                         ['siguiente', 'atras', 'siguiente'])
        revisado = self.enviar(inicio, f8='0,6', f9='0,4')
        self.assertIn('grabar', self.leer(revisado).botones)
        self.sin_grabar()
        self.assertEqual(self.grabar(revisado).status_code, 302)
        calificacion = Calificacion.objects.get()
        self.assertFalse(
            calificacion.detalles.exclude(monto__isnull=True).exists())

    def test_suma_1_10_no_graba(self):
        """CP-11-02 y CP-A-07."""
        mala = self.enviar(
            self.paso_3_directo(), f8='0,60000000', f9='0,50000000')
        self.assertContains(mala, '1,10000000')
        self.assertNotIn('grabar', self.leer(mala).botones)
        self.grabar(mala)
        self.sin_grabar()

    def test_formato_de_factor_marca_la_columna(self):
        mala = self.enviar(self.paso_3_directo(), f8='abc')
        self.assertEqual(list(mala.context['form'].errors), ['f8'])
        self.sin_grabar()

    def test_todos_en_cero_avisa(self):
        revisado = self.enviar(self.paso_3_directo())
        self.assertContains(revisado, 'Todos los factores están en 0')


@tag('bd')
class ConfirmacionTests(Asistente):
    def test_exige_casilla(self):
        respuesta = self.grabar(self.paso_3(), confirmo='')
        self.assertContains(respuesta, 'casilla de confirmación')
        self.sin_grabar()

    def test_no_graba_sin_revision_previa(self):
        datos = self.leer(self.paso_3()).datos
        for revision in ('', 'firma-falsa'):
            with self.subTest(revision=revision):
                respuesta = self.client.post(INGRESAR, {
                    **datos, 'revision': revision, 'accion': 'grabar',
                    'confirmo': 'si'})
                self.en_paso(respuesta, 3)
                self.sin_grabar()

    def test_no_graba_datos_distintos_de_los_revisados(self):
        revisado = self.paso_3()
        for cambios in (
                {'f8': '0,5'}, {'m9': '39999'}, {'secuencia': '10002'},
                {'corredora': str(self.b.pk)}, {'descripcion': 'otra'}):
            with self.subTest(cambios=cambios):
                respuesta = self.grabar(revisado, **cambios)
                self.assertContains(respuesta, 'Revíselos y')
                self.sin_grabar()

    def test_revision_de_otro_usuario_no_sirve(self):
        revisado = self.paso_3()
        otro = type(self.admin).objects.create_user(username='otro_admin')
        otro.groups.set(self.admin.groups.all())
        self.client.force_login(otro)
        self.grabar(revisado)
        self.sin_grabar()

    def test_doble_envio_graba_una_sola_vez(self):
        revisado = self.paso_3()
        self.assertEqual(self.grabar(revisado).status_code, 302)
        repetido = self.grabar(revisado)
        self.assertContains(repetido, 'Ya existe una calificación activa')
        self.assertEqual(Calificacion.objects.count(), 1)
        self.assertEqual(Auditoria.objects.count(), 1)

    def test_duplicado_creado_mientras_se_revisaba(self):
        revisado = self.paso_3()
        self.crear()
        respuesta = self.grabar(revisado)
        self.assertContains(respuesta, 'Ya existe una calificación activa')
        self.assertEqual(Calificacion.objects.count(), 1)

    def test_intro_no_graba(self):
        self.assertEqual(self.leer(self.paso_3()).botones[0], 'siguiente')


@tag('bd')
class NavegacionTests(Asistente):
    """ING-06 y CP-A-06."""

    def test_volver_conserva_todo(self):
        paso3 = self.paso_3(
            descripcion='Nota', fecha_pago='2025-05-15', ejercicio='2026')
        ajustado = self.enviar(paso3, f9='0,39')
        paso2 = self.enviar(ajustado, 'atras')
        self.en_paso(paso2, 2)
        self.assertEqual(self.leer(paso2).datos['m8'], '60000')
        paso1 = self.enviar(paso2, 'atras')
        self.en_paso(paso1, 1)
        datos = self.leer(paso1).datos
        self.assertEqual(datos['descripcion'], 'Nota')
        self.assertEqual(datos['fecha_pago'], '2025-05-15')
        self.assertEqual(datos['ejercicio'], '2026')
        self.assertEqual(datos['corredora'], str(self.a.pk))
        self.assertEqual(datos['m9'], '40000')
        # Sin cambiar los montos, el ajuste sigue ahí.
        otra_vez = self.enviar(self.enviar(paso1))
        self.assertEqual(self.leer(otra_vez).datos['f9'], '0,39')
        self.sin_grabar()

    def test_cambiar_montos_recalcula_y_avisa(self):
        ajustado = self.enviar(self.paso_3(), f9='0,39')
        paso2 = self.enviar(ajustado, 'atras')
        nuevo = self.enviar(paso2, m9='60000')
        self.assertEqual(self.leer(nuevo).datos['f9'], '0,50000000')
        self.assertContains(nuevo, 'se calcularon de nuevo')

    def test_volver_no_exige_datos_validos(self):
        paso2 = self.paso_2()
        paso1 = self.enviar(paso2, 'atras', m8='abc')
        self.en_paso(paso1, 1)
        self.assertEqual(self.leer(paso1).datos['m8'], 'abc')

    def test_factores_directos_vuelven_al_paso_1(self):
        revisado = self.enviar(self.paso_3_directo(), f8='0,6')
        paso1 = self.enviar(revisado, 'atras')
        self.en_paso(paso1, 1)
        otra_vez = self.enviar(paso1)
        self.assertEqual(self.leer(otra_vez).datos['f8'], '0,6')

    def test_texto_con_html_se_escapa(self):
        revision = self.paso_3(descripcion='"><script>alert(1)</script>')
        self.assertNotContains(revision, '<script>alert(1)')
