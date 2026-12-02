"""Pruebas de cuentas. Requieren PostgreSQL. Datos ficticios, sin contraseñas."""
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, tag

from cuentas.models import Corredora, Perfil
from cuentas.roles import ADMINISTRADOR, CORREDOR, ROLES


@tag('bd')
class CuentasTests(TestCase):
    def usuario(self, nombre, rol):
        usuario = User.objects.create_user(username=nombre)
        usuario.groups.add(Group.objects.get(name=rol))
        return usuario

    def test_la_migracion_crea_los_dos_roles(self):
        self.assertEqual(
            Group.objects.filter(name__in=ROLES).count(), len(ROLES))

    def test_corredor_sin_corredora_es_invalido(self):
        perfil = Perfil(usuario=self.usuario('corredor_prueba', CORREDOR))
        with self.assertRaises(ValidationError) as error:
            perfil.full_clean()
        self.assertIn('corredora', error.exception.message_dict)

    def test_administrador_sin_corredora_es_valido(self):
        Perfil(usuario=self.usuario('admin_prueba', ADMINISTRADOR)).full_clean()

    def test_un_solo_perfil_por_usuario(self):
        usuario = self.usuario('admin_prueba', ADMINISTRADOR)
        Perfil.objects.create(usuario=usuario)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Perfil.objects.create(usuario=usuario)

    def test_nombre_de_corredora_unico(self):
        Corredora.objects.create(nombre='Corredora A')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Corredora.objects.create(nombre='Corredora A')
