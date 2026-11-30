from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model

class ControlAccesoTests(TestCase):
    def test_panel_requiere_sesion(self):
        response=self.client.get(reverse('panel'))
        self.assertEqual(response.status_code,302)

    def test_cuenta_no_administradora_no_puede_ingresar(self):
        User=get_user_model()
        User.objects.create_user(username='otro',password='ClavePruebaMuySegura2026!')
        response=self.client.post(reverse('login'),{'username':'otro','password':'ClavePruebaMuySegura2026!'})
        self.assertEqual(response.status_code,200)
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_administrador_puede_ingresar_y_salir(self):
        User=get_user_model()
        User.objects.create_superuser(username='administrador',email='admin@example.test',password='ClavePruebaMuySegura2026!')
        response=self.client.post(reverse('login'),{'username':'administrador','password':'ClavePruebaMuySegura2026!'})
        self.assertRedirects(response,reverse('panel'))
        self.assertEqual(self.client.get(reverse('panel')).status_code,200)
        self.assertRedirects(self.client.post(reverse('logout')),reverse('login'))
