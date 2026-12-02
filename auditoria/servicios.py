"""Única puerta de escritura de la auditoría.

Uso desde un servicio de negocio:

    with transaction.atomic():
        antes = capturar(calificacion)       # solo al modificar o eliminar
        ...                                  # operación de negocio
        registrar(usuario=..., accion=..., fuente=...,
                  calificacion=calificacion, anterior=antes)

registrar() no comprueba permisos: eso corresponde al servicio que opera.
"""
import re
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db import connection, transaction

from calificaciones.calculo import columnas_ajustadas, referencia_de_calculo
from calificaciones.models import Calificacion
from cuentas.models import Perfil

from .models import Auditoria

# Lista explícita: solo estos datos se guardan en los valores anteriores y
# nuevos. Un campo nuevo no se registra hasta agregarlo aquí.
CAMPOS_CALIFICACION = (
    'instrumento', 'mercado', 'ejercicio', 'secuencia', 'corredora_id',
    'corredora', 'origen', 'fuente', 'fecha_pago', 'numero_dividendo',
    'valor_historico', 'descripcion', 'activa', 'detalles',
    'origen_factores', 'factores_calculados_ajustados',
)
CAMPOS_DETALLE = ('monto', 'factor')

# Nombre o huella del archivo: sin rutas, URL ni parámetros.
REFERENCIA_VALIDA = re.compile(r'[\w .:#()\[\]-]{1,255}')


class ErrorAuditoria(Exception):
    """No se puede registrar; la operación de negocio debe revertirse."""


@dataclass(frozen=True)
class Instantanea:
    """Estado de una calificación leído con capturar()."""

    calificacion_id: object
    transaccion: int
    valores: dict


def _exigir_transaccion():
    if not transaction.get_connection().in_atomic_block:
        raise ErrorAuditoria(
            'La auditoría debe ejecutarse dentro de transaction.atomic(), '
            'junto con la operación de negocio.')


def _transaccion_actual():
    with connection.cursor() as cursor:
        cursor.execute('SELECT txid_current()')
        return cursor.fetchone()[0]


def _texto(numero):
    """Decimal como texto, sin float ni notación científica."""
    return None if numero is None else f'{numero:f}'


def _leer(calificacion):
    """Lee y bloquea la calificación hasta el fin de la transacción."""
    if not isinstance(calificacion, Calificacion):
        raise ErrorAuditoria('Falta la calificación afectada.')
    try:
        return (Calificacion.objects
                .select_for_update(of=('self',))
                .select_related('evento__instrumento', 'corredora')
                .get(pk=calificacion.pk))
    except Calificacion.DoesNotExist:
        raise ErrorAuditoria('La calificación no existe en la base.')


def _origen_factores(filas):
    """D-18: distingue factores calculados, ajustados y directos.

    Se deduce en el servidor de lo grabado. De cada columna ajustada se
    conserva además el factor que daba el cálculo.
    """
    if not filas:
        return None, {}
    calculados = referencia_de_calculo(
        {columna: monto for columna, monto, _ in filas})
    if calculados is None:
        return 'DIRECTO', {}
    ajustadas = columnas_ajustadas(
        calculados, {columna: factor for columna, _, factor in filas})
    return ('AJUSTADO' if ajustadas else 'CALCULADO'), {
        str(columna): _texto(calculados[columna]) for columna in ajustadas}


def _valores(actual):
    evento = actual.evento
    corredora = actual.corredora
    filas = list(actual.detalles.order_by('columna')
                 .values_list('columna', 'monto', 'factor'))
    origen_factores, ajustes = _origen_factores(filas)
    return {
        'instrumento': evento.instrumento.codigo,
        'mercado': evento.instrumento.mercado,
        'ejercicio': evento.ejercicio,
        'secuencia': evento.secuencia,
        'corredora_id': str(corredora.pk) if corredora else None,
        'corredora': corredora.nombre if corredora else None,
        'origen': actual.origen,
        'fuente': actual.fuente,
        'fecha_pago': (actual.fecha_pago.isoformat()
                       if actual.fecha_pago else None),
        'numero_dividendo': actual.numero_dividendo,
        'valor_historico': _texto(actual.valor_historico),
        'descripcion': actual.descripcion,
        'activa': actual.activa,
        'detalles': {
            str(columna): {'monto': _texto(monto), 'factor': _texto(factor)}
            for columna, monto, factor in filas},
        'origen_factores': origen_factores,
        'factores_calculados_ajustados': ajustes,
    }


def capturar(calificacion):
    """Estado grabado de la calificación, antes de modificarla o eliminarla."""
    _exigir_transaccion()
    actual = _leer(calificacion)
    return Instantanea(actual.pk, _transaccion_actual(), _valores(actual))


