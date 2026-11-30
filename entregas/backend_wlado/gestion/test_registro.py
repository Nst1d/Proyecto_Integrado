
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import (
    Corredora,
    Instrumento,
    EventoCapital,
    Calificacion,
    DetalleFactor,
    Auditoria,
)
from django.db import IntegrityError, transaction

class RegistroCalificacionTests(TestCase):

    def setUp(self):
        Usuario = get_user_model()

        self.administrador = Usuario.objects.create_superuser(
            username='admin_prueba_nuam',
            password='ClaveTemporalPruebas2026!',
        )

        self.corredora = Corredora.objects.create(
            nombre='Corredora de prueba'
        )

        self.instrumento = Instrumento.objects.create(
            codigo='TEST-ACN-001',
            mercado='ACN'
        )

        self.evento = EventoCapital.objects.create(
            instrumento=self.instrumento,
            secuencia=10001,
            fecha_pago=date(2026, 11, 29),
            ejercicio=2026,
            numero_dividendo='1'
        )

    def test_registro_crea_calificacion_y_auditoria(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.post(
            reverse('registrar_calificacion'),
            {
                'corredor': self.corredora.pk,
                'evento': self.evento.pk,
                'origen': 'BOLSA',
            }
        )

        self.assertEqual(respuesta.status_code, 302)

        self.assertEqual(
            Calificacion.objects.count(),
            1
        )

        self.assertEqual(
            Auditoria.objects.count(),
            1
        )

        calificacion = Calificacion.objects.get()
        auditoria = Auditoria.objects.get()

        self.assertEqual(
            calificacion.estado,
            'BORRADOR'
        )

        self.assertEqual(
            auditoria.administrador,
            self.administrador
        )

        self.assertEqual(
            auditoria.calificacion,
            calificacion
        )

        self.assertEqual(
            auditoria.accion,
            'CREAR_CALIFICACION'
        )

    def test_usuario_anonimo_no_puede_registrar(self):
        respuesta = self.client.post(
            reverse('registrar_calificacion'),
            {
                'corredor': self.corredora.pk,
                'evento': self.evento.pk,
                'origen': 'BOLSA',
            }
        )

        self.assertEqual(respuesta.status_code, 302)

        self.assertEqual(
            Calificacion.objects.count(),
            0
        )

        self.assertEqual(
            Auditoria.objects.count(),
            0
        )


    def test_edicion_crea_auditoria(self):
        calificacion = Calificacion.objects.create(
            corredor=self.corredora,
            evento=self.evento,
            origen='BOLSA'
        )

        self.client.force_login(self.administrador)

        respuesta = self.client.post(
            reverse(
                'editar_calificacion',
                args=[calificacion.pk]
            ),
            {
                'corredor': self.corredora.pk,
                'evento': self.evento.pk,
                'origen': 'AJUSTE',
            }
        )

        self.assertEqual(respuesta.status_code, 302)

        calificacion.refresh_from_db()

        self.assertEqual(
            calificacion.origen,
            'AJUSTE'
        )

        self.assertEqual(
            Auditoria.objects.filter(
                accion='EDITAR_CALIFICACION'
            ).count(),
            1
        )

        auditoria = Auditoria.objects.get(
            accion='EDITAR_CALIFICACION'
        )

        self.assertEqual(
            auditoria.detalle_cambio['antes']['origen'],
            'BOLSA'
        )

        self.assertEqual(
            auditoria.detalle_cambio['despues']['origen'],
            'AJUSTE'
        )


    def test_filtros_mercado_y_ejercicio(self):
        Calificacion.objects.create(
            corredor=self.corredora,
            evento=self.evento,
            origen='BOLSA'
        )

        self.client.force_login(self.administrador)

        respuesta = self.client.get(
            reverse('consultar_calificaciones'),
            {
                'mercado': 'ACN',
                'ejercicio': '2026',
            }
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertEqual(
            len(respuesta.context['calificaciones']),
            1
        )

        respuesta_sin_resultados = self.client.get(
            reverse('consultar_calificaciones'),
            {
                'mercado': 'CFI',
                'ejercicio': '2026',
            }
        )

        self.assertEqual(
            len(
                respuesta_sin_resultados.context[
                    'calificaciones'
                ]
            ),
            0
        )



    def test_usuario_anonimo_no_puede_editar(self):
        calificacion = Calificacion.objects.create(
            corredor=self.corredora,
            evento=self.evento,
            origen='BOLSA'
        )

        respuesta = self.client.post(
            reverse(
                'editar_calificacion',
                args=[calificacion.pk]
            ),
            {
                'corredor': self.corredora.pk,
                'evento': self.evento.pk,
                'origen': 'AJUSTE',
            }
        )

        self.assertEqual(respuesta.status_code, 302)

        calificacion.refresh_from_db()

        self.assertEqual(calificacion.origen, 'BOLSA')
        self.assertEqual(Auditoria.objects.count(), 0)


    def test_edicion_sin_cambios_no_crea_auditoria(self):
        calificacion = Calificacion.objects.create(
            corredor=self.corredora,
            evento=self.evento,
            origen='BOLSA'
        )

        self.client.force_login(self.administrador)

        respuesta = self.client.post(
            reverse(
                'editar_calificacion',
                args=[calificacion.pk]
            ),
            {
                'corredor': self.corredora.pk,
                'evento': self.evento.pk,
                'origen': 'BOLSA',
            }
        )

        self.assertEqual(respuesta.status_code, 302)

        self.assertEqual(
            Auditoria.objects.count(),
            0
        )



    def test_no_permite_columna_duplicada(self):
        calificacion = Calificacion.objects.create(
            corredor=self.corredora,
            evento=self.evento,
            origen='BOLSA'
        )

        DetalleFactor.objects.create(
            calificacion=calificacion,
            columna=8,
            monto='100.00',
            factor='0.50000000'
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DetalleFactor.objects.create(
                    calificacion=calificacion,
                    columna=8,
                    monto='200.00',
                    factor='0.25000000'
                )

        self.assertEqual(
            DetalleFactor.objects.count(),
            1
        )

    def test_rechaza_columna_fuera_de_rango(self):
        calificacion = Calificacion.objects.create(
            corredor=self.corredora,
            evento=self.evento,
            origen='BOLSA'
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DetalleFactor.objects.create(
                    calificacion=calificacion,
                    columna=38,
                    monto='100.00',
                    factor='0.50000000'
                )

        self.assertEqual(DetalleFactor.objects.count(),
            0


    )



    def test_usuario_normal_no_puede_registrar(self):
        Usuario = get_user_model()

        usuario_normal = Usuario.objects.create_user(
            username='usuario_normal_prueba',
            password='ClavePrueba2026!'
        )

        self.client.force_login(usuario_normal)

        respuesta = self.client.post(
            reverse('registrar_calificacion'),
            {
                'corredor': self.corredora.pk,
                'evento': self.evento.pk,
                'origen': 'BOLSA',
            }
        )

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Calificacion.objects.count(), 0)
        self.assertEqual(Auditoria.objects.count(), 0)


    def test_usuario_normal_no_puede_editar(self):
        Usuario = get_user_model()

        usuario_normal = Usuario.objects.create_user(
            username='usuario_normal_prueba',
            password='ClavePrueba2026!'
        )

        calificacion = Calificacion.objects.create(
            corredor=self.corredora,
            evento=self.evento,
            origen='BOLSA'
        )

        self.client.force_login(usuario_normal)

        respuesta = self.client.post(
            reverse(
                'editar_calificacion',
                args=[calificacion.pk]
            ),
            {
                'corredor': self.corredora.pk,
                'evento': self.evento.pk,
                'origen': 'AJUSTE',
            }
        )

        self.assertEqual(respuesta.status_code, 302)

        calificacion.refresh_from_db()

        self.assertEqual(calificacion.origen, 'BOLSA')
        self.assertEqual(Auditoria.objects.count(), 0)
