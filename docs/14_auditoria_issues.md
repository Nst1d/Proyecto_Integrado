# Auditoría de cumplimiento de los 10 Issues

**Fecha:** 30-11-2026 · **Código auditado:** versión para el equipo · **Fuente:** Issues #1 a #10 de [Nst1d/Proyecto_Integrado](https://github.com/Nst1d/Proyecto_Integrado/issues) (todos abiertos, sin comentarios, con «Estado: Por hacer» en el texto).

Solo auditoría: durante ella no se cambió código ni Issues; este informe fue el único archivo nuevo.

## 1. Método

- **Evidencia:** lectura del código, **448 de 448 pruebas** aprobadas en PostgreSQL local y revisión puntual en el navegador sobre la base temporal `test_revision` (ya eliminada).
- **Puntaje:** cumplido = 1, parcial = 0,5, no cumplido = 0, sobre los criterios de aceptación numerados (69 en total). Las tareas de cada Issue y las diferencias en su descripción no puntúan: se informan como discrepancias.
- **Dos lecturas**, porque cambian el resultado:
  - **A · Funcional:** el criterio lo cumple algún usuario autorizado (en la práctica, el Administrador).
  - **B · Actor literal:** lo cumple el actor que nombra el Issue. Supone que «encargado tributario» es el usuario de una corredora (así lo define HU-01 y lo dicen HU-04 y HU-06; HU-03 y HU-05 no precisan «de un corredor»). En B solo cuentan para el corredor las protecciones que se le aplican.
- **Roles implementados:** Administrador (todo) y Corredor (solo consulta). Es una decisión del equipo (C-01, D-01), **pendiente de validar con el profesor** ([02](02_dudas_y_decisiones.md)).

## 2. Matriz de trazabilidad

| Issue | Historia | Prio. | Criterios | Cumplidos | Parciales | No | A | B |
|---|---|---|---|---|---|---|---|---|
| #1 | HU-01 Acceso y aislamiento | Must | 6 | 6 | 0 | 0 | 100 % | 100 % |
| #2 | HU-02 Búsqueda y filtrado | Must | 7 | 7 | 0 | 0 | 100 % | 100 % |
| #3 | HU-03 Montos y cálculo | Must | 7 | 7 | 0 | 0 | 100 % | **0 %** |
| #4 | HU-04 Validación de factores | Must | 7 | 7 | 0 | 0 | 100 % | **0 %** |
| #5 | HU-05 Carga CSV | Should | 8 | 8 | 0 | 0 | 100 % | **13 %** |
| #6 | HU-06 Registro y modificación | Must | 7 | 7 | 0 | 0 | 100 % | **29 %** |
| #7 | HU-07 Origen de calificaciones | Must | 6 | 6 | 0 | 0 | 100 % | 100 % |
| #8 | HU-08 Control de acceso | Must | 6 | 6 | 0 | 0 | 100 % ¹ | 100 % ¹ |
| #9 | HU-09 Navegación | Should | 7 | 5 | 2 | 0 | 86 % | 86 % |
| #10 | HU-10 Recuperar contraseña | Should | 8 | 0 | 1 | 7 | 6 % | 6 % |
| **Total** | | | **69** | **59** | **3** | **7** | | |

