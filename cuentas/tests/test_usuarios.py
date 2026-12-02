"""Gestión de usuarios desde NUAM (HU-08). Datos ficticios."""
import secrets

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.test import Client, TestCase, tag
from django.urls import reverse

from cuentas.models import Corredora
from cuentas.permisos import corredora_de, rol_de
from cuentas.roles import ADMINISTRADOR, CORREDOR
from cuentas.servicios import CambioNoPermitido, guardar_usuario

from .test_acceso import CLAVE, INGRESAR, crear_usuario

LISTA = reverse('cuentas:usuarios')
NUEVO = reverse('cuentas:usuario_nuevo')
NUEVA_CLAVE = secrets.token_urlsafe(16)


def editar(usuario):
    return reverse('cuentas:usuario_editar', args=[usuario.pk])


@tag('bd')
class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Corredora.objects.create(nombre='Corredora A')
        cls.inactiva = Corredora.objects.create(
            nombre='Corredora cerrada', activa=False)
        cls.admin = crear_usuario('admin_usuarios', ADMINISTRADOR)
        cls.corredor = crear_usuario('corredor_usuarios', CORREDOR, cls.a)
        cls.tecnico = crear_usuario(
            'tecnico', ADMINISTRADOR, is_superuser=True, is_staff=True)

    def setUp(self):
        self.client.force_login(self.admin)

    def datos(self, **cambios):
        return {
            'username': 'nueva_persona', 'nombre': 'Nueva', 'apellido': '',
            'correo': 'nueva@ejemplo.test', 'rol': CORREDOR,
            'corredora': str(self.a.pk), 'activo': 'on',
            'clave': NUEVA_CLAVE, 'clave_repetida': NUEVA_CLAVE, **cambios}


class AltaTests(Base):
    def test_crea_corredor_que_puede_ingresar(self):
        respuesta = self.client.post(NUEVO, self.datos())
        self.assertRedirects(respuesta, LISTA, fetch_redirect_response=False)
        usuario = User.objects.get(username='nueva_persona')
        self.assertEqual(rol_de(usuario), CORREDOR)
        self.assertEqual(corredora_de(usuario), self.a)
        self.assertFalse(usuario.is_staff or usuario.is_superuser)
        self.assertEqual(Client().post(INGRESAR, {
            'username': 'nueva_persona', 'password': NUEVA_CLAVE,
        }).status_code, 302)

    def test_un_administrador_no_queda_con_corredora(self):
        self.client.post(NUEVO, self.datos(rol=ADMINISTRADOR))
        usuario = User.objects.get(username='nueva_persona')
        self.assertEqual(rol_de(usuario), ADMINISTRADOR)
        self.assertIsNone(corredora_de(usuario))

    def test_registro_sin_contrasena_ni_correo(self):
        self.client.post(NUEVO, self.datos())
        entrada = LogEntry.objects.get()
        self.assertEqual(entrada.user, self.admin)
        self.assertIn('rol: Corredor', entrada.change_message)
        for secreto in (NUEVA_CLAVE, 'nueva@ejemplo.test'):
            self.assertNotIn(secreto, entrada.change_message)

    def test_rechazos(self):
        casos = (
            {'username': 'ADMIN_usuarios'}, {'username': 'con espacio'},
            {'rol': ''}, {'rol': 'Superusuario'}, {'corredora': ''},
            {'corredora': str(self.inactiva.pk)}, {'correo': 'no-es-correo'},
            {'clave': '12345678', 'clave_repetida': '12345678'},
            {'clave_repetida': 'otra'}, {'clave': '', 'clave_repetida': ''})
        for caso in casos:
            with self.subTest(caso=caso):
                respuesta = self.client.post(NUEVO, self.datos(**caso))
                self.assertContains(respuesta, 'No se grabó nada')
        self.assertEqual(User.objects.count(), 3)
        self.assertFalse(LogEntry.objects.exists())

    def test_un_correo_por_cuenta(self):
        self.client.post(NUEVO, self.datos())
        self.assertContains(self.client.post(NUEVO, self.datos(
            username='otra', correo='NUEVA@ejemplo.test',
        )), 'Ese correo ya está en otra cuenta')
        self.assertFalse(User.objects.filter(username='otra').exists())

    def test_no_se_pueden_colar_privilegios(self):
        self.client.post(NUEVO, self.datos(
            is_superuser='on', is_staff='on', groups='1'))
        usuario = User.objects.get(username='nueva_persona')
        self.assertFalse(usuario.is_staff or usuario.is_superuser)
        self.assertEqual(usuario.groups.count(), 1)

    def test_la_contrasena_no_vuelve_a_la_pagina(self):
        respuesta = self.client.post(NUEVO, self.datos(corredora=''))
        self.assertNotContains(respuesta, NUEVA_CLAVE)


