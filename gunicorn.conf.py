"""Servidor de producción, solo Linux: `gunicorn config.wsgi` (docs/12)."""
import os

if os.getenv('NUAM_BD_ADMIN') == 'True':
    raise RuntimeError(
        'El servidor web no se ejecuta con las credenciales de administración.')

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
workers = int(os.getenv('WEB_CONCURRENCY', '2'))
# Grabar una carga hace varias consultas por fila: el valor por defecto (30 s)
# puede cortarla.
timeout = int(os.getenv('NUAM_GUNICORN_TIMEOUT', '120'))
accesslog = '-'
# Sin parámetros de consulta ni referencia: pueden llevar filtros u otros datos.
access_log_format = '%(h)s %(t)s "%(m)s %(U)s" %(s)s %(b)s %(M)sms'
# No se usa la interfaz de administración en ejecución (gunicornc).
control_socket_disable = True
