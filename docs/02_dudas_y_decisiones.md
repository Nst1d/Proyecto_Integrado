# Contradicciones, ambigüedades y decisiones pendientes

Nada de lo marcado como «Propuesta» está aprobado.

## D-01 · Corredor de solo lectura (crítica, validar con el profesor)

**Decisión del equipo (aprobada el 26-11-2026, pendiente de validar con el profesor):** el corredor solo inicia sesión, busca, filtra y consulta. También se aprobó una interfaz básica provisional mientras falte el prototipo de la U2.

**Qué dicen los PDF:**

| Fuente | Texto resumido |
|---|---|
| C12 p.2 | La aplicación debe modificar y eliminar calificaciones **propias** |
| C12 p.6 | El **corredor** selecciona una fila y presiona Modificar |
| C12 p.7 | La eliminación de ejemplo se limita a registros del usuario |
| C12 p.9, p.15, p.19 | «Solo para lo propio»; modificar/eliminar una propia; corredor B no accede a la de A |
| C11 p.17 | Caso de aislamiento: «lo que **ingresó el corredor A**» |
| C11 p.16; C12 p.13, p.14 | La corredora de lo grabado sale de la sesión, no del formulario ni del archivo |

**Impacto:** los casos de prueba de las clases 11 y 12 suponen que el corredor escribe. Con solo lectura, la demostración podría considerarse incompleta. Además, el administrador no tiene una corredora en su sesión, por lo que AUT-08 no se puede cumplir tal como está escrito.

**Propuesta:** consultar al profesor antes de la fase 3. Implementar los permisos como permisos de Django asignados a grupos, y la regla de propiedad en un solo lugar, para que cambiar la decisión sea cambiar asignaciones y no reescribir código.

**Pregunta sugerida:** «Definimos que el corredor solo consulta y que el administrador ingresa, modifica, elimina y carga. ¿Cumple el HDU, o el corredor debe poder escribir sobre las calificaciones de su corredora?»

**C-01 resuelta (26-11-2026):** rigen **dos roles** (Administrador y Corredor de solo lectura), por sobre la cuenta única del informe EVA 2 (C-01 en [07](07_informe_eva2.md)). Pendiente: ajustar el informe y los Issues HU-01, HU-08 y HU-09, o justificar la diferencia ante el profesor. La validación del corredor de solo lectura sigue pendiente.

**C-02 y C-03 resueltas (26-11-2026):** se implementan la eliminación lógica (unitaria, confirmada, por POST y auditada) y la carga masiva CSV como obligatoria. Pendiente: reflejarlo en el informe (casos de uso, historias, prototipo, modelo y prioridad de HU-05).

## Aporte del informe EVA 2

Ver [07_informe_eva2.md](07_informe_eva2.md): contradicciones C-01 a C-13 y su efecto en cada decisión. La tabla siguiente conserva las propuestas originales; ninguna se modifica hasta la respuesta del equipo. Resumen: D-12 queda resuelta (se incluye la consulta de auditoría); D-02 cambia a una propuesta ajustada y D-06 pasa a «> 10.000 sin excepción», ambas por aprobar.

## Aprobación provisional de D-02, D-06 y el modelo (26-11-2026)

- **D-02:** evento único por instrumento + ejercicio + secuencia; una calificación activa por evento y corredora (la Bolsa tampoco se repite).
- **D-06:** secuencia mayor que 10.000 para todo evento.
- **Modelo:** el del informe EVA 2 con los cambios de 03.

Incertidumbres que siguen abiertas (validar con el profesor o el HDU):

| ID | Incertidumbre | Si cambia |
|---|---|---|
| I-01 | Composición exacta de la llave única (¿intervienen mercado, fecha de pago o dividendo?) | Migración nueva de las restricciones |
| I-02 | Cómo se identifica un mismo evento compartido entre Bolsa y corredoras (D-04) | Cambia la relación `EventoCapital`–`Calificacion` |
| I-03 | Secuencia de la Bolsa: el boceto C11 p.8 muestra 1.580 y 2.210 | Se relaja el `CHECK` para Bolsa |

