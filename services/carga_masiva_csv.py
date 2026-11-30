from decimal import Decimal, InvalidOperation
import csv
import datetime
import io

from services.calculo_factores import (
    COLUMNAS_FACTORES,
    calcular_factores_desde_montos,
    normalizar_factores_directos,
    parsear_decimal_estricto,
    sanear_texto_formula,
    validar_secuencia,
)

MERCADOS_VALIDOS = {"ACN", "CFI", "FM"}
MODOS_CARGA_VALIDOS = {"MONTOS", "FACTORES"}
ESTRATEGIAS_VALIDAS = {"RECHAZO_TOTAL", "CARGA_PARCIAL"}


def _parsear_fecha_csv(valor: str) -> datetime.date:
    s = (valor or "").strip()
    if not s:
        raise ValueError("Fecha de pago vacía.")
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Formato de fecha inválido ('{s}'); use AAAA-MM-DD o DD-MM-AAAA.")


def _normalizar_fila_dict(raw_row: dict) -> dict[str, str]:
    normalizada: dict[str, str] = {}
    for k, v in raw_row.items():
        if k is None:
            continue
        clave = k.strip().lower().lstrip("﻿")
        normalizada[clave] = (v or "").strip() if isinstance(v, str) else str(v or "").strip()
    return normalizada


def procesar_csv_calificaciones(
    contenido_bytes: bytes,
    modo_carga: str = "MONTOS",
    estrategia: str = "RECHAZO_TOTAL",
) -> dict:
    """
    Lee un CSV (UTF-8 / Latin-1, separador ',' o ';'), valida fila por fila,
    calcula o normaliza factores f8..f37 a 8 decimales y sanea campos de texto.
    Retorna un diccionario con:
      - 'filas_validas': lista de dicts listos para grabar
      - 'errores': lista de dicts {'fila': nro, 'secuencia': ..., 'motivo': ...}
      - 'bloqueado_por_rechazo_total': bool
    """
    modo = (modo_carga or "MONTOS").strip().upper()
    if modo not in MODOS_CARGA_VALIDOS:
        modo = "MONTOS"

    est = (estrategia or "RECHAZO_TOTAL").strip().upper()
    if est not in ESTRATEGIAS_VALIDAS:
        est = "RECHAZO_TOTAL"

    if not contenido_bytes:
        return {
            "filas_validas": [],
            "errores": [{"fila": 1, "secuencia": "-", "motivo": "El archivo CSV está vacío."}],
            "bloqueado_por_rechazo_total": est == "RECHAZO_TOTAL",
        }

    try:
        texto = contenido_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido_bytes.decode("latin-1")

    muestra = texto[:2048]
    try:
        dialecto = csv.Sniffer().sniff(muestra, delimiters=",;")
        separador = dialecto.delimiter
    except csv.Error:
        separador = ";" if muestra.count(";") > muestra.count(",") else ","

    lector = csv.DictReader(io.StringIO(texto), delimiter=separador)
    if not lector.fieldnames:
        return {
            "filas_validas": [],
            "errores": [{"fila": 1, "secuencia": "-", "motivo": "No se detectaron encabezados en el CSV."}],
            "bloqueado_por_rechazo_total": est == "RECHAZO_TOTAL",
        }

    filas_validas: list[dict] = []
    errores: list[dict] = []
    secuencias_en_archivo: set[tuple[int, str, str, int]] = set()

    for idx_fila, raw_row in enumerate(lector, start=2):
        fila = _normalizar_fila_dict(raw_row)
        if not any(fila.values()):
            continue

        sec_raw = fila.get("secuencia", "")
        try:
            ejercicio_raw = fila.get("ejercicio", "")
            try:
                ejercicio = int(ejercicio_raw)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Ejercicio inválido ('{ejercicio_raw}').") from exc
            if ejercicio < 2000 or ejercicio > 2100:
                raise ValueError(f"Ejercicio fuera de rango ({ejercicio}).")

            mercado = sanear_texto_formula(fila.get("mercado", "")).upper()
            if mercado not in MERCADOS_VALIDOS:
                raise ValueError(f"Mercado inválido ('{mercado}'); use ACN, CFI o FM.")

            instrumento = sanear_texto_formula(fila.get("instrumento", "")).upper()
            if not instrumento:
                raise ValueError("El campo 'instrumento' es obligatorio.")

            fecha_pago = _parsear_fecha_csv(fila.get("fecha_pago", ""))
            secuencia = validar_secuencia(sec_raw)

            div_raw = fila.get("numero_dividendo", "1") or "1"
            try:
                numero_dividendo = int(div_raw)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Número de dividendo inválido ('{div_raw}').") from exc
            if numero_dividendo < 1:
                raise ValueError("El número de dividendo debe ser mayor o igual a 1.")

            vh_raw = fila.get("valor_historico", "0") or "0"
            try:
                valor_historico = parsear_decimal_estricto(vh_raw, permitir_negativo=False, max_decimales=2)
            except ValueError as exc:
                raise ValueError(f"Valor histórico inválido: {exc}") from exc

            descripcion = sanear_texto_formula(fila.get("descripcion", ""))

            clave_duplicada = (ejercicio, mercado, instrumento, secuencia)
            if clave_duplicada in secuencias_en_archivo:
                raise ValueError(f"Registro duplicado dentro del CSV para {instrumento} secuencia {secuencia}.")
            secuencias_en_archivo.add(clave_duplicada)

            columnas_entrada = {}
            for col in COLUMNAS_FACTORES:
                idx_num = col[1:]
                val_col = fila.get(col, "")
                if val_col == "" and f"f{idx_num}" in fila:
                    val_col = fila[f"f{idx_num}"]
                columnas_entrada[col] = val_col if val_col != "" else "0"

            if modo == "FACTORES":
                factores = normalizar_factores_directos(columnas_entrada)
            else:
                factores = calcular_factores_desde_montos(columnas_entrada)

            filas_validas.append({
                "numero_fila": idx_fila,
                "ejercicio": ejercicio,
                "mercado": mercado,
                "instrumento": instrumento,
                "fecha_pago": fecha_pago.isoformat(),
                "secuencia": secuencia,
                "numero_dividendo": numero_dividendo,
                "valor_historico": str(valor_historico),
                "descripcion": descripcion,
                "factores": {k: f"{v:.8f}" for k, v in factores.items()},
                "f8_fmt": f"{factores['f8']:.8f}".replace(".", ","),
                "f9_fmt": f"{factores['f9']:.8f}".replace(".", ","),
                "f11_fmt": f"{factores['f11']:.8f}".replace(".", ","),
            })
        except (ValueError, InvalidOperation) as exc:
            errores.append({
                "fila": idx_fila,
                "secuencia": sanear_texto_formula(sec_raw) or "-",
                "motivo": str(exc),
            })

    bloqueado = est == "RECHAZO_TOTAL" and len(errores) > 0
    return {
        "filas_validas": filas_validas,
        "errores": errores,
        "bloqueado_por_rechazo_total": bloqueado,
    }
