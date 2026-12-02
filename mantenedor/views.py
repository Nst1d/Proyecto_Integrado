from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.forms.models import model_to_dict
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from services.calculo_factores import (
    COLUMNAS_FACTORES,
    calcular_factores_desde_montos,
    normalizar_factores_directos,
    parsear_decimal_estricto,
    sanear_texto_formula,
    validar_secuencia,
)
from services.carga_masiva_csv import procesar_csv_calificaciones
from .forms import CargaMasivaCSVForm, FiltroCalificacionForm, Paso1EventoForm
from .models import CalificacionTributaria, LogAuditoria

SESSION_INGRESO_KEY = "nuam_ingreso_3_pasos"
SESSION_CSV_KEY = "nuam_carga_csv_preview"


def _perfil_y_corredora(user):
    perfil = getattr(user, "perfil", None)
    corredora = perfil.corredora if perfil else None
    rol = perfil.rol if perfil else "CORREDOR"
    return perfil, corredora, rol


def _puede_modificar_calificacion(rol, corredora, calificacion):
    if calificacion.corredora_id is None:
        return False
    return rol == "ADMIN" or (
        rol == "CORREDOR"
        and corredora
        and calificacion.corredora_id == corredora.id
    )


def _formatear_factor_es(valor) -> str:
    dec = Decimal(str(valor)).quantize(Decimal("0.00000001"))
    return f"{dec:.8f}".replace(".", ",")


def _serializar_calificacion(obj: CalificacionTributaria) -> dict:
    data = model_to_dict(obj)
    for k, v in list(data.items()):
        if isinstance(v, Decimal):
            data[k] = f"{v:.8f}" if k.startswith("f") else f"{v:.2f}"
        elif hasattr(v, "isoformat"):
            data[k] = v.isoformat()
    return data


def _registrar_log(usuario, corredora, accion, origen, registro_id, detalle, antes=None, despues=None):
    LogAuditoria.objects.create(
        usuario=usuario,
        corredora=corredora,
        accion=accion,
        origen=origen,
        registro_id=registro_id,
        detalle=sanear_texto_formula(detalle)[:255],
        antes=antes,
        despues=despues,
    )


@login_required
def panel(request):
    _, corredora, rol = _perfil_y_corredora(request.user)
    form = FiltroCalificacionForm(request.GET or None)

    qs = CalificacionTributaria.objects.filter(activo=True)
    if rol == "CORREDOR" and corredora:
        qs = qs.filter(Q(corredora=corredora) | Q(corredora__isnull=True))
    elif rol != "ADMIN":
        qs = qs.none()

    if form.is_valid():
        cd = form.cleaned_data
        if cd.get("mercado"):
            qs = qs.filter(mercado=cd["mercado"])
        if cd.get("origen"):
            qs = qs.filter(origen=cd["origen"])
        if cd.get("ejercicio"):
            qs = qs.filter(ejercicio=cd["ejercicio"])
        if cd.get("instrumento"):
            qs = qs.filter(instrumento__icontains=cd["instrumento"].strip())

    filas = []
    for item in qs.order_by("-ejercicio", "instrumento", "secuencia")[:100]:
        factores_lista = [_formatear_factor_es(getattr(item, f"f{i}")) for i in range(8, 38)]
        es_propia = bool(corredora and item.corredora_id == corredora.id)
        filas.append({
            "obj": item,
            "es_propia": es_propia,
            "puede_editar": _puede_modificar_calificacion(rol, corredora, item),
            "origen_label": (
                "Bolsa"
                if item.corredora_id is None
                else ("Archivo CSV" if item.origen == "ARCHIVO" else "Corredor")
            ),
            "factores_fmt": factores_lista,
        })

    return render(
        request,
        "mantenedor/panel.html",
        {
            "form": form,
            "filas": filas,
            "rango_factores": list(range(8, 38)),
            "corredora": corredora,
        },
    )


