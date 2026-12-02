"""Recuperación de contraseña por correo (HU-10, D-31 provisional).

Usa las vistas y los enlaces firmados de Django: caducan y sirven una sola vez.
Añade un límite de solicitudes, envía después de responder (cuentas/envios.py)
y libera los intentos fallidos de quien demuestra tener el correo de la cuenta.
"""
import hashlib
from functools import partial

from axes.utils import reset as reiniciar_intentos
from django.conf import settings
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.http import Http404
from django.urls import reverse_lazy

from .envios import en_segundo_plano
from .seguridad import ip_del_cliente

PLANTILLAS = 'cuentas/recuperacion/'


class SoloSiEstaActiva:
    """Sin un medio de envío configurado, estas pantallas no existen."""

    def dispatch(self, request, *args, **kwargs):
        if not settings.NUAM_RECUPERACION_ACTIVA:
            raise Http404
        return super().dispatch(request, *args, **kwargs)


def _dentro_del_limite(tipo, valor, maximo):
    """Cuenta una solicitud. La memoria es de cada proceso (límite aproximado).
    """
    huella = hashlib.sha256(valor.encode('utf-8', 'surrogatepass')).hexdigest()
    clave = f'recuperacion:{tipo}:{huella}'
    cache.add(clave, 0, settings.NUAM_RECUPERACION_VENTANA.total_seconds())
    return cache.incr(clave) <= maximo


class Solicitar(SoloSiEstaActiva, auth_views.PasswordResetView):
    template_name = PLANTILLAS + 'solicitar.html'
    email_template_name = PLANTILLAS + 'correo.txt'
    subject_template_name = PLANTILLAS + 'asunto.txt'
    success_url = reverse_lazy('cuentas:recuperar_enviado')
    extra_email_context = {
        'minutos': settings.PASSWORD_RESET_TIMEOUT // 60}

    def form_valid(self, form):
        permitido = [
            _dentro_del_limite(
                'ip', ip_del_cliente(self.request) or '',
                settings.NUAM_RECUPERACION_POR_IP),
            _dentro_del_limite(
                'correo', form.cleaned_data['email'].lower(),
                settings.NUAM_RECUPERACION_POR_CORREO)]
        if all(permitido):
            # Aquí no se consulta la cuenta: la respuesta tarda lo mismo exista
            # o no. El hilo recibe valores ya leídos, no la petición.
            en_segundo_plano(partial(
                form.save,
                domain_override=self.request.get_host(),
                use_https=self.request.is_secure(),
                token_generator=self.token_generator,
                from_email=self.from_email,
                email_template_name=self.email_template_name,
                subject_template_name=self.subject_template_name,
                html_email_template_name=self.html_email_template_name,
                extra_email_context=self.extra_email_context))
        # Siempre la misma respuesta, sin revelar si se envió. Se salta el
        # form_valid de Django, que envía antes de responder.
        return super(auth_views.PasswordResetView, self).form_valid(form)


class Enviado(SoloSiEstaActiva, auth_views.PasswordResetDoneView):
    template_name = PLANTILLAS + 'enviado.html'


class Restablecer(SoloSiEstaActiva, auth_views.PasswordResetConfirmView):
    template_name = PLANTILLAS + 'restablecer.html'
    success_url = reverse_lazy('cuentas:recuperar_completo')

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        reiniciar_intentos(username=form.user.get_username())
        return respuesta


class Completo(SoloSiEstaActiva, auth_views.PasswordResetCompleteView):
    template_name = PLANTILLAS + 'completo.html'