def registrar(*, usuario, accion, fuente, calificacion=None, anterior=None,
              referencia_archivo=''):
    """Crea un registro de auditoría dentro de la transacción en curso.

    Los valores nuevos y la corredora afectada se leen de la base; quien llama
    no puede entregarlos. Si algo falla, la transacción (o el bloque atomic en
    curso) queda marcada para revertirse, aunque la excepción se capture.
    """
    _exigir_transaccion()
    try:
        return _registrar(
            usuario, accion, fuente, calificacion, anterior,
            referencia_archivo)
    except Exception:
        transaction.set_rollback(True)
        raise


def _registrar(usuario, accion, fuente, calificacion, anterior, referencia):
    _validar(accion, fuente, calificacion, anterior, referencia)
    datos = _responsable(usuario)
    if accion != Auditoria.Accion.CARGAR:
        actual = _leer(calificacion)
        nuevos = _valores(actual)
        if anterior is not None:
            _validar_anterior(anterior, actual.pk)
        if accion == Auditoria.Accion.ELIMINAR and not (
                anterior.valores['activa'] and not nuevos['activa']):
            raise ErrorAuditoria(
                'Eliminar exige una calificación activa que quede inactiva '
                '(eliminación lógica).')
        datos.update(
            calificacion=actual,
            corredora_afectada=actual.corredora,
            corredora_afectada_nombre=(
                actual.corredora.nombre if actual.corredora else ''),
            valores_anteriores=anterior.valores if anterior else None,
            valores_nuevos=nuevos)
    return Auditoria.objects.create(
        accion=accion, fuente=fuente, referencia_archivo=referencia, **datos)


def _validar(accion, fuente, calificacion, anterior, referencia):
    if accion not in Auditoria.Accion.values:
        raise ErrorAuditoria('Acción no admitida.')
    if fuente not in Calificacion.Fuente.values:
        raise ErrorAuditoria('Fuente no admitida.')
    if not isinstance(referencia, str):
        raise ErrorAuditoria('La referencia al archivo debe ser texto.')
    if fuente == Calificacion.Fuente.MANUAL:
        if referencia:
            raise ErrorAuditoria('La fuente manual no lleva referencia.')
    elif not (REFERENCIA_VALIDA.fullmatch(referencia)
              and referencia == referencia.strip()):
        raise ErrorAuditoria(
            'Falta una referencia válida al archivo: nombre o huella, sin '
            'rutas, direcciones ni parámetros.')

    if accion == Auditoria.Accion.CARGAR:
        if fuente != Calificacion.Fuente.ARCHIVO:
            raise ErrorAuditoria('Una carga tiene fuente archivo.')
        if calificacion is not None or anterior is not None:
            raise ErrorAuditoria(
                'El registro de la carga no lleva calificación; cada '
                'calificación afectada tiene el suyo.')
    elif accion == Auditoria.Accion.CREAR:
        if anterior is not None:
            raise ErrorAuditoria('Al crear no hay valores anteriores.')
    elif not isinstance(anterior, Instantanea):
        raise ErrorAuditoria(
            'Modificar y eliminar exigen los valores anteriores obtenidos '
            'con capturar().')


def _validar_anterior(anterior, calificacion_id):
    if anterior.calificacion_id != calificacion_id:
        raise ErrorAuditoria('Los valores anteriores son de otro registro.')
    if anterior.transaccion != _transaccion_actual():
        raise ErrorAuditoria(
            'Los valores anteriores se capturaron en otra transacción.')
    if (set(anterior.valores) != set(CAMPOS_CALIFICACION)
            or any(set(detalle) != set(CAMPOS_DETALLE)
                   for detalle in anterior.valores['detalles'].values())):
        raise ErrorAuditoria('Los valores anteriores traen campos ajenos.')


def _responsable(usuario):
    """Identificación del usuario y de su corredora, leída de la base."""
    if not (getattr(usuario, 'is_authenticated', False) and usuario.pk):
        raise ErrorAuditoria('Falta el usuario responsable.')
    modelo = get_user_model()
    try:
        grabado = modelo.objects.get(pk=usuario.pk)
    except modelo.DoesNotExist:
        raise ErrorAuditoria('El usuario no existe en la base.')
    perfil = (Perfil.objects.select_related('corredora')
              .filter(usuario=grabado).first())
    corredora = perfil.corredora if perfil else None
    return {
        'usuario': grabado,
        'usuario_nombre': grabado.get_username(),
        'corredora_usuario': corredora,
        'corredora_usuario_nombre': corredora.nombre if corredora else '',
    }