@login_required
def ingreso_paso1(request):
    _, corredora, rol = _perfil_y_corredora(request.user)
    if rol not in ("CORREDOR", "ADMIN"):
        return HttpResponseForbidden("Rol sin permisos para ingresar calificaciones.")
    if not corredora:
        messages.error(request, "El usuario actual no tiene una corredora asociada para ingresar calificaciones.")
        return redirect("panel")

    borrador = request.session.get(SESSION_INGRESO_KEY, {})
    inicial = borrador.get("paso1", {
        "mercado": "ACN",
        "ejercicio": 2025,
        "secuencia": 10001,
        "numero_dividendo": 1,
        "valor_historico": "0.00",
    })

    if request.method == "POST":
        form = Paso1EventoForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            try:
                sec = validar_secuencia(cd["secuencia"])
            except ValueError as exc:
                form.add_error("secuencia", str(exc))
            else:
                request.session[SESSION_INGRESO_KEY] = {
                    "paso1": {
                        "mercado": cd["mercado"],
                        "instrumento": sanear_texto_formula(cd["instrumento"]).upper(),
                        "ejercicio": cd["ejercicio"],
                        "fecha_pago": cd["fecha_pago"].isoformat(),
                        "secuencia": sec,
                        "numero_dividendo": cd["numero_dividendo"],
                        "valor_historico": str(cd["valor_historico"]),
                        "descripcion": sanear_texto_formula(cd["descripcion"]),
                    },
                    "paso2": borrador.get("paso2", {}),
                }
                request.session.modified = True
                return redirect("ingreso_paso2")
    else:
        form = Paso1EventoForm(initial=inicial)

    return render(request, "mantenedor/ingreso_paso1.html", {"form": form, "paso": 1})


@login_required
def ingreso_paso2(request):
    _, corredora, rol = _perfil_y_corredora(request.user)
    if rol not in ("CORREDOR", "ADMIN"):
        return HttpResponseForbidden("Rol sin permisos para ingresar calificaciones.")
    if not corredora:
        messages.error(request, "El usuario actual no tiene una corredora asociada para ingresar calificaciones.")
        return redirect("panel")

    borrador = request.session.get(SESSION_INGRESO_KEY)
    if not borrador or not borrador.get("paso1"):
        messages.warning(request, "Completa primero el Paso 1 (Datos del evento).")
        return redirect("ingreso_paso1")

    paso2_prev = borrador.get(
        "paso2", {"modo": "MONTOS", "valores": {col: "0" for col in COLUMNAS_FACTORES}}
    )
    modo = paso2_prev.get("modo", "MONTOS")
    valores_prev = paso2_prev.get("valores", {col: "0" for col in COLUMNAS_FACTORES})
    error_msg = None

    if request.method == "POST":
        modo = request.POST.get("modo", "MONTOS")
        valores = {col: (request.POST.get(col, "0") or "0").strip() for col in COLUMNAS_FACTORES}
        try:
            if modo == "FACTORES":
                factores = normalizar_factores_directos(valores)
            else:
                factores = calcular_factores_desde_montos(valores)

            borrador["paso2"] = {
                "modo": modo,
                "valores": valores,
                "factores": {k: f"{v:.8f}" for k, v in factores.items()},
            }
            request.session[SESSION_INGRESO_KEY] = borrador
            request.session.modified = True
            return redirect("ingreso_paso3")
        except ValueError as exc:
            error_msg = str(exc)
            valores_prev = valores

    campos_c = [(col, f"F{col[1:]}", valores_prev.get(col, "0")) for col in COLUMNAS_FACTORES]
    return render(
        request,
        "mantenedor/ingreso_paso2.html",
        {
            "paso": 2,
            "paso1": borrador["paso1"],
            "modo": modo,
            "campos_c": campos_c,
            "error_msg": error_msg,
        },
    )


@login_required
def ingreso_paso3(request):
    _, corredora, rol = _perfil_y_corredora(request.user)
    if rol not in ("CORREDOR", "ADMIN"):
        return HttpResponseForbidden("Rol sin permisos para ingresar calificaciones.")
    if not corredora:
        messages.error(request, "El usuario actual no tiene una corredora asociada para ingresar calificaciones.")
        return redirect("panel")

    borrador = request.session.get(SESSION_INGRESO_KEY)
    if not borrador or not borrador.get("paso1") or not borrador.get("paso2", {}).get("factores"):
        messages.warning(request, "Completa los pasos 1 y 2 antes de revisar y grabar.")
        return redirect("ingreso_paso1")

    p1 = borrador["paso1"]
    p2 = borrador["paso2"]
    factores_str = dict(p2["factores"])
    error_msg = None

    if request.method == "POST":
        for i in range(8, 38):
            campo_f = f"f{i}"
            val_post = request.POST.get(campo_f)
            if val_post is not None and val_post.strip() != "":
                factores_str[campo_f] = val_post.strip()

        try:
            factores_validados = normalizar_factores_directos(factores_str)
            sec_valida = validar_secuencia(p1["secuencia"])

            with transaction.atomic():
                if CalificacionTributaria.objects.filter(
                    activo=True,
                    corredora=corredora,
                    ejercicio=p1["ejercicio"],
                    mercado=p1["mercado"],
                    instrumento=p1["instrumento"],
                    secuencia=sec_valida,
                ).exists():
                    raise ValueError("Ya existe una calificación activa con esa llave única para su corredora.")

                kwargs_f = {f"f{i}": factores_validados[f"f{i}"] for i in range(8, 38)}
                cal = CalificacionTributaria.objects.create(
                    corredora=corredora,
                    ejercicio=int(p1["ejercicio"]),
                    mercado=p1["mercado"],
                    instrumento=p1["instrumento"],
                    fecha_pago=p1["fecha_pago"],
                    secuencia=sec_valida,
                    numero_dividendo=int(p1["numero_dividendo"]),
                    valor_historico=parsear_decimal_estricto(p1["valor_historico"], max_decimales=2),
                    descripcion=p1["descripcion"],
                    origen="MANUAL",
                    activo=True,
                    **kwargs_f,
                )
                _registrar_log(
                    usuario=request.user,
                    corredora=corredora,
                    accion="CREAR",
                    origen="MANUAL",
                    registro_id=cal.id,
                    detalle=f"Ingreso manual {cal.instrumento} sec {cal.secuencia}",
                    antes=None,
                    despues=_serializar_calificacion(cal),
                )

            request.session.pop(SESSION_INGRESO_KEY, None)
            request.session.modified = True
            messages.success(request, f"Calificación #{cal.secuencia} ({cal.instrumento}) grabada correctamente.")
            return redirect("panel")
        except (ValueError, IntegrityError) as exc:
            error_msg = str(exc)

    resumen_factores = [
        (f"f{i}", f"F{i}", _formatear_factor_es(factores_str.get(f"f{i}", "0").replace(",", ".")))
        for i in range(8, 38)
    ]
    return render(
        request,
        "mantenedor/ingreso_paso3.html",
        {
            "paso": 3,
            "paso1": p1,
            "modo": p2.get("modo", "MONTOS"),
            "resumen_factores": resumen_factores,
            "error_msg": error_msg,
        },
    )