| Cumplimiento global | A | B |
|---|---|---|
| Por criterios (puntos / 69) | **87,7 %** (60,5) | **50,0 %** (34,5) |
| Promedio simple de las 10 historias | 89,2 % | 53,3 % |
| Solo historias Must (#1–#4, #6–#8; 46 criterios) | 100 % | 58,7 % |

¹ Los criterios se cumplen, pero la **descripción** del Issue #8 contradice lo implementado.

## 3. Discrepancias principales

| N.º | Discrepancia | Afecta |
|---|---|---|
| X-1 | Los Issues piden que el encargado de un corredor ingrese, calcule y modifique; el rol Corredor es de solo lectura (403) | #3, #4, #6 (y #5) |
| X-2 | #8 exige **una sola cuenta administradora** y **ninguna cuenta por corredora**; el sistema tiene varias cuentas, incluidas las de corredor. #8 además contradice a #1, #2, #6, #7 y #9 | #8 |
| X-3 | #9 nombra tres perfiles (encargado tributario, administrador y responsable de control); hay dos roles. La auditoría la ve el Administrador | #9 |
| X-4 | #10 no está implementado y el propio Issue lo marca «pendiente de confirmar dentro del alcance» | #10 |
| X-5 | #7 se titula «Inicio de Sesión por plataforma», pero su contenido es «Identificación del origen»; su observación habla de duplicación con #1 | #7 |
| X-6 | #8 se titula «Gestión y asignaciones de roles», pero sus criterios no tratan de roles | #8 |
| X-7 | #9 no indica prioridad en el título (en el texto es Should) | #9 |

## 4. Detalle por historia

Rutas relativas a la raíz del proyecto. «Pruebas» indica archivo y clase o método.

### HU-01 · Acceso seguro y aislamiento (#1) — 100 %

**Requiere:** ingreso con credenciales; cada corredor ve lo suyo y la Bolsa autorizada; permisos comprobados en cada operación, también por URL directa.

**Implementado:** Django Auth, protección del acceso, caducidad de sesión, roles, filtro en el servidor, 404 para registros ajenos.

**Código:** `cuentas/urls.py` (ingresar, salir) · `cuentas/permisos.py`: `rol_de`, `puede_consultar`, `puede_administrar`, `requiere_consulta`, `requiere_administrador` · `calificaciones/selectores.py`: `calificaciones_visibles` · `calificaciones/views.py`: `detalle` · `cuentas/seguridad.py`.

| CA | Estado | Pruebas |
|---|---|---|
| 1 Credenciales válidas | Cumplido | `cuentas/tests/test_acceso.py` `test_ingreso_correcto`, `test_cuenta_desactivada` |
| 2 Rechazo sin información sensible | Cumplido | `test_clave_incorrecta_y_usuario_inexistente_dan_el_mismo_mensaje`; `test_bloqueo.py` |
| 3 Solo registros autorizados | Cumplido | `calificaciones/tests/test_consulta.py` `test_corredor_ve_lo_propio_y_la_bolsa` |
| 4 Bloqueo de otro corredor | Cumplido | `test_detalle_de_otra_corredora_responde_404`, `test_parametros_en_la_url_no_amplian_el_acceso` |
| 5 Impide modificar sin autorización | Cumplido | `test_edicion_vistas.py` `test_corredor_403_en_todas_las_rutas` |
| 6 Tras salir exige ingresar | Cumplido | `test_cerrar_sesion_exige_ingresar_otra_vez`, `test_atras_no_muestra_pantallas_tras_cerrar_sesion` |

**Mejoras:** cambio de contraseña propio para el Corredor, que hoy solo puede hacerlo un administrador (2–3 h; no lo pide el Issue). Vincular las evidencias de prueba al Issue (0,5 h).

### HU-02 · Búsqueda y filtrado (#2) — 100 %

**Requiere:** filtrar por mercado, instrumento, origen y período; resultados ordenados y con permisos.

**Implementado:** formulario validado, 25 resultados por página, orden fijo, detalle, memoria de la última consulta.

**Código:** `calificaciones/filtros.py`: `FiltroForm`, `opciones_de_origen` · `selectores.py`: `buscar_calificaciones` · `views.py`: `lista`, `detalle` · `templates/calificaciones/lista.html`.

| CA | Estado | Pruebas / evidencia |
|---|---|---|
| 1 Mercado | Cumplido | `test_filtros.py` `test_cada_filtro_acota` |
| 2 Período | Cumplido (período = ejercicio, año) | `test_cada_filtro_acota`, `test_usa_la_identidad_completa_del_evento` |
| 3 Filtros combinados | Cumplido | `ValidacionDeFiltrosTests` |
| 4 Sin resultados | Cumplido | `test_sin_resultados` |
| 5 Limpiar y buscar de nuevo | Cumplido | Enlace «Limpiar filtros» visto en navegador; **sin prueba automática** |
| 6 Sin datos de otros | Cumplido | `test_ningun_parametro_muestra_otra_corredora` |
| 7 Detalle autorizado | Cumplido | `test_consulta.py` `test_detalle_propio_y_de_bolsa`, `test_detalle_de_otra_corredora_responde_404` |

**Discrepancias:** mercado, origen y ejercicio son obligatorios (D-21): no se puede filtrar solo por mercado o solo por año. No hay rango de fechas.

**Mejoras:** prueba de «Limpiar filtros» (0,5 h). Confirmar D-21 y «período» (decisión; si se pide rango de fechas, 3–4 h).

### HU-03 · Montos y cálculo automático (#3) — A 100 % / B 0 %

**Requiere:** ingresar montos 8–37, calcular con divisor suma 8–19, 8 decimales, revisar antes de confirmar.

**Implementado:** asistente de 3 pasos, cálculo con `Decimal`, ajuste manual con marca, relación con el evento.

**Código:** `calificaciones/calculo.py`: `calcular_factores`, `DivisorCero` · `validaciones.py`: `normalizar_montos`, `suma_8_19` · `ingreso.py`: `ingresar`, `Asistente` · `servicios.py`: `crear_calificacion`.

| CA | Estado (A) | Pruebas |
|---|---|---|
| 1 Montos válidos | Cumplido | `test_ingreso_vistas.py` `test_ejemplo_del_hdu_se_revisa_y_graba` |
| 2 Fórmula | Cumplido | `test_calculo.py` `EjemploHDUTests`, `FormulaTests` |
| 3 Ocho decimales | Cumplido | `test_entrega_las_30_columnas_con_8_decimales`, `test_mitad_exacta_sube` |
| 4 Divisor cero | Cumplido | `DivisorCeroTests`, `test_divisor_cero_avisa_sin_fallar` |
| 5 Valor inválido | Cumplido | `ValoresInvalidosTests`, `test_monto_ambiguo_marca_la_columna`, `test_formatos.py` |
| 6 Ligado al evento | Cumplido | `test_ejemplo_del_hdu_con_auditoria`, `test_reutiliza_el_evento_para_otra_corredora` |
| 7 Revisar antes de confirmar | Cumplido | `test_no_graba_sin_revision_previa`, `test_no_graba_datos_distintos_de_los_revisados` |

**Permisos del corredor:** `crear_calificacion` lanza `PermissionDenied` si no es Administrador y la ruta responde 403 (`test_corredor_recibe_403_por_get_y_post`, `test_corredor_y_usuarios_sin_rol_no_ingresan`). Bajo la lectura B no cumple ningún criterio.

**Discrepancias:** X-1. Redondeo `ROUND_HALF_UP` (D-05) y formato de montos (D-22) son provisionales.

**Mejoras:** ver [plan del rol Corredor](#5-plan-para-el-rol-corredor-hu-03-hu-04-hu-06).

### HU-04 · Validación de factores (#4) — A 100 % / B 0 %

**Requiere:** impedir guardar si la suma 8–19 supera 1 o el formato es incorrecto, también con factores directos.

**Implementado:** validación única en servidor y restricción en la base.

**Código:** `validaciones.py`: `validar_factores`, `normalizar_factores` · `servicios.py`: `_validar_valores` · migración `0002` de `calificaciones` (disparador de suma) · `cargas/lectura.py`: `_numeros`.

| CA | Estado (A) | Pruebas |
|---|---|---|
| 1 Suma ≤ 1 continúa | Cumplido | `test_suma_exactamente_1`, `test_factores_directos_sin_montos` |
| 2 Suma > 1 bloquea | Cumplido | `test_ut03_suma_mayor_que_1`, `test_una_unidad_sobre_el_limite`, `test_actualizacion_que_supera_uno` |
| 3 Indica el campo | Cumplido | `test_formato_de_factor_marca_la_columna` |
| 4 Factores directos | Cumplido | `DirectoTests`, `test_ingreso_directo_devuelve_30_columnas` |
| 5 Precisión | Cumplido | `test_sin_tolerancia`, `test_factor_conserva_ocho_decimales` |
| 6 Nada inválido guardado | Cumplido | `ReversionTests`, `test_si_falla_la_escritura_de_detalles_no_queda_nada` |
| 7 Revalidar tras corregir | Cumplido | `test_ajuste_manual_permite_revalidar` |

**Discrepancias:** X-1 (el Issue nombra al encargado «de un corredor»). D-05 por validar.

**Mejoras:** incluidas en el plan del rol Corredor.

### HU-05 · Carga CSV (#5) — A 100 % / B 13 %

**Requiere:** subir CSV, vista previa, errores por fila, duplicados, confirmación y resumen.

**Implementado:** dos tipos (montos y factores), máximo 2 MB y 200 filas, límite de frecuencia, original guardado con huella, grabación transaccional.

**Código:** `cargas/lectura.py`: `leer_archivo`, `_marcar_repetidas` · `cargas/servicios.py`: `preparar_carga`, `_clasificar`, `confirmar_carga`, `_grabar`, `_exigir_administrador` · `cargas/views.py` · `templates/cargas/carga.html` · ejemplos en `cargas/ejemplos/`.

| CA | Estado (A) | Pruebas |
|---|---|---|
| 1 CSV válido a revisión | Cumplido | `test_carga.py` `test_flujo_completo` |
| 2 Vista previa sin grabar | Cumplido | `test_no_toca_calificaciones_y_guarda_el_original` |
| 3 Errores y filas | Cumplido | `FilaTests`, `test_numera_como_la_planilla_y_salta_vacias` |
| 4 Duplicados y regla | Cumplido | Repetidas: error (`test_repetidas_quedan_todas_con_error`); existentes: actualizar (`test_actualiza_con_valores_anteriores`) o sin cambios |
| 5 Estructura no permitida | Cumplido | `ArchivoTests` `test_encabezado_exacto_y_en_orden` |
| 6 Confirmación autorizada | Cumplido | `test_tres_filas_correctas`, `test_solo_quien_subio_confirma` |
| 7 Resumen final | Cumplido | Conteo en `carga.html`; `test_flujo_completo` verifica el resultado por fila |
| 8 No altera a otras | Cumplido (A y B) | `test_otra_corredora_y_la_bolsa_no_cambian`, `test_corredor_y_anonimo_sin_acceso` |

**Discrepancias:** el corredor no accede a la carga (403). Política de filas con error y límites provisionales (D-08 a D-10, D-13 a D-15).

**Mejoras:** prueba que verifique el texto del conteo final (0,5 h). Si el corredor debe cargar en su corredora: 4–6 h adicionales al plan.

### HU-06 · Registro y modificación (#6) — A 100 % / B 29 %

**Requiere:** el encargado de un corredor registra y modifica; no toca Bolsa ni registros ajenos; queda auditoría.

**Implementado:** ingreso, modificación y eliminación lógica por el Administrador, con control de edición simultánea y auditoría en la misma transacción.

**Código:** `servicios.py`: `crear_calificacion`, `modificar_calificacion`, `eliminar_calificacion`, `motivo_de_proteccion`, `_bloquear` · `edicion.py`: `modificar`, `eliminar` · `auditoria/servicios.py`: `registrar` · `calificaciones/models.py`.

| CA | A | B | Pruebas |
|---|---|---|---|
| 1 Registro correcto | Cumplido | No | `CreacionTests` |
| 2 Validación de datos | Cumplido | No | `RechazoTests`, `PasoUnoTests` |
| 3 Modificación autorizada | Cumplido | No | `ModificacionTests` |
| 4 Rechaza modificar a otro corredor | Cumplido | Cumplido | `test_corredor_403_en_todas_las_rutas` |
| 5 No modifica Bolsa | Cumplido | Cumplido | `test_registro_de_bolsa`, `test_convive_con_el_registro_de_bolsa_sin_tocarlo` |
| 6 Constancia del cambio | Cumplido | No | `auditoria/tests/test_registro.py`, `test_transaccion.py` |
| 7 Relación instrumento, evento, corredora | Cumplido | No | `test_restricciones.py` |

**Discrepancias:** X-1. El Issue pide ligar la calificación «al corredor que realiza el registro»; hoy el Administrador **elige** la corredora y la auditoría anota al Administrador como responsable. La eliminación existe aunque este Issue no la pida (viene de C12).

**Mejoras:** plan del rol Corredor.

### HU-07 · Origen de las calificaciones (#7) — 100 %

**Requiere:** distinguir Bolsa de ajustes propios y proteger el original.

**Implementado:** campo `origen`, etiqueta con texto y color, filtro por origen, Bolsa protegida, prioridad de la propia en la vista consolidada (D-04).

**Código:** `models.py`: `Calificacion.Origen` y restricciones · `selectores.py`: `buscar_calificaciones` · `servicios.py`: `motivo_de_proteccion` · `lista.html`, `detalle.html`.

| CA | Estado | Pruebas / evidencia |
|---|---|---|
| 1 Bolsa identificada | Cumplido | `test_datos_del_evento_origen_y_fuente` |
| 2 Registro propio reconocible | Cumplido | Etiqueta con el nombre de la corredora |
| 3 Distinguir ambos | Cumplido, con observación | `test_la_corredora_consulta_la_bolsa_por_origen`; navegador |
| 4 Protege el original | Cumplido | `test_bolsa_403_y_sin_botones`, `test_registro_de_bolsa` |
| 5 No reemplaza a Bolsa | Cumplido | `test_la_propia_reemplaza_a_la_de_la_bolsa` (solo en pantalla), `test_al_eliminar_la_propia_reaparece_la_de_la_bolsa` |
| 6 Según permisos | Cumplido | `PrioridadYAislamientoTests` |

**Observación CA 3:** en la vista consolidada el corredor ve la propia **en lugar de** la de la Bolsa (comprobado: secuencia 10001). Para comparar debe filtrar por origen «Bolsa». No hay vínculo ni comparación lado a lado, y un «ajuste» es un registro propio que crea el Administrador.

**Mejoras:** enlace desde el detalle a la calificación de Bolsa del mismo evento (2–3 h, opcional). Corregir el título del Issue (0,1 h).

### HU-08 · Control de acceso y usuarios (#8) — criterios 100 %, descripción en conflicto

| CA | Estado | Pruebas / evidencia |
|---|---|---|
| 1 Sin sesión, bloqueado | Cumplido | `test_ruta_protegida_sin_sesion` y pruebas sin sesión por módulo |
| 2 Rechazo sin información | Cumplido | `test_acceso.py`, `test_bloqueo.py` |
| 3 Administrador accede | Cumplido | `test_navegacion.py` `test_administrador` |
| 4 Tras salir, no vuelve | Cumplido | `test_atras_no_muestra_pantallas_tras_cerrar_sesion` |
| 5 Contraseñas no visibles | Cumplido | Hash `pbkdf2_sha256` comprobado en la base temporal; **sin prueba propia** |
| 6 Operaciones registradas | Cumplido, con observación (D-28) | Calificaciones y cargas en auditoría; usuarios en el registro de `/admin` (`test_los_cambios_en_admin_quedan_registrados`); fallos en `django-axes` |

**Gestión de usuarios** (`cuentas/admin.py`: `SoloAdministrador`, `UsuarioAdmin`, `PerfilAdmin`, `CorredoraAdmin`; modelos `Corredora`, `Perfil`):

| Capacidad | Estado |
|---|---|
| Crear usuarios, cambiar datos, contraseña y grupo; activar o desactivar | Disponible en `/admin` |
| Borrar usuarios o corredoras | Bloqueado |
| Autoconcederse superusuario o permisos sueltos; cambiar a un superusuario | Bloqueado (con pruebas) |
| Gestionar grupos | 403 para el Administrador |
| Alta completa en un paso | No: usuario, luego grupo y «staff», y aparte el Perfil con la corredora |
| Registro público | No existe (cumple la descripción) |

**Frente a la descripción:** «sin registro público» e «inicio de sesión obligatorio» se cumplen; «una única cuenta administradora» no se impone; «sin cuentas por corredora» y «las corredoras no son usuarios» **no se cumplen** (X-2).


**Mejoras:** acordar X-2 y actualizar el Issue (1 h; cambiar el sistema a cuenta única costaría 6–10 h y rompería #1, #2 y #7). Perfil integrado en la ficha de usuario (2 h). Prueba de hash (0,5 h).

### HU-09 · Navegación por módulos (#9) — 86 %

**Código:** `templates/base.html` · `cuentas/context_processors.py`: `acceso` · `static/css/nuam.css` (`@media`) · páginas de error en `templates/`.

| CA | Estado | Pruebas / evidencia |
|---|---|---|
| 1 Panel principal | **Parcial** | Se llega a la consulta; no hay panel propio (D-26). `test_tras_ingresar_se_llega_a_la_consulta` |
| 2 Menú por permisos | Cumplido | `test_navegacion.py`, `test_menu_segun_rol` |
| 3 Módulo autorizado | Cumplido | `MenuTests.recorrer` abre cada enlace |
| 4 Módulo restringido | Cumplido | Pruebas 403 de ingreso, edición, carga y auditoría |
| 5 Regreso claro | Cumplido | Menú fijo, «Volver», «Ver el sitio» en `/admin` |
| 6 Computador y pantalla pequeña | **Parcial** | A 375 px emulados, consulta, ingreso, carga y auditoría sin desborde; falta dispositivo real |
| 7 Nombres y estilos | Cumplido | Plantilla y hoja de estilos únicas; `/admin` usa el estilo de Django |

**Discrepancias:** X-3. «Cálculo» no es un módulo aparte: está dentro del ingreso. Falta la prueba de navegación con usuarios (tarea del Issue).

**Mejoras:** decidir si la consulta vale como panel (0,5 h; un panel propio, 3–4 h). Prueba en teléfono (1 h). Prueba con usuarios y observaciones (2–3 h). Tercer rol, solo si se exige (4–6 h).

### HU-10 · Recuperación de contraseña por correo (#10) — 6 %

**Comprobado:** no hay rutas (`cuentas/urls.py` solo tiene ingresar y salir; `/cuentas/recuperar/` responde 404), ni enlace en el ingreso, ni plantillas, configuración de correo o pruebas. El correo no es obligatorio y los usuarios de demostración no tienen.

| CA | Estado | Observación |
|---|---|---|
| 1 Iniciar solicitud | No | |
| 2 Enlace temporal | No | |
| 3 Validez limitada y un solo uso | No | Django lo trae, sin conectar |
| 4 Rechazo de vencido o usado | No | |
| 5 Completar recuperación | No | |
| 6 No revelar cuentas | No | |
| 7 Política de contraseña | No | `AUTH_PASSWORD_VALIDATORS` existe y se aplica en `/admin`, no en una recuperación |
| 8 Sin texto plano | **Parcial** | Almacenamiento con hash; no existe envío que evaluar |

El cambio de contraseña actual solo existe en `/admin` (administradores) y por consola; no es recuperación por correo.

**Mejoras (si se confirma el alcance):**

| Trabajo | Horas |
|---|---|
| Vistas de recuperación de Django, 4 pantallas y correo | 3–4 |
| Correo de consola o archivo para local, plazo corto y correo único | 1–2 |
| Límite de solicitudes y revisión con el bloqueo de accesos | 1–2 |
| Pruebas de los 8 criterios y documentación | 2–3 |
| **Subtotal local** | **7–11** |
| Proveedor real de correo (requiere autorización y credenciales) | 2–4 |

## 5. Plan para el rol Corredor (HU-03, HU-04, HU-06)

| Opción | Cambios | Horas |
|---|---|---|
| **A. Mantener solo lectura** | Validar D-01 con el profesor y ajustar el texto de los Issues #3, #4, #5 y #6 | 1–2 |
| **B. El corredor escribe en su corredora** | Permiso nuevo; corredora tomada de la sesión; control de propiedad al modificar; Bolsa protegida; menú y botones | 8–11 |
| | Actualizar las pruebas que hoy exigen 403 y agregar las de aislamiento en escritura | 5–7 |
| | Documentación y revisión | 1–2 |
| | **Subtotal B** (la eliminación por corredor se decide aparte) | **14–20** |
| B + carga CSV del corredor | | +4–6 |

B subiría la lectura B de #3, #4 y #6 hasta cerca de la A. Se requiere autorización: hoy la regla del proyecto es corredor de solo lectura.

## 6. Resumen de esfuerzo

Estimaciones aproximadas para una persona que conoce el proyecto; no son mediciones.

| Paquete | Horas |
|---|---|
| Decisiones del equipo y profesor (X-1 a X-4, D-21, D-26) | 2–3 |
| Pruebas faltantes (#2, #5, #8) y evidencias en los Issues | 3–4 |
| #9: teléfono real y prueba con usuarios | 3–4 |
| Corregir textos y títulos de Issues | 1–2 |
| **Mínimo recomendado** | **9–13** |
| Opcional: rol Corredor con escritura | 14–26 |
| Opcional: HU-10 (local; correo real aparte) | 7–15 |
| Opcional: alta de usuarios, enlace a Bolsa, panel, tercer rol, cambio de contraseña | 13–18 |

Orden sugerido: 1) decidir roles y alcance de HU-10; 2) corregir Issues; 3) implementar lo decidido; 4) pruebas con usuarios.

## 7. Límites de esta auditoría

- No se probó en un teléfono real, con lector de pantalla ni con usuarios.
- En el navegador solo se revisaron los puntos dudosos (#7, #8, #9, #10); el resto se apoya en código y pruebas automáticas.
- Que un criterio se cumpla no valida las decisiones provisionales en que se apoya.
- Las tareas (casillas) de los Issues siguen sin marcar y ningún Issue se cerró.
