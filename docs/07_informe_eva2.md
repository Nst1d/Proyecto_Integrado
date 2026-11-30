# Análisis del informe de la EVA 2

Fuente **E2**: `Informe de evaluacion 2 .docx` (informe de diseño fechado el 17-11-2026, solo local). Es la referencia principal del trabajo grupal, complementada con C10, C11 y C12 (indicado el 26-11-2026). **Las contradicciones se informan antes de decidir.** Resueltas el 26-11-2026: C-01 (dos roles: Administrador y Corredor de solo lectura), C-02 (eliminación lógica) y C-03 (carga CSV obligatoria). Las demás siguen abiertas.

Describe un diseño, no software implementado (§1.1, §11). `§` = sección del informe.

## Contradicciones

| ID | Tema | Informe EVA 2 | En conflicto con | Gravedad |
|---|---|---|---|---|
| C-01 | Roles | Una sola cuenta administradora; las corredoras no son usuarios (§1.3, §6.1, §8.1, HU-01, HU-08, HU-09) | Roles y aislamiento entre usuarios (C10 p.3, p.17, p.18; C11 p.17; C12 p.15); decisión del equipo de dos roles (D-01). Además, las capturas de los Issues HU-01 a HU-07 y HU-09 aún hablan de usuarios por corredor, y la de HU-09 menciona gestión de usuarios y un «responsable de control» | Crítica |
| C-02 | Eliminación | No existe en casos de uso, historias, prototipo ni modelo | C12 p.7 y reglas del equipo (eliminación lógica y auditada) | Crítica |
| C-03 | Carga CSV | HU-05 es *Should* y condicionada (§4.2) | C12 p.10–p.15 la exige; el equipo la pidió para el administrador | Alta |
| C-04 | Bolsa y ajustes | Los ajustes nunca reemplazan el original y ambos se distinguen (HU-06, HU-07) | C12 p.7: al eliminar la propia «reaparece» la de Bolsa (sugiere ocultarla) | Media (D-04) |
| C-05 | Datos del ingreso | El modelo no tiene valor histórico; el formulario Figma no muestra mercado, secuencia, fecha de pago, valor histórico ni descripción; agrega «Guardar borrador» y estados sin definir | C11 p.12 (paso 1) | Alta |
| C-06 | Secuencia | Superior a 10.000 para el evento, sin excepción (§7.1, diagrama de clases) | Boceto ilustrativo C11 p.8: Bolsa con 1.580 y 2.210 | Media (D-06) |
| C-07 | Auditoría | Actor, acción, fecha, calificación y detalle JSON; sin corredora, fuente ni archivo, y sin declarar inmutabilidad. El prototipo registra consultas y accesos rechazados | C12 p.8 y campos exigidos por el equipo | Alta |
| C-08 | Archivos CSV | Temporales (§5.3, §5.5); §7.2 sugiere adjunto con huella | C12 p.13 y equipo: conservar el original con huella | Media |
| C-09 | Pantallas extra | Panel principal, configuración de seguridad y gestión de respaldos | C10 p.7: sin pantallas extra | Media |
| C-10 | Planificación interna | HU-09 «Cond.» (§4.2) y «Sprint 1» (§4.3.1). La Gantt asigna modelo y seguridad a un integrante distinto del indicado en §3.3 | — | Baja |
| C-12 | Defecto del documento | §5.4 cita la «Figura 4» (flujo BPMN), pero la imagen no está en el archivo | — | Baja (corregir informe) |
| C-13 | Identificación en CSV | Prototipo y §7.2 exigen un «identificador de evento» | C12 p.11: la fila identifica con mercado, instrumento, ejercicio y secuencia | Media |

## Efecto sobre D-02 y D-06

**D-02, resuelta solo en parte.** §7.1: «La regla exacta de duplicados depende de la clave de negocio acordada para secuencia, instrumento, ejercicio y procedencia». Da los componentes candidatos, no la regla.

Propuesta ajustada al modelo del informe (no aprobada):

| Entidad | Llave única | Origen |
|---|---|---|
| `EventoCapital` | instrumento + ejercicio + secuencia | Componentes de §7.1; composición propuesta |
| `Calificacion` | evento + corredora, `NULLS NOT DISTINCT`, solo activas | «Procedencia» de §7.1; «solo activas» por la eliminación lógica (C-02) |

- El mercado sale de la llave porque el DER lo guarda en `Instrumento`, de código único.
- Consecuencia: Bolsa y ajuste del mismo evento comparten secuencia (no coincide con el boceto C11 p.8).

**D-06, respaldada por el informe y por el texto de los PDF:** `CHECK (secuencia > 10000)` en `EventoCapital`, sin excepción para Bolsa. Reemplaza la excepción propuesta antes. Falta aprobar (C-06).

## Efecto en las demás decisiones

| Decisión | Aporte del informe | Situación |
|---|---|---|
| D-01 | Propone un único administrador | El equipo mantiene dos roles; falta validar con el profesor |
| D-03 | Originales de Bolsa protegidos, «restringido» (§8.1) | Apoya solo lectura |
| D-04 | «Mismo evento» = `EventoCapital`; ambos visibles | Casi resuelta; ver C-04 |
| D-09 | Confirmar solo la carga válida (§6.2, prototipo) | Apoyada |
| D-11 | `origen` e `id_carga` en la calificación | Compatible |
| D-12 | Historial de auditoría en casos de uso, mapa y prototipo | Resuelta: se incluye |
| D-13 | `FilaCarga` guarda estado y errores por fila | Aporta detalle |
| D-16 | `Instrumento` (código, mercado) y `EventoCapital` | Estructura sí; catálogos no |
| D-17 | Monto decimal no negativo; divisor mayor que cero (§7.1) | Parcial: faltan rangos y decimales |
| D-05, D-07, D-08, D-10, D-14, D-15, D-18, D-19, D-21 | Sin definición | Abiertas |