@login_required
def editar_calificacion(request, pk: int):
    _, corredora, rol = _perfil_y_corredora(request.user)
    cal = get_object_or_404(CalificacionTributaria, pk=pk, activo=True)

    if not _puede_modificar_calificacion(rol, corredora, cal):
        return HttpResponseForbidden("No tiene permisos para modificar esta calificación.")

    modo = "FACTORES"
    valores_c = {f"c{i}": _formatear_factor_es(getattr(cal, f"f{i}")) for i in range(8, 38)}
    descripcion_val = cal.descripcion
    valor_hist_val = f"{cal.valor_historico:.2f}".replace(".", ",")
    error_msg = None

    if request.method == "POST":
        modo = request.POST.get("modo", "FACTORES")
        descripcion_val = sanear_texto_formula(request.POST.get("descripcion", cal.descripcion))
        valor_hist_val = (request.POST.get("valor_historico", "0.00") or "0.00").strip()
        valores_c = {f"c{i}": (request.POST.get(f"c{i}", "0") or "0").strip() for i in range(8, 38)}

        try:
            vh_dec = parsear_decimal_estricto(valor_hist_val, permitir_negativo=False, max_decimales=2)
            if modo == "MONTOS":
                factores_nuevos = calcular_factores_desde_montos(valores_c)
            else:
                factores_nuevos = normalizar_factores_directos(valores_c)

            antes = _serializar_calificacion(cal)
            with transaction.atomic():
                cal.descripcion = descripcion_val
                cal.valor_historico = vh_dec
                for i in range(8, 38):
                    setattr(cal, f"f{i}", factores_nuevos[f"f{i}"])
                cal.save()
                despues = _serializar_calificacion(cal)
                _registrar_log(
                    usuario=request.user,
                    corredora=cal.corredora,
                    accion="MODIFICAR",
                    origen="MANUAL",
                    registro_id=cal.id,
                    detalle=f"Modificación {cal.instrumento} sec {cal.secuencia} ({modo})",
                    antes=antes,
                    despues=despues,
                )

            messages.success(request, f"Calificación #{cal.secuencia} ({cal.instrumento}) actualizada.")
            return redirect("panel")
        except ValueError as exc:
            error_msg = str(exc)

    campos_c = [(f"c{i}", f"F{i}", valores_c[f"c{i}"]) for i in range(8, 38)]
    return render(
        request,
        "mantenedor/editar.html",
        {
            "cal": cal,
            "modo": modo,
            "descripcion_val": descripcion_val,
            "valor_hist_val": valor_hist_val,
            "campos_c": campos_c,
            "error_msg": error_msg,
        },
    )