class CambioTests(Base):
    def cambiar(self, usuario, **cambios):
        datos = self.datos(clave='', clave_repetida='')
        datos.pop('username')
        datos.update(cambios)
        return self.client.post(editar(usuario), datos)

    def test_cambia_rol_y_conserva_la_contrasena(self):
        self.cambiar(self.corredor, rol=ADMINISTRADOR)
        usuario = User.objects.get(pk=self.corredor.pk)
        self.assertEqual(rol_de(usuario), ADMINISTRADOR)
        self.assertTrue(usuario.check_password(CLAVE))
        self.assertIn(
            'rol: Corredor → Administrador',
            LogEntry.objects.get().change_message)

    def test_desactivar_cierra_su_sesion(self):
        otro = Client()
        otro.force_login(self.corredor)
        datos = {'activo': ''}
        self.cambiar(self.corredor, **datos)
        self.assertEqual(
            otro.get(reverse('calificaciones:lista')).status_code, 302)

    def test_nueva_contrasena(self):
        self.cambiar(
            self.corredor, clave=NUEVA_CLAVE, clave_repetida=NUEVA_CLAVE)
        usuario = User.objects.get(pk=self.corredor.pk)
        self.assertTrue(usuario.check_password(NUEVA_CLAVE))
        mensaje = LogEntry.objects.get().change_message
        self.assertIn('contraseña cambiada', mensaje)
        self.assertNotIn(NUEVA_CLAVE, mensaje)

    def test_no_puede_quitarse_el_acceso(self):
        for cambios in ({'activo': '', 'rol': ADMINISTRADOR},
                        {'rol': CORREDOR}):
            with self.subTest(cambios=cambios):
                self.assertContains(
                    self.cambiar(self.admin, **cambios),
                    'No puede desactivar su propia cuenta')
        self.assertEqual(
            rol_de(User.objects.get(pk=self.admin.pk)), ADMINISTRADOR)

    def test_cambiar_la_propia_contrasena_mantiene_la_sesion(self):
        self.cambiar(
            self.admin, rol=ADMINISTRADOR, clave=NUEVA_CLAVE,
            clave_repetida=NUEVA_CLAVE)
        self.assertEqual(self.client.get(LISTA).status_code, 200)

    def test_el_superusuario_esta_protegido(self):
        self.assertEqual(
            self.client.get(editar(self.tecnico)).status_code, 403)
        self.assertEqual(self.cambiar(self.tecnico).status_code, 403)
        with self.assertRaises(PermissionDenied):
            guardar_usuario(
                actor=self.admin, usuario_id=self.tecnico.pk,
                rol=ADMINISTRADOR, activo=False)
        self.assertTrue(User.objects.get(pk=self.tecnico.pk).is_active)
        self.assertNotContains(
            self.client.get(LISTA), f'href="{editar(self.tecnico)}"')

    def test_un_administrador_que_perdio_el_rol_no_puede_grabar(self):
        otro = crear_usuario('otro_admin', ADMINISTRADOR)
        otro.groups.clear()
        with self.assertRaises(PermissionDenied):
            guardar_usuario(
                actor=otro, usuario_id=self.corredor.pk, rol=ADMINISTRADOR)

    def test_corredor_sin_corredora_en_el_servicio(self):
        with self.assertRaises(CambioNoPermitido):
            guardar_usuario(
                actor=self.admin, usuario_id=self.corredor.pk, rol=CORREDOR)


class AccesoTests(Base):
    def rutas(self):
        return (LISTA, NUEVO, editar(self.admin))

    def test_solo_el_administrador(self):
        self.client.force_login(self.corredor)
        for ruta in self.rutas():
            self.assertEqual(self.client.get(ruta).status_code, 403)
            self.assertEqual(
                self.client.post(ruta, self.datos()).status_code, 403)
        self.client.logout()
        for ruta in self.rutas():
            self.assertEqual(self.client.get(ruta).status_code, 302)
        self.assertEqual(User.objects.count(), 3)

    def test_exige_csrf(self):
        estricto = Client(enforce_csrf_checks=True)
        estricto.force_login(self.admin)
        self.assertEqual(
            estricto.post(NUEVO, self.datos()).status_code, 403)

    def test_la_lista_no_expone_contrasenas_ni_correos(self):
        respuesta = self.client.get(LISTA)
        self.assertContains(respuesta, 'corredor_usuarios')
        self.assertNotContains(respuesta, 'pbkdf2')