La tabla siguiente conserva las propuestas originales; para D-02 y D-06 rige esta sección.

## Criterios provisionales de la fase 2 (por validar)

- El administrador consulta todas las calificaciones activas (D-03).
- ~~La grilla muestra el registro de Bolsa y el propio del mismo evento (D-04).~~ Reemplazado el 29-11 por la [prioridad de la propia](#decisiones-provisionales-de-filtros-y-grilla-29-11-2026).
- Un usuario con ambos grupos queda como Corredor; sin grupo, o corredor sin corredora, recibe acceso denegado.
- `/admin`: el administrador crea y cambia usuarios, corredoras y perfiles, sin borrar ni otorgar privilegios de superusuario (D-20).
- La sesión termina al cerrar el navegador. El plazo de caducidad y el límite de intentos no están definidos en las fuentes.

## Decisiones de negocio y diseño

| ID | Tema | Problema | Propuesta | Quién decide |
|---|---|---|---|---|
| D-02 | Llave única | Se exige, pero no se define (C11 p.7). C10 p.15 remite al modelo propio; C12 p.5 advierte que sin ella la recarga duplica | Corredora (o Bolsa) + mercado + instrumento + ejercicio + secuencia, entre registros activos | U2 / HDU |
| D-03 | Administrador | «Calificaciones autorizadas» no está definido. ¿Puede crear o modificar las de la Bolsa? C12 p.6 dice que no se modifican, en el contexto del corredor. ¿Cómo elige la corredora? | El admin elige la corredora al crear; Bolsa de solo lectura hasta confirmar | Equipo + profesor |
| D-04 | Bolsa vs. propia | C11 p.9 pregunta cuál mostrar; C12 p.7 implica que la propia oculta la de la Bolsa; el boceto de C11 p.8 muestra ambas. No se define qué es «el mismo evento»; si incluye secuencia, las muestras no coinciden (10.001 vs 1.580) | La propia reemplaza a la de la Bolsa en la grilla; definir llave del evento con el HDU | HDU / U2 |
| D-05 | Redondeo | La suma redondeada puede dar 1,00000001 (C11 p.14), pero no puede superar 1 (C11 p.7, p.13). El PDF pide definirlo con el docente | `ROUND_HALF_UP`, sin tolerancia: se rechaza y el usuario ajusta en el paso 3 | Profesor |
| D-06 | Secuencia | «> 10.000» (C11 p.12): 10.000 quedaría rechazada. El boceto muestra Bolsa con 1.580 y 2.210 (C11 p.8) | Estricto (mínimo 10.001) para corredoras; Bolsa sin esa restricción | HDU |
| D-07 | Campos fijos al modificar | Pregunta abierta (C12 p.6) | No editar los campos de la llave única ni la corredora | Equipo / U2 |
| D-08 | Formato CSV | Solo hay un ejemplo (C12 p.11), sin dividendo ni valor histórico, que sí están en el paso 1 | `;`, UTF-8, decimales con coma o punto sin separador de miles, encabezados del ejemplo más `dividendo` y `valor_historico` | Equipo / HDU |
| D-09 | Filas con error | Ambas políticas válidas (C12 p.10). C10 p.7 dice que el CSV con errores «se rechaza»; C12 p.15 que «esas filas no se graban» | Grabar solo las válidas tras confirmación (igual al boceto de C12 p.12) | Equipo |
| D-10 | Límites de carga | Se exigen sin valores (C12 p.14) | 2 MB y 1.000 filas | Equipo |
| D-11 | «Origen» | Significa Bolsa/Corredor en la grilla (C11 p.8) y manual/archivo en el log y la fuente (C12 p.8, p.13) | Dos conceptos: **origen** (Bolsa/Corredora) y **fuente** (Manual/Archivo) | Equipo |
| D-12 | Pantalla de auditoría | El equipo exige consultarla; C10 p.7 pide no hacer pantallas extra | Confirmar si el HDU la incluye; si no, vista mínima de solo lectura | HDU / profesor |
| D-13 | Auditoría de una carga | No se define el detalle | Un registro por la carga y uno por cada calificación creada o modificada | Equipo |
| D-14 | Recarga y eliminadas | No se define qué pasa si el CSV trae un evento eliminado, o filas sin cambios | Crear un nuevo registro activo; sin cambios, no auditar la fila (sí la carga) | Equipo |
| D-15 | Filas repetidas en un mismo CSV | No se menciona | Marcar como error las repeticiones | Equipo |
| D-16 | Catálogos y campos | No se definen mercados (solo «ACN» en un ejemplo), instrumentos, significado de columnas 8–37, tipos, obligatoriedad de dividendo, valor histórico y descripción | No inventar: esperar el HDU | HDU |
| D-17 | Montos y factores | No se indica si se permiten negativos, decimales en montos, ni rango de factores 20–37 | Esperar el HDU; `NUMERIC(12,8)` limita el factor a menos de 10.000 | HDU / profesor |
| D-18 | Ajuste de factores | En el paso 3 se pueden ajustar (C11 p.12). ¿Se conservan los montos que ya no coinciden? | Conservar ambos y dejar el cambio en auditoría | Equipo |
| D-19 | Corredora en auditoría | Para registros de Bolsa o acciones del administrador | Corredora de la calificación afectada; vacía si es de Bolsa | Equipo |
| D-20 | Gestión de usuarios | No se pide pantalla | Usar `/admin` de Django solo para usuarios y corredoras, sin acceso de escritura a calificaciones ni auditoría | Equipo |
| D-21 | Filtros obligatorios | C11 p.8 marca instrumento como opcional; no dice si los otros son obligatorios | Mercado, origen y ejercicio obligatorios para buscar | HDU |
| D-22 | Entrada de montos y factores | C11 p.12 dice que las columnas que no aplican quedan en 0; no define celdas vacías, miles ni si se puede grabar con los 30 factores en 0 | Columna ausente = 0; valor vacío = error; sin separador de miles; los 30 en 0 cumplen la regla de la suma | HDU / profesor |

## Decisiones provisionales del ingreso (29-11-2026)

Aprobadas por el usuario para programar el ingreso. **Siguen sujetas a validación académica** y no son reglas oficiales de NUAM.

| ID | Decisión aplicada | Limitación |
|---|---|---|
| D-22 | Montos y valor histórico: sin separador de miles; coma o punto solo como decimal; se **rechaza** un separador seguido de exactamente 3 cifras. Los factores no cambian. Regla única en `validaciones.py`, reutilizable en CSV | Un decimal de 3 cifras se escribe con otra cantidad (`192,7700`). También se rechazan casos no ambiguos como `0,125` o `1234,567` |
| D-05 | `ROUND_HALF_UP`, 8 decimales; suma 8–19 mayor que 1 se rechaza; sin compensación | El usuario ajusta a mano en el paso 3 |
| D-16 | Se usan los instrumentos y corredoras existentes, marcados en pantalla como provisionales. Obligatorios: instrumento (define el mercado), ejercicio, secuencia, corredora y método. Opcionales: fecha de pago, dividendo, valor histórico y descripción | No hay pantalla para crear instrumentos; el catálogo es de demostración |
| D-03 | El administrador elige la corredora (solo activas). No se ingresan ni cambian registros de Bolsa. El corredor solo consulta | Corredor de solo lectura pendiente de validar (D-01) |
| D-18 | Se conservan los montos originales. La auditoría guarda el origen de los factores (calculados, ajustados o directos) y, en cada ajuste, el valor calculado | No hay columna nueva en la base: la pantalla de detalle lo deduce recalculando; si cambia el redondeo, vale lo guardado en la auditoría |

Supuestos técnicos propios de este tramo:

| Supuesto | Dónde cambiarlo |
|---|---|
| Ejercicio: año de 4 cifras | `reglas.py` |
| Descripción: hasta 1.000 caracteres en el formulario | `formularios.py` |
| Número de dividendo: texto libre, hasta 50 caracteres (el de la base) | Modelo |
| En el formulario, una columna sin valor es 0 | `formularios.py` |
| Con ingreso directo, los 30 factores en 0 se pueden grabar, con aviso | `ingreso.py` |


## Decisiones provisionales de modificar y eliminar (29-11-2026)

D-07 fue aprobada por el usuario de forma **provisional, pendiente de validación académica**.

| ID | Decisión aplicada | Limitación |
|---|---|---|
| D-07 | No se modifican corredora, instrumento, ejercicio, secuencia ni mercado. Sí: montos, factores, método, fecha de pago, dividendo, valor histórico y descripción. Una identificación errónea se corrige eliminando e ingresando de nuevo | Los campos editables son propios de la calificación, no del evento compartido |
| D-03 | Bolsa: sin modificación ni eliminación. El Administrador opera sobre corredoras activas | «Corredoras autorizadas» = corredoras activas (interpretación aprobada provisionalmente por el usuario el 29-11) |
| D-18 | Si los montos no cambian se conservan los factores ajustados; si cambian, se recalculan. La auditoría guarda el estado anterior y el nuevo | — |

Supuestos técnicos de este tramo:

| Supuesto | Motivo o límite |
|---|---|
| Una calificación de corredora inactiva tampoco se puede eliminar | Criterio conservador; reactivar la corredora lo permite |
| Un envío sin cambios no escribe ni audita | Evita registros vacíos |
| Al pasar a factores directos se dejan de guardar los montos | Los anteriores quedan en la auditoría; se avisa en pantalla |
| La operación se audita como fuente manual y la calificación conserva su fuente original | Falta definirlo para registros cargados por archivo (CSV) |
| Un envío que incluya un campo identificador se rechaza completo (400) | Aunque repita el valor grabado |
| Dos cambios sobre el mismo registro: gana el primero; el segundo debe volver a cargar | No hay fusión de cambios |
| Una calificación eliminada no se ve ni se restaura desde la aplicación | No se pidió restauración |
| Datos de demostración con pocas columnas: al modificarlos se completan las 30 | Las columnas ausentes valen 0 |

## Decisiones provisionales de filtros y grilla (29-11-2026)

D-04 y D-21 fueron aprobadas por el usuario de forma **provisional, pendientes de validación académica**.

| ID | Decisión aplicada | Limitación |
|---|---|---|
| D-04 | En la vista consolidada del corredor, su calificación activa reemplaza a la de la Bolsa del mismo evento (instrumento, ejercicio y secuencia; el mercado es del instrumento). La de la Bolsa no se modifica: reaparece al eliminar la propia y se consulta con el origen «Bolsa» | El boceto de C11 p.8 muestra ambas (C-04). Entre corredoras no hay prioridad |
| D-21 | Obligatorios: mercado, origen y ejercicio. Opcional: instrumento | — |

Supuestos propios de este tramo:

| Supuesto | Motivo o límite |
|---|---|
| Sin filtros válidos no se muestra ningún registro | Consecuencia de D-21 |
| Orígenes: el corredor elige «Consolidado», «Bolsa» o «Mi corredora»; el Administrador «Todos», «Bolsa» o «Corredoras» | Las fuentes no listan los valores |
| «Todos», para el Administrador, no aplica prioridad: ve ambos registros, también los de corredoras inactivas (sin acciones) | La visibilidad no cambió |
| El detalle de un registro de Bolsa sigue accesible al corredor aunque lo reemplace el propio | La prioridad ordena la vista, no restringe el acceso |
| El ejercicio se escribe (4 cifras); mercados e instrumentos salen de la base, incluidos los inactivos | Permite consultar registros antiguos |
| La última búsqueda válida se guarda en la sesión para «Volver a la consulta» y tras eliminar | Se descarta al cerrar sesión |
| Las acciones van en cada fila; «Carga masiva» está sobre los filtros, solo para el Administrador | MAN-11 |
| Orden fijo: ejercicio, instrumento, secuencia, origen, corredora | No se pidió elegir el orden |
| Una columna sin registro se muestra como 0,00000000 | C11 p.12 |

## Decisiones provisionales de la carga CSV (29-11-2026)

El usuario autorizó usar las propuestas D-08 a D-10 y D-13 a D-15 como **criterios provisionales, pendientes de validación académica**.

| ID | Decisión aplicada | Limitación o contradicción |
|---|---|---|
| D-08 | `;`, UTF-8 (con o sin BOM), encabezado exacto: `tipo;mercado;instrumento;ejercicio;secuencia;fecha_pago;dividendo;valor_historico;descripcion;c8…c37`. Fecha `dd-mm-aaaa`. Decimales con la regla D-22. Una celda de monto o factor vacía es error: se escribe 0 | El archivo de C12 p.11 no trae `dividendo` ni `valor_historico` |
| D-09 | Se graban solo las filas válidas, tras vista previa y confirmación | **Contradicción:** C10 p.7 dice que el CSV con errores «se rechaza»; C12 p.10 admite ambas políticas y p.15 dice que esas filas no se graban. Validar |
| D-10 | 2 MB y **200 filas** (la propuesta decía 1.000) | La grabación es fila a fila; 1.000 filas excederían el tiempo de una petición. Se ajusta en `NUAM_CSV_MAXIMO_FILAS` tras optimizar y medir |
| D-13 | Un registro `CARGAR` por carga y uno `CREAR` o `MODIFICAR` por calificación afectada, con fuente archivo y referencia `carga <identificador>` | — |
| D-14 | Si la calificación fue eliminada, se crea una nueva. Una fila idéntica no escribe ni audita | — |
| D-15 | Todas las filas que repiten instrumento, ejercicio y secuencia quedan con error | No se elige cuál es la correcta |
| D-23 | El resumen de la carga (archivo, tamaño, SHA-256, filas y resultado) vive en `CargaCSV` y `FilaCarga` | La auditoría se une por la referencia en texto, no por clave foránea: no se alteraron tablas existentes |

Supuestos de este tramo:

| Supuesto | Motivo o límite |
|---|---|
| El Administrador elige la corredora (activa) y el tipo; la corredora nunca viene del archivo | D-03 |
| El archivo no crea mercados ni instrumentos; uno inactivo no admite calificaciones nuevas | D-16 |
| Una fila que actualiza reemplaza todos los campos editables; un campo vacío queda vacío | El archivo es la versión completa de la fila |
| Un registro actualizado por archivo pasa a fuente Archivo | La fuente indica el último origen de sus datos |
| Todo o nada al confirmar: si algún registro cambió desde la vista previa, no se graba ninguna fila | Evita pisar cambios; se vuelve a subir el archivo |
| Solo confirma quien subió el archivo, una sola vez | — |
| Se rechazan textos que empiezan con `=`, `+`, `-` o `@` | CSV Injection. El original descargable conserva su contenido: la pantalla lo advierte |
| El original se guarda en la base con su SHA-256; las cargas no confirmadas se conservan | Falta definir plazo de retención |
| Un archivo rechazado completo no se guarda ni se audita | No hubo operación |

**D-25 (provisional): frecuencia de cargas.** Un usuario puede guardar hasta 10 archivos en 10 minutos (`NUAM_CSV_LIMITE_CARGAS`, `NUAM_CSV_VENTANA`); el siguiente recibe 429 con el tiempo de espera. Las fuentes no fijan un valor. No cuentan los archivos rechazados completos (no se guardan; máximo 2 MB y solo Administrador) ni la confirmación.


Desde el 29-11 también se rechazan, como supuestos propios: controles o marcas invisibles en cualquier celda, saltos de línea fuera de la descripción, fórmulas en mercado e instrumento (incluidas las de ancho completo) y códigos de más de 50 caracteres.

## Consulta de auditoría y páginas de error (29-11-2026)

| Tema | Decisión aplicada | Limitación |
|---|---|---|
| D-12 | Pantalla de solo lectura para el rol Administrador, filtros opcionales y 25 por página | El permiso se comprueba por rol; no se cambiaron permisos en la base |
| Registro de carga | Se ve la referencia y un enlace a la carga | — |
| 403 y 404 | Regreso a `/` y redirección a los 5 segundos, cancelable con botón o Escape; nunca en la propia pantalla de inicio | Riesgo WCAG 2.2, criterio 2.2.1: 5 segundos es poco tiempo |
| 429 | Se conserva la pantalla de bloqueo existente, que ya usa la identidad NUAM | Sin cambios |
| 503 | Se responde cuando falla la conexión con la base en una vista o al guardar la sesión | |

## HU-08 y HU-09: criterios provisionales (29-11-2026)

| ID | Tema | Decisión provisional | Por validar |
|---|---|---|---|
| D-26 | «Panel principal» (informe, HU-09 criterio 1) | La consulta de calificaciones es la pantalla principal, con el menú en todas las pantallas. No se creó una pantalla extra (C10 p.7; C-09) | Si se exige un panel aparte |
| D-27 | «Configuración de seguridad» (título de HU-08 y prototipo P09) | Los criterios de aceptación no piden pantalla: se configura en `settings.py`; usuarios en `/admin` (D-20) | Si se exige la pantalla |
| D-28 | Operaciones que se registran (HU-08, criterio 6) | Cambios de calificaciones y cargas en la auditoría; cambios de usuarios, corredoras y perfiles en el registro de `/admin`. No se registran consultas ni ingresos correctos | Si deben verse en la pantalla de auditoría (C-07) |

**Contradicción nueva (informar al equipo):** los Issues actuales de `Nst1d/Proyecto_Integrado` no coinciden con el informe. HU-09 habla de varios perfiles, encargado tributario, gestión de usuarios y «responsable de control», mientras el informe lo reduce a un administrador (C-01, C-10). Existe además una **HU-10, recuperación de contraseña** (Should), marcada en el propio Issue como pendiente de confirmar: **no se implementó** porque requiere pantallas y un servicio de correo.

## Supuestos provisionales de la auditoría (27-11-2026, sin validar)

Implementados en la app `auditoria`. Autorizados para programar; **las decisiones siguen pendientes**.

| ID | Supuesto aplicado | Si cambia |
|---|---|---|
| D-13 | Un registro por la carga y uno por cada calificación afectada, unidos por la referencia | Servicio de carga y restricciones del modelo |
| D-19 | Corredora de la calificación afectada, vacía si es de Bolsa. La del responsable se guarda aparte | `registrar()` |
| D-23 | Fuentes admitidas: manual y archivo. No se definió «otro origen autorizado» | Opción nueva y migración |
| D-23 | El registro general de una carga no guarda valores: falta definir qué resume | Restricción `auditoria_datos_segun_accion` y migración |
| D-23 | La referencia admite letras, números, espacios y `._-:#()[]`, hasta 255 caracteres; sin rutas, direcciones ni parámetros | `servicios.py`. Un nombre de archivo con otros signos se rechaza: usar un identificador o la huella |
| D-23 | No se registran consultas ni accesos rechazados (el prototipo sí, C-07) | Alcance del bloque B |


D-12 (consulta de auditoría): implementada el 29-11 ([decisiones](#consulta-de-auditoría-y-páginas-de-error-29-11-2026)).

## Supuestos provisionales del cálculo (27-11-2026, sin validar)

Implementados en `calificaciones/calculo.py` y `validaciones.py`. **Ninguno es una regla definitiva.**

| ID | Supuesto aplicado | Respaldo | Si cambia |
|---|---|---|---|
| D-05 | Cada factor se redondea con `ROUND_HALF_UP` a 8 decimales. No se compensa ni se tolera el exceso: una suma 8–19 de 1,00000001 se muestra, no se puede grabar y debe ajustarse a mano | C11 p.14 usa `ROUND_HALF_UP` en un ejemplo de otro dominio y pide definir la regla con el docente. «No superar 1» sí está en C11 p.7 y p.13 | Constante `REDONDEO_FACTOR` en `reglas.py` y sus pruebas. Un reparto de la diferencia requiere lógica nueva |
| D-17 | No se admiten montos ni factores negativos | Informe EVA 2 §7.1 (montos). Para factores es supuesto propio; la base no lo impide (DB-02) | `validaciones.py` y restricción de la base |
| D-17 | Montos con hasta 8 decimales y menores que 10^16; factores ingresados con hasta 8 decimales. Lo que excede se rechaza, no se redondea | Coincide con las columnas actuales; la precisión de montos es provisional | `reglas.py` y migración |
| D-17 | Los factores 20–37 pueden superar 1; el límite (menor que 10.000) es el de `NUMERIC(12,8)` | C11 p.14 | Validación adicional |
| D-22 | Una columna no entregada vale 0; un valor entregado vacío es un error | C11 p.12 (columnas que no aplican) | La carga CSV debe decidir qué hace con celdas vacías (D-08) |
| D-22 | Se acepta coma o punto decimal, sin separador de miles. **Riesgo:** «192.770» se lee como 192,77 | C11 p.12 y C12 p.11 (coma o punto) | Formato de entrada del formulario y del CSV |
| D-18 | El cálculo no decide qué ocurre con los montos tras ajustar factores | Sin definición | Servicio de grabación |

Preguntas sugeridas al profesor (D-05): «Con el redondeo a 8 decimales la suma 8–19 puede dar 1,00000001. ¿Qué método de redondeo se usa? ¿Se rechaza para que el usuario ajuste, o el sistema compensa la diferencia, y en qué columna?»

**Redondeo (D-05):** el sistema nunca modifica un factor para compensar la diferencia. Entrega los factores tal como resultan del redondeo; `validar_factores` rechaza la suma excedida e informa su valor, y todo ajuste lo hace el usuario de forma explícita. Un cambio de este comportamiento requiere una decisión validada.

### Riesgo de D-22: separadores decimales y de miles

**Estado: resuelto de forma provisional el 29-11** ([decisiones](#decisiones-provisionales-del-ingreso-29-11-2026), opción B). Falta la confirmación del profesor. Lo siguiente describe el análisis previo.

La función acepta un solo separador (coma o punto) y siempre lo trata como decimal. No puede saber si quien escribió quiso separar miles. Comportamiento observado el 27-11:

| Texto | Resultado | Riesgo |
|---|---|---|
| `192.770` | 192,77 | **Alto:** si se quiso escribir 192.770, queda mil veces menor, sin aviso |
| `1.000` | 1 | **Alto**, igual |
| `1,000` | 1 | **Alto** para quien use la coma como separador de miles |
| `0,5` | 0,5 | Ninguno |
| `192770` | 192770 | Ninguno |
| `192.770.580`, `192,770,580` | Rechazado | Ninguno: se pide corregir |
| `1.000,50`, `1,000.50`, `1 000` | Rechazado | Ninguno |

El material escribe los montos con punto de miles (C11 p.15: 192.770.580) y a la vez admite punto o coma decimal en el CSV (C12 p.11). Un monto mal leído cambia el divisor y, con ello, los 30 factores; la regla de la suma no lo detecta.

Opciones evaluadas:

| Opción | Efecto |
|---|---|
| A. Solo coma decimal y rechazar el punto en formularios y CSV | Sin ambigüedad; contradice el «coma o punto» de C12 p.11 |
| B. Rechazar el separador seguido de exactamente 3 dígitos | Atrapa los casos típicos de miles; rechaza decimales legítimos de 3 cifras |
| C. Declarar el formato en cada entrada (campo o encabezado del CSV) | Explícito; más trabajo para el usuario |
| D. Mantener la regla, con ayuda en pantalla y vista previa del valor interpretado | No impide el error; depende de que el usuario lo revise |

Pregunta sugerida al profesor: «En el formulario y en el CSV, ¿qué separador decimal se usa y se permite separador de miles?»

## Contradicciones ya resueltas

| Tema | Resolución |
|---|---|
| C10 pide MongoDB Atlas (p.3, p.14, p.20) | C11 p.6 permite una sola base relacional con columnas JSON. Se usa PostgreSQL; justificar en la propuesta |
| C10 p.10 usa `.venv` | El proyecto usa `venv`; ambos están ignorados |
| C10 p.11 pide PR; el equipo exige autorización | Los PR se mantienen; commits, push y merge requieren autorización |