## Modelo de datos del informe (§5.2, §7)

| Entidad | Atributos del DER | Relación |
|---|---|---|
| Administrador | id, usuario (único), password_hash, activo, ultimo_acceso | 1 a N con CargaCSV y Auditoria |
| Corredor | id, nombre (único), activo | 0..1 a N con Calificacion |
| Instrumento | id, codigo (único), mercado, activo | 1 a N con EventoCapital |
| EventoCapital | id, instrumento, secuencia, fecha_pago, ejercicio, numero_dividendo, descripcion | 1 a N con Calificacion |
| Calificacion | id, evento, corredor, carga, origen, estado, creada_en, modificada_en | 1 a 0..30 DetalleFactor |
| DetalleFactor | id, calificacion, columna (8–37), monto, factor | Único (calificacion, columna) |
| CargaCSV | id, administrador, nombre_archivo, estado, fecha_carga, resumen_errores (JSON) | 1 a N FilaCarga |
| FilaCarga | id, carga, numero_fila, estado_validacion, datos_originales (JSON), errores (JSON) | N a 1 CargaCSV |
| Auditoria | id, administrador, calificacion, accion, fecha_hora, detalle_cambio (JSON) | — |

Identificadores `uuid`. Comparación y recomendación en 03.

## Historias de usuario (§4)

| HU | Historia | Prio. | Pts | Sprint | Requisitos E2 | Matriz | Observación |
|---|---|---|---|---|---|---|---|
| HU-01 | Inicio de sesión del administrador | Must | 5 | 1 | RF07, RNF01 | AUT-01, 02, 04 | C-01 |
| HU-02 | Búsqueda y filtrado | Must | 3 | 1 | RF01 | MAN-01 a 04, 09 | Incluye detalle y limpiar filtros |
| HU-03 | Montos y cálculo | Must | 8 | 2 | RF03 | ING-03, CAL-01 a 03 | Revisar antes de confirmar |
| HU-04 | Validación de factores | Must | 3 | 2 | RF03, RF04 | CAL-04, VAL | Captura: suma de columnas 8–19 |
| HU-05 | Carga CSV | Should | 8 | 2 (condicionado) | RF05, RF06 | CSV, SEG | C-03 |
| HU-06 | Registro y modificación | Must | 5 | 2 | RF02 | ING, MOD, AUD | Sin eliminación (C-02) |
| HU-07 | Origen Bolsa / corredora | Must | 3 | 1 | RF07 | MAN-08, MOD-04 | C-04 |
| HU-08 | Control de acceso y seguridad | Must | 5 | 1 | RNF01, RNF06 | AUT, SEG | C-01, C-09 |
| HU-09 | Navegación por módulos | Should | 3 | 1 / condicionado | RNF05 | UI-01 a 03 | C-10 |

La auditoría no tiene historia propia: el prototipo la llama «HU-12 propuesta».

## Requisitos funcionales y no funcionales

El informe solo **cita códigos** del informe U1; no trae sus textos.

| Códigos | Tema según §2.2 y §4.2 |
|---|---|
| RF01 | Consulta con filtros |
| RF02 | Registro y modificación |
| RF03, RF04 | Montos, factores y validación |
| RF05, RF06 | Carga CSV, errores y duplicados |
| RF07 | Autorización y separación de origen |
| RF08 | Auditoría de cambios |
| RNF01 | Control de acceso |
| RNF02 | Precisión del cálculo |
| RNF03 | Trazabilidad |
| RNF04 | Respaldo y recuperación |
| RNF05 | Navegación |
| RNF06 | Seguridad (asociado a HU-08) |

Además, §8 define amenazas (SQL, XSS, CSRF, límite de intentos, HTTPS, sesiones con caducidad) y estándares (PEP 8, Decimal, ORM, secretos, revisión por PR). §9 pide medir rendimiento con 100, 1.000 y 10.000 registros, sin umbral acordado.

## Arquitectura (§5)

Vistas 4+1: casos de uso, clases, componentes, procesos (imagen ausente, C-12) y despliegue. Tres capas con Django y PostgreSQL; despliegue propuesto con proxy HTTPS, servidor WSGI, base restringida y respaldos cifrados. GitHub Actions es propuesta.

## Prototipo (§6, Figma)

| Pantalla | Contenido visto | Observación |
|---|---|---|
| Acceso | Usuario y contraseña | «Reservado al administrador» (C-01) |
| Panel principal | Menú lateral y seis módulos | C-09 |
| Registrar | Corredora, instrumento, evento, origen, ejercicio, dividendo | C-05 |
| Calcular factores | Tabla columna, monto, factor, validación; error de divisor cero | Ejemplo 60.000 / 40.000 |
| Importar CSV | Previsualizar; válida, error, duplicado; confirmar válidas | Sin selector factores/montos (C12 p.10) |
| Auditoría | Fecha, operación, registro, resultado | C-07 |
| Móvil | Acceso y consulta; filtros contraíbles; tarjetas | C11 p.10 pide tabla con columnas fijas |

Guía visual: menú azul oscuro, fondo claro, una columna en móvil. No hay capturas de escritorio de la consulta, el detalle ni la configuración.