@login_required
def eliminar_calificacion(request, pk: int):
    if request.method != "POST":
        return HttpResponseForbidden("Método no permitido.")

    _, corredora, rol = _perfil_y_corredora(request.user)
    cal = get_object_or_404(CalificacionTributaria, pk=pk, activo=True)

    if not _puede_modificar_calificacion(rol, corredora, cal):
        return HttpResponseForbidden("No tiene permisos para eliminar esta calificación.")

    antes = _serializar_calificacion(cal)
    with transaction.atomic():
        cal.activo = False
        cal.save(update_fields=["activo", "actualizado_en"])
        despues = _serializar_calificacion(cal)
        _registrar_log(
            usuario=request.user,
            corredora=cal.corredora,
            accion="ELIMINAR",
            origen="MANUAL",
            registro_id=cal.id,
            detalle=f"Eliminación lógica {cal.instrumento} sec {cal.secuencia}",
            antes=antes,
            despues=despues,
        )

    messages.warning(request, f"Calificación #{cal.secuencia} ({cal.instrumento}) eliminada lógicamente.")
    return redirect("panel")


@login_required
def carga_masiva(request):
    _, corredora, rol = _perfil_y_corredora(request.user)
    if rol not in ("CORREDOR", "ADMIN"):
        return HttpResponseForbidden("Rol sin permisos para carga masiva.")
    if not corredora:
        messages.error(request, "El usuario actual no tiene una corredora asociada para carga masiva.")
        return redirect("panel")

    form = CargaMasivaCSVForm(request.POST or None, request.FILES or None)
    preview = request.session.get(SESSION_CSV_KEY)

    if request.method == "POST":
        accion = request.POST.get("accion", "PREVISUALIZAR")

        if accion == "CONFIRMAR_CARGA" and preview:
            if preview.get("bloqueado_por_rechazo_total"):
                messages.error(
                    request,
                    "Carga bloqueada en modo Rechazo Total: corrige los errores del CSV antes de grabar.",
                )
            else:
                filas_validas = preview.get("filas_validas", [])
                errores_previos = preview.get("errores", [])
                grabados = 0
                omitidos_bd = []

                with transaction.atomic():
                    for item in filas_validas:
                        if CalificacionTributaria.objects.filter(
                            activo=True,
                            corredora=corredora,
                            ejercicio=item["ejercicio"],
                            mercado=item["mercado"],
                            instrumento=item["instrumento"],
                            secuencia=item["secuencia"],
                        ).exists():
                            omitidos_bd.append({
                                "fila": item["numero_fila"],
                                "secuencia": item["secuencia"],
                                "motivo": "Duplicado en base de datos para la corredora.",
                            })
                            continue

                        kwargs_f = {
                            f"f{i}": Decimal(item["factores"][f"f{i}"]) for i in range(8, 38)
                        }
                        cal = CalificacionTributaria.objects.create(
                            corredora=corredora,
                            ejercicio=item["ejercicio"],
                            mercado=item["mercado"],
                            instrumento=item["instrumento"],
                            fecha_pago=item["fecha_pago"],
                            secuencia=item["secuencia"],
                            numero_dividendo=item["numero_dividendo"],
                            valor_historico=Decimal(item["valor_historico"]),
                            descripcion=item["descripcion"],
                            origen="ARCHIVO",
                            activo=True,
                            **kwargs_f,
                        )
                        _registrar_log(
                            usuario=request.user,
                            corredora=corredora,
                            accion="CARGA_CSV",
                            origen="ARCHIVO",
                            registro_id=cal.id,
                            detalle=f"Carga CSV {cal.instrumento} sec {cal.secuencia}",
                            antes=None,
                            despues=_serializar_calificacion(cal),
                        )
                        grabados += 1

                request.session.pop(SESSION_CSV_KEY, None)
                request.session.modified = True
                total_errores = len(errores_previos) + len(omitidos_bd)
                messages.success(
                    request,
                    f"Carga CSV finalizada: {grabados} registro(s) grabados · {total_errores} error(es)/omitido(s).",
                )
                return redirect("panel")

        elif form.is_valid():
            archivo = form.cleaned_data["archivo_csv"]
            modo_carga = form.cleaned_data["modo_carga"]
            estrategia = form.cleaned_data["estrategia"]
            resultado = procesar_csv_calificaciones(
                archivo.read(),
                modo_carga=modo_carga,
                estrategia=estrategia,
            )
            resultado["nombre_archivo"] = sanear_texto_formula(archivo.name)
            resultado["modo_carga"] = modo_carga
            resultado["estrategia"] = estrategia
            request.session[SESSION_CSV_KEY] = resultado
            request.session.modified = True
            preview = resultado

    return render(
        request,
        "mantenedor/carga_masiva.html",
        {
            "form": form,
            "preview": preview,
            "corredora": corredora,
        },
    )


@login_required
def auditoria(request):
    _, _, rol = _perfil_y_corredora(request.user)
    if rol != "ADMIN":
        return HttpResponseForbidden("Acceso denegado: solo administradores.")
    logs = LogAuditoria.objects.select_related("usuario", "corredora").order_by("-fecha_hora")[:100]
    return render(request, "mantenedor/auditoria.html", {"logs": logs})
