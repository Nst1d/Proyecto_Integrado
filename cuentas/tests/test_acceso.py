"""Sesión, roles y /admin. Requieren PostgreSQL. Datos ficticios."""
import secrets

from django.contrib import admin
from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.auth.models import Group, User
from django.test import TestCase, tag
from django.urls import reverse

from calificaciones.models import Calificacion
from cuentas.models import Corredora, Perfil
from cuentas.roles import ADMINISTRADOR, CORREDOR

CLAVE = secrets.token_urlsafe(16)
LISTA = reverse('calificaciones:lista')
INGRESAR = reverse('cuentas:ingresar')
SALIR = reverse('cuentas:salir')


def crear_usuario(nombre, rol=None, corredora=None, **campos):
    usuario = User.objects.create_user(
        username=nombre, password=CLAVE, **campos)
    if rol:
        usuario.groups.add(Group.objects.get(name=rol))
    if corredora:
        Perfil.objects.create(usuario=usuario, corredora=corredora)
    return usuario


@tag('bd')
class SesionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corredora = Corredora.objects.create(nombre='Corredora A')
        cls.admin = crear_usuario('admin_prueba', ADMINISTRADOR, is_staff=True)
        cls.corredor = crear_usuario('corredor_a', CORREDOR, cls.corredora)

    def ingresar(self, usuario, clave=CLAVE, **extra):
        return self.client.post(
            INGRESAR, {'username': usuario, 'password': clave, **extra})

    def test_ruta_protegida_sin_sesion(self):
        """CP-10-03 y SE01."""
        respuesta = self.client.get(LISTA)
        self.assertRedirects(respuesta, f'{INGRESAR}?next={LISTA}')

    def test_ingreso_correcto(self):
        self.assertRedirects(self.ingresar('corredor_a'), LISTA)

    def test_clave_incorrecta_y_usuario_inexistente_dan_el_mismo_mensaje(self):
        for usuario in ('corredor_a', 'no_existe'):
            with self.subTest(usuario=usuario):
                respuesta = self.ingresar(usuario, 'incorrecta')
                self.assertContains(
                    respuesta, 'Usuario o contraseña incorrectos')
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_cuenta_desactivada(self):
        crear_usuario('inactivo', ADMINISTRADOR, is_active=False)
        self.ingresar('inactivo')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_no_redirige_a_un_sitio_externo(self):
        respuesta = self.ingresar(
            'corredor_a', next='https://ejemplo.invalid/')
        self.assertRedirects(respuesta, LISTA)

    def test_cerrar_sesion_exige_ingresar_otra_vez(self):
        """CP-R-03."""
        self.client.force_login(self.corredor)
        respuesta = self.client.get(LISTA)
        self.assertIn('no-store', respuesta['Cache-Control'])
        self.assertRedirects(self.client.post(SALIR), INGRESAR)
        self.assertEqual(self.client.get(LISTA).status_code, 302)

    def test_salir_por_get_no_cierra_la_sesion(self):
        self.client.force_login(self.corredor)
        self.assertEqual(self.client.get(SALIR).status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)

    def test_ingreso_sin_token_csrf(self):
        """SE02."""
        cliente = self.client_class(enforce_csrf_checks=True)
        respuesta = cliente.post(
            INGRESAR, {'username': 'corredor_a', 'password': CLAVE})
        self.assertEqual(respuesta.status_code, 403)

    def test_usuario_sin_rol_recibe_acceso_denegado(self):
        self.client.force_login(crear_usuario('sin_rol'))
        self.assertContains(
            self.client.get(LISTA), 'No tiene permiso', status_code=403)

    def test_corredor_sin_corredora_recibe_acceso_denegado(self):
        self.client.force_login(crear_usuario('sin_corredora', CORREDOR))
        self.assertEqual(self.client.get(LISTA).status_code, 403)

    def test_con_ambos_roles_rige_el_corredor(self):
        usuario = crear_usuario('doble', CORREDOR, is_staff=True)
        usuario.groups.add(Group.objects.get(name=ADMINISTRADOR))
        self.client.force_login(usuario)
        self.assertEqual(self.client.get(LISTA).status_code, 403)

    def test_menu_segun_rol(self):
        """CP-R-02."""
        self.client.force_login(self.corredor)
        self.assertNotContains(self.client.get(LISTA), 'Usuarios y corredoras')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(LISTA), 'Usuarios y corredoras')

    def test_inicio_lleva_a_la_consulta(self):
        self.assertRedirects(
            self.client.get('/'), LISTA, fetch_redirect_response=False)


