"""Vista previa y grabación de una carga CSV.

Las calificaciones se escriben solo con `calificaciones.servicios`, que
verifica el permiso, valida y audita (AUDP-02). Decisiones provisionales:
D-09 (se graban solo las filas válidas), D-13 (un registro de la carga y uno
por calificación afectada) y D-14.
"""
import hashlib
import math
import re
import uuid
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.functions import Now
from django.utils import timezone

from auditoria.models import Auditoria
from auditoria.servicios import registrar
from calificaciones.models import Calificacion, Instrumento
from calificaciones.servicios import (
    CalificacionDuplicada, CalificacionNoDisponible, ConflictoEdicion,
    ErrorIngreso, SinCambios, crear_calificacion, hay_cambios,
    modificar_calificacion, version_de)
from calificaciones.validaciones import ErrorValidacion
from cuentas.permisos import corredoras_gestionables, puede_gestionar

from .lectura import ArchivoRechazado, leer_archivo
from .models import CargaCSV, FilaCarga

Accion = FilaCarga.Accion


class CargaNoDisponible(Exception):
    """No existe o la subió otra persona."""


class CargaYaGrabada(Exception):
    MENSAJE = 'Esta carga ya se grabó. No se grabó nada nuevo.'

    def __init__(self):
        super().__init__(self.MENSAJE)


class CargaNoGrabable(Exception):
    """No se grabó nada; el mensaje explica el motivo."""


class DemasiadasCargas(Exception):
    """Se superó la frecuencia permitida; el archivo no se guardó."""

    def __init__(self, segundos):
        self.segundos = segundos
        super().__init__(
            'Alcanzó el máximo de archivos por ahora. Vuelva a intentarlo en'
            f' {math.ceil(segundos / 60)} min.')


def nombre_seguro(nombre):
    """Solo el nombre, sin rutas ni signos que puedan interpretarse."""
    base = re.split(r'[\\/]', str(nombre or ''))[-1]
    limpio = re.sub(r'[^\w .()-]', '_', base).strip(' .')
    return limpio[-100:] or 'carga.csv'


def _exigir_gestion(usuario):
    if not puede_gestionar(usuario):
        raise PermissionDenied('No tiene permiso para cargar calificaciones.')


def _corredora_permitida(usuario, corredora_id):
    try:
        identificador = uuid.UUID(str(corredora_id))
    except ValueError:
        identificador = None
    corredora = corredoras_gestionables(usuario).filter(
        pk=identificador).first() if identificador else None
    if corredora is None:
        raise CargaNoGrabable('Seleccione una corredora activa.')
    return corredora


def _exigir_frecuencia(usuario):
    """Limita cuántos archivos guarda un usuario en la ventana (D-25).

    Se llama dentro de la transacción que crea la carga: el bloqueo de la fila
    del usuario impide que dos subidas simultáneas pasen a la vez.
    """
    get_user_model().objects.select_for_update(no_key=True).get(pk=usuario.pk)
    ahora = timezone.now()
    ventana = settings.NUAM_CSV_VENTANA
    limite = settings.NUAM_CSV_LIMITE_CARGAS
    recientes = list(
        CargaCSV.objects.filter(
            usuario=usuario, creada_en__gt=ahora - ventana)
        .order_by('-creada_en').values_list('creada_en', flat=True)[:limite])
    if len(recientes) >= limite:
        # Se libera un cupo cuando la más antigua sale de la ventana.
        espera = (recientes[-1] + ventana - ahora).total_seconds()
        raise DemasiadasCargas(max(1, math.ceil(espera)))


def preparar_carga(*, usuario, corredora_id, tipo, nombre, contenido):
    """Valida el archivo y guarda la vista previa. No toca calificaciones.

    Lanza `PermissionDenied`, `lectura.ArchivoRechazado`, `CargaNoGrabable`
    o `DemasiadasCargas`.
    """
    _exigir_gestion(usuario)
    corredora = _corredora_permitida(usuario, corredora_id)
    # Sobre el nombre recibido: `nombre_seguro` completa uno vacío.
    if not str(nombre or '').strip().lower().endswith('.csv'):
        raise ArchivoRechazado('El archivo debe ser .csv.')
    filas = leer_archivo(
        contenido, tipo, maximo_bytes=settings.NUAM_CSV_MAXIMO_BYTES,
        maximo_filas=settings.NUAM_CSV_MAXIMO_FILAS)

    validas = [f for f in filas if not f.errores]
    instrumentos = {
        i.codigo: i for i in Instrumento.objects.filter(
            codigo__in={f.datos['instrumento'] for f in validas})}
    existentes = {
        (c.evento.instrumento.codigo, c.evento.ejercicio,
         c.evento.secuencia): c
        for c in Calificacion.objects.filter(
            activa=True, corredora=corredora,
            evento__instrumento__codigo__in=list(instrumentos),
            evento__ejercicio__in={f.datos['ejercicio'] for f in validas},
            evento__secuencia__in={f.datos['secuencia'] for f in validas})
        .select_related('evento__instrumento').prefetch_related('detalles')}

    nuevas = []
    for fila in filas:
        registro = FilaCarga(
            numero=fila.numero, datos=fila.datos, errores=fila.errores)
        if not fila.errores:
            _clasificar(registro, instrumentos, existentes.get(fila.llave))
        if registro.errores:
            registro.accion = Accion.ERROR
        nuevas.append(registro)

    with transaction.atomic():
        _exigir_frecuencia(usuario)
        carga = CargaCSV.objects.create(
            usuario=usuario, corredora=corredora, tipo=tipo,
            nombre=nombre_seguro(nombre), tamano=len(contenido),
            sha256=hashlib.sha256(contenido).hexdigest(), contenido=contenido)
        for registro in nuevas:
            registro.carga = carga
        FilaCarga.objects.bulk_create(nuevas)
    return carga


