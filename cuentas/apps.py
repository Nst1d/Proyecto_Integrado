from django.apps import AppConfig


class CuentasConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'cuentas'
    verbose_name = 'Cuentas y corredoras'

    def ready(self):
        from axes.models import AccessAttempt
        from django.db.models.signals import pre_save

        from .seguridad import descartar_datos_de_la_peticion

        pre_save.connect(
            descartar_datos_de_la_peticion, sender=AccessAttempt,
            dispatch_uid='nuam_descartar_datos_de_la_peticion')
