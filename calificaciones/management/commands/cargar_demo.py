"""Carga datos y usuarios FICTICIOS para probar la aplicación en local.

    manage.py cargar_demo --confirmar

Crea cuentas con nombres conocidos: en una base que no esté en este equipo
exige además --base-remota.

La contraseña de los usuarios nuevos se pide por teclado (o se lee de
NUAM_DEMO_PASSWORD). No queda en el repositorio ni se muestra.

Todavía no existe auditoría (fase 3): estos datos deberán regenerarse a través
de los servicios auditados.
"""
import getpass
import os
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import Group, Permission, User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from calificaciones.models import (
    Calificacion, DetalleFactor, EventoCapital, Instrumento)
from cuentas.models import Corredora, Perfil
from cuentas.roles import ADMINISTRADOR, CORREDOR

VARIABLE = 'NUAM_DEMO_PASSWORD'
EQUIPO_LOCAL = ('', 'localhost', '127.0.0.1', '::1')
CORREDORA_A = 'Corredora Demo A'
CORREDORA_B = 'Corredora Demo B'
# usuario: (rol, corredora)
USUARIOS = {
    'demo_admin': (ADMINISTRADOR, None),
    'demo_corredor_a': (CORREDOR, CORREDORA_A),
    'demo_corredor_b': (CORREDOR, CORREDORA_B),
}
# Ejemplo del HDU (C11 p.15): columna, monto, factor.
EJEMPLO = (
    (8, '192770580', '0.52277431'),
    (9, '64161878', '0.17400052'),
    (10, '0', '0'),
    (11, '111812860', '0.30322517'),
    (25, '71298705', '0.19335488'),
    (30, '15837333', '0.04294924'),
)
SIMPLE = ((8, '60000', '0.6'), (9, '40000', '0.4'))
# secuencia, corredora, detalles
REGISTROS = (
    (10001, None, EJEMPLO),
    (10001, CORREDORA_A, SIMPLE),
    (10002, None, SIMPLE),
    (10003, CORREDORA_B, SIMPLE),
)


class Command(BaseCommand):
    help = 'Carga datos y usuarios ficticios de demostración.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--confirmar', action='store_true',
            help='Obligatorio: confirma que se escribirá en la base configurada.')
        parser.add_argument(
            '--base-remota', action='store_true',
            help='Permite crear las cuentas de demostración en una base remota.')

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Solo se permite en desarrollo (DJANGO_DEBUG=True).')
        if not options['confirmar']:
            raise CommandError('Agregue --confirmar para escribir los datos.')
        datos = connection.settings_dict
        local = (datos['HOST'] in EQUIPO_LOCAL
                 or datos['NAME'].startswith('test_'))
        if not (local or options['base_remota']):
            raise CommandError(
                'La base no está en este equipo y las cuentas de demostración'
                ' tienen nombres conocidos. Si es intencional, agregue'
                ' --base-remota.')

        nuevos = [u for u in USUARIOS
                  if not User.objects.filter(username=u).exists()]
        clave = self._pedir_clave() if nuevos else None

        with transaction.atomic():
            corredoras = {
                nombre: Corredora.objects.get_or_create(nombre=nombre)[0]
                for nombre in (CORREDORA_A, CORREDORA_B)}
            self._permisos_administrador()
            for nombre in nuevos:
                self._crear_usuario(nombre, clave, corredoras)
            self._calificaciones(corredoras)

        self.stdout.write(self.style.SUCCESS(
            f'Datos de demostración listos. Usuarios nuevos: '
            f'{", ".join(nuevos) or "ninguno"}.'))

    def _pedir_clave(self):
        clave = os.environ.get(VARIABLE)
        if not clave:
            clave = getpass.getpass('Contraseña para los usuarios de prueba: ')
            if clave != getpass.getpass('Repita la contraseña: '):
                raise CommandError('Las contraseñas no coinciden.')
        try:
            validate_password(clave)
        except ValidationError as error:
            raise CommandError(' '.join(error.messages))
        return clave

    def _permisos_administrador(self):
        """Permisos de /admin sobre usuarios, corredoras y perfiles (D-20)."""
        permisos = Permission.objects.filter(
            content_type__app_label__in=['auth', 'cuentas'],
            content_type__model__in=['user', 'corredora', 'perfil'],
            codename__regex=r'^(view|add|change)_')
        Group.objects.get(name=ADMINISTRADOR).permissions.add(*permisos)

    def _crear_usuario(self, nombre, clave, corredoras):
        rol, corredora = USUARIOS[nombre]
        usuario = User.objects.create_user(
            username=nombre, password=clave,
            is_staff=rol == ADMINISTRADOR)
        usuario.groups.add(Group.objects.get(name=rol))
        perfil = Perfil(usuario=usuario, corredora=corredoras.get(corredora))
        perfil.full_clean()
        perfil.save()

    def _calificaciones(self, corredoras):
        instrumento, _ = Instrumento.objects.get_or_create(
            codigo='DEMO-01', defaults={'mercado': 'ACN'})
        for secuencia, nombre, detalles in REGISTROS:
            evento, _ = EventoCapital.objects.get_or_create(
                instrumento=instrumento, ejercicio=2025, secuencia=secuencia)
            corredora = corredoras.get(nombre)
            calificacion, creada = Calificacion.objects.get_or_create(
                evento=evento, corredora=corredora, activa=True,
                defaults={
                    'origen': (Calificacion.Origen.CORREDORA if corredora
                               else Calificacion.Origen.BOLSA),
                    'fecha_pago': date(2025, 5, 15),
                    'numero_dividendo': '1',
                    'descripcion': 'Registro ficticio de demostración',
                })
            if creada:
                DetalleFactor.objects.bulk_create(
                    DetalleFactor(
                        calificacion=calificacion, columna=columna,
                        monto=Decimal(monto), factor=Decimal(factor))
                    for columna, monto, factor in detalles)