def _clasificar(registro, instrumentos, existente):
    datos = registro.datos
    instrumento = instrumentos.get(datos['instrumento'])
    if instrumento is None:
        registro.errores.append('instrumento: no existe en el sistema.')
    elif instrumento.mercado != datos['mercado']:
        registro.errores.append(
            'mercado: no corresponde al instrumento indicado.')
    elif existente is None:
        if instrumento.activo:
            registro.accion = Accion.CREAR
        else:
            registro.errores.append('instrumento: está inactivo.')
    else:
        registro.calificacion = existente
        registro.version = version_de(existente)
        montos, factores = _decimales(datos)
        registro.accion = (
            Accion.ACTUALIZAR if hay_cambios(
                existente, _antecedentes(datos), montos, factores)
            else Accion.SIN_CAMBIOS)


def _columnas(valores):
    if valores is None:
        return None
    return {int(c): Decimal(v) for c, v in valores.items()}


def _decimales(datos):
    return _columnas(datos['montos']), _columnas(datos['factores'])


def _antecedentes(datos):
    return {
        'fecha_pago': (date.fromisoformat(datos['fecha_pago'])
                       if datos['fecha_pago'] else None),
        'numero_dividendo': datos['dividendo'],
        'valor_historico': (Decimal(datos['valor_historico'])
                            if datos['valor_historico'] is not None else None),
        'descripcion': datos['descripcion'],
    }


def confirmar_carga(*, usuario, carga_id):
    """Graba en una sola transacción las filas válidas de la vista previa.

    Si alguna ya no corresponde a lo mostrado, no se graba ninguna. Una carga
    se graba una sola vez. Lanza `PermissionDenied`, `CargaNoDisponible`,
    `CargaYaGrabada` o `CargaNoGrabable`.
    """
    _exigir_gestion(usuario)
    with transaction.atomic():
        carga = (CargaCSV.objects.select_for_update(of=('self',))
                 .select_related('corredora').defer('contenido')
                 .filter(pk=carga_id, usuario=usuario).first())
        # Quien cambió de corredora ya no puede grabar lo que subió antes.
        if carga is None or (carga.corredora.activa and not (
                corredoras_gestionables(usuario)
                .filter(pk=carga.corredora_id).exists())):
            raise CargaNoDisponible
        if carga.estado != CargaCSV.Estado.PENDIENTE:
            raise CargaYaGrabada
        if not carga.corredora.activa:
            raise CargaNoGrabable('La corredora de la carga está inactiva.')
        filas = list(carga.filas.exclude(accion=Accion.ERROR))
        if not filas:
            raise CargaNoGrabable('La carga no tiene filas válidas.')

        registrar(
            usuario=usuario, accion=Auditoria.Accion.CARGAR,
            fuente=Calificacion.Fuente.ARCHIVO,
            referencia_archivo=carga.referencia)
        for fila in filas:
            try:
                _grabar(usuario, carga, fila)
            except (CalificacionDuplicada, CalificacionNoDisponible,
                    ConflictoEdicion, ErrorIngreso, ErrorValidacion) as error:
                # Al salir del bloque se revierte todo lo anterior.
                raise CargaNoGrabable(
                    f'Fila {fila.numero}: los datos cambiaron desde la vista'
                    ' previa. No se grabó nada; vuelva a subir el archivo.'
                ) from error
        FilaCarga.objects.bulk_update(filas, ['accion', 'calificacion'])
        carga.estado = CargaCSV.Estado.GRABADA
        carga.grabada_en = Now()
        carga.save(update_fields=['estado', 'grabada_en'])
    carga.refresh_from_db(fields=['grabada_en'])
    return carga


def _grabar(usuario, carga, fila):
    datos = fila.datos
    montos, factores = _decimales(datos)
    comunes = {
        'usuario': usuario, 'montos': montos, 'factores': factores,
        'referencia_archivo': carga.referencia, **_antecedentes(datos)}
    if fila.accion == Accion.CREAR:
        instrumento = Instrumento.objects.filter(
            codigo=datos['instrumento'], mercado=datos['mercado']).first()
        fila.calificacion = crear_calificacion(
            instrumento_id=instrumento.pk if instrumento else None,
            corredora_id=carga.corredora_id, ejercicio=datos['ejercicio'],
            secuencia=datos['secuencia'], **comunes)
        return
    actual = Calificacion.objects.filter(
        pk=fila.calificacion_id, activa=True,
        corredora=carga.corredora).first()
    if actual is None:
        raise CalificacionNoDisponible
    if fila.accion == Accion.SIN_CAMBIOS:
        if version_de(actual) != fila.version:
            raise ConflictoEdicion
        return
    try:
        modificar_calificacion(
            calificacion_id=actual.pk, version=fila.version, **comunes)
    except SinCambios:
        fila.accion = Accion.SIN_CAMBIOS