@tag('bd')
class AdministracionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corredora = Corredora.objects.create(nombre='Corredora A')
        cls.admin = crear_usuario('admin_prueba', ADMINISTRADOR, is_staff=True)
        cls.corredor = crear_usuario('corredor_a', CORREDOR, cls.corredora)

    def test_los_cambios_en_admin_quedan_registrados(self):
        """HU-08, criterio 6."""
        self.client.force_login(self.admin)
        respuesta = self.client.post(
            reverse('admin:cuentas_corredora_add'),
            {'nombre': 'Corredora nueva', 'activa': 'on'})
        self.assertEqual(respuesta.status_code, 302)
        registro = LogEntry.objects.get()
        self.assertEqual(
            (registro.user, registro.action_flag, registro.object_repr),
            (self.admin, ADDITION, 'Corredora nueva'))

    def test_atras_no_muestra_pantallas_tras_cerrar_sesion(self):
        """HU-08, criterio 4: el navegador no guarda las pantallas."""
        self.client.force_login(self.admin)
        lista = reverse('calificaciones:lista')
        self.assertIn('no-store', self.client.get(lista)['Cache-Control'])
        self.client.post(reverse('cuentas:salir'))
        respuesta = self.client.get(lista)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/cuentas/ingresar/', respuesta['Location'])

    def test_las_calificaciones_no_estan_en_admin(self):
        self.assertFalse(admin.site.is_registered(Calificacion))

    def test_corredor_no_entra(self):
        self.client.force_login(self.corredor)
        respuesta = self.client.get(reverse('admin:cuentas_corredora_changelist'))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/admin/login/', respuesta['Location'])

    def test_corredor_con_acceso_tecnico_tampoco_gestiona(self):
        self.corredor.is_staff = True
        self.corredor.save()
        self.client.force_login(self.corredor)
        respuesta = self.client.get(reverse('admin:cuentas_corredora_changelist'))
        self.assertEqual(respuesta.status_code, 403)

    def test_administrador_gestiona_corredoras_sin_borrar(self):
        self.client.force_login(self.admin)
        for ruta in ('admin:cuentas_corredora_changelist',
                     'admin:cuentas_perfil_add', 'admin:auth_user_add'):
            with self.subTest(ruta=ruta):
                self.assertEqual(
                    self.client.get(reverse(ruta)).status_code, 200)
        borrar = reverse(
            'admin:cuentas_corredora_delete', args=[self.corredora.pk])
        self.assertEqual(self.client.get(borrar).status_code, 403)

    def test_administrador_no_se_hace_superusuario(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(
            reverse('admin:auth_user_change', args=[self.admin.pk]))
        campos = respuesta.context['adminform'].form.fields
        self.assertNotIn('is_superuser', campos)
        self.assertNotIn('user_permissions', campos)

    def test_administrador_no_cambia_a_un_superusuario(self):
        otro = crear_usuario('super', is_staff=True, is_superuser=True)
        self.client.force_login(self.admin)
        respuesta = self.client.post(
            reverse('admin:auth_user_password_change', args=[otro.pk]),
            {'password1': CLAVE + 'x', 'password2': CLAVE + 'x',
             'usable_password': 'true'})
        self.assertEqual(respuesta.status_code, 403)
