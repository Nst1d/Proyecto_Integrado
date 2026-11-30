# Matriz de requisitos

Requisitos y criterios de aceptación. El cumplimiento por Issue está en la [auditoría](14_auditoria_issues.md).

Fuentes: **C10**, **C11**, **C12** (PDF de las clases) y **EQ** (decisión del equipo). `p.` = página del PDF.

## Entorno, repositorio e instalación

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| ENT-01 | Repositorio en GitHub con README y .gitignore | C10 p.3, p.10 | Must | Existe y se puede clonar |
| ENT-02 | Acceso para todo el grupo y el docente | C10 p.10 | Must | Todos figuran como colaboradores |
| ENT-03 | Commits de todos los integrantes | C10 p.20; C11 p.5 | Must | El historial muestra a cada integrante |
| ENT-04 | Ramas `main`, `dev`, `feature/HU-xx` | C10 p.11; C11 p.11; C12 p.9 | Must | Cada historia entra a `dev` por rama propia |
| ENT-05 | Pull request revisado por otro integrante | C10 p.11 | Must | PR con revisión antes del merge |
| ENT-06 | Commits pequeños y claros («HU-03: ...») | C10 p.11 | Should | Mensajes identifican historia |
| ENT-07 | Nunca subir contraseñas, cadenas de conexión ni datos reales | C10 p.10, p.11 | Must | `.env` ignorado; historial sin secretos |
| ENT-08 | Entorno virtual y `requirements.txt` | C10 p.10 | Must | Instalación reproducible |
| ENT-09 | README: requisitos y versiones, pasos, variables con `.env.example`, creación de tablas y datos de prueba, usuarios por rol, ejecución de pruebas | C12 p.17 | Must | Contiene los 6 puntos |
| ENT-10 | Instalación en equipo limpio siguiendo solo el README | C12 p.2, p.17 | Must | Otro integrante la levanta sin ayuda |
| ENT-11 | Script que recree la base con datos de prueba | C12 p.19 | Must | Un comando deja la base lista |
| ENT-12 | Log técnico de errores en archivo, aparte de la auditoría | C12 p.17 | Should | Un error queda en archivo, sin secretos |
| ENT-13 | Docker (docker-compose) | C12 p.17 | Could | Levanta app y base |

## Base de datos

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| BD-01 | Base relacional en la nube | C10 p.2, p.3; C11 p.6 | Must | Django conectado a PostgreSQL con SSL |
| BD-02 | Usuario de base de datos con mínimo privilegio | C10 p.12 | Must | La app no usa el rol `postgres` en ejecución |
| BD-03 | Tablas desde el modelo con PK, FK, UNIQUE, NOT NULL, CHECK | C10 p.12; C11 p.6 | Must | Restricciones activas; FK inexistente falla |
| BD-04 | Datos de prueba ficticios: válidos, límite, inválidos, 2+ corredoras y registros de Bolsa | C10 p.13; C11 p.11 | Must | Semilla ejecutable |
| BD-05 | Llave única de la calificación | C11 p.7, p.16; C12 p.5, p.13 | Must | No existen duplicados |
| BD-06 | Factores en decimal exacto, `NUMERIC(12,8)`; nunca float | C11 p.7, p.14 | Must | Tipo en base y `Decimal` en código |
| BD-07 | Datos no estructurados (CSV original, detalle del log) guardados y justificados | C11 p.6 | Must | Se recuperan y la decisión está explicada |
| BD-08 | Sin MongoDB: PostgreSQL con JSONField (opción válida) | C11 p.6; EQ | Must | Auditoría en JSONField |

## Interfaces, autenticación y permisos

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| UI-01 | Plantilla base: encabezado (logo, usuario, cerrar sesión), menú, contenido, pie | C10 p.16 | Must | Todas las pantallas la heredan |
| UI-02 | Navegación según mapa del sitio | C10 p.16 | Must | Cada enlace lleva a su pantalla |
| UI-03 | Adaptable a celular | C10 p.16; C11 p.10 | Must | Filtros apilados; tabla con desplazamiento |
| UI-04 | Accesible: etiquetas y contraste | C10 p.16; C12 p.18 | Must | Cada campo con etiqueta; texto legible |
| AUT-01 | Login con la autenticación del framework (Django Auth) | C10 p.17; EQ | Must | Inicio y cierre de sesión |
| AUT-02 | Contraseñas con hash | C10 p.17 | Must | Sin texto plano |
| AUT-03 | Roles Administrador y Corredor | C10 p.3, p.17, p.20; EQ | Must | Usuarios de prueba de cada rol |
| AUT-04 | Rutas internas exigen sesión | C10 p.17 | Must | Anónimo es enviado al login |
| AUT-05 | Menú según rol y mensaje al denegar acceso | C10 p.16, p.18 | Must | Corredor no ve acciones de escritura |
| AUT-06 | Cada usuario asociado a su corredora | C10 p.18 | Must | Corredor sin corredora no accede a datos |
| AUT-07 | Aislamiento en servidor, también al cambiar ID o filtros en la URL | C10 p.7, p.17; C11 p.11, p.17; C12 p.6, p.15 | Must | Corredora B no ve datos de A |
| AUT-08 | Corredora tomada de la sesión, nunca del formulario o archivo | C11 p.16; C12 p.13, p.14 | Must | Un valor manipulado se ignora o rechaza |
| AUT-09 | Corredor solo consulta; no crea, modifica, elimina ni carga | EQ (**contradice C11/C12**) | Must | Petición directa responde 403 y no cambia nada |
| AUT-10 | Administrador: consulta, crea, modifica y elimina calificaciones autorizadas, carga CSV y consulta auditoría | EQ | Must | Cada acción verificada en backend |

## Mantenedor (búsqueda y grilla)

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| MAN-01 | Filtros mercado, origen, ejercicio; instrumento opcional | C11 p.8, p.11 | Must | Filtran correctamente |
| MAN-02 | Filtros validados en servidor, solo valores permitidos | C11 p.9, p.11 | Must | URL manipulada no rompe ni amplía acceso |
| MAN-03 | Solo calificaciones de la corredora propia y de la Bolsa | C11 p.8, p.9; EQ | Must | Consulta filtrada en servidor |
| MAN-04 | Ordenar y limitar o paginar | C11 p.9, p.11 | Must | Resultados paginados |
| MAN-05 | Grilla: datos del evento, origen y factores 8 a 37 | C11 p.2, p.8 | Must | 30 columnas de factores |
| MAN-06 | Columnas fijas (ejercicio, instrumento, secuencia) y desplazamiento solo en la tabla | C11 p.10 | Should | La página no se desplaza horizontalmente |
| MAN-07 | Factores a la derecha, 8 decimales, coma decimal | C11 p.10 | Must | `0,17400052` |
| MAN-08 | Distinción visible entre Bolsa y propias | C11 p.10 | Must | Columna, color o etiqueta |
| MAN-09 | Sin resultados: «No se encontraron registros para los filtros seleccionados» | C11 p.8 | Must | Mensaje, sin tabla vacía |
| MAN-10 | Precedencia cuando existen Bolsa y propia del mismo evento | C11 p.9; C12 p.7 | Must | Regla definida y probada |
| MAN-11 | Botones Ingresar, Modificar, Eliminar, Carga masiva | C11 p.8 | Must | Visibles según rol |

## Ingreso, cálculo y validaciones

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| ING-01 | Paso 1: mercado, instrumento, ejercicio, secuencia, fecha de pago, dividendo, valor histórico, descripción; valida obligatorios | C11 p.12, p.18 | Must | No avanza con errores |
| ING-02 | Secuencia mayor a 10.000 | C11 p.12, p.16, p.17 | Must | 9.999 rechazada y campo marcado |
| ING-03 | Paso 2: montos columnas 8 a 37; las que no aplican quedan en 0 | C11 p.12 | Must | Calcula factores |
| ING-04 | Paso 3: revisar 30 factores, ajustables, validar y grabar | C11 p.12 | Must | Graba valores revisados |
| ING-05 | Alternativa: ingresar factores directamente, con la misma validación | C11 p.12 | Must | Omite paso 2 |
| ING-06 | Volver atrás en el asistente | C11 p.18 | Should | No se pierden datos |
| CAL-01 | factor(n) = monto(n) ÷ suma de montos 8 a 19, n de 8 a 37 | C11 p.13 | Must | Ejemplo del HDU correcto |
| CAL-02 | 8 decimales exactos con `Decimal` creado desde texto | C11 p.13, p.14 | Must | Sin float |
| CAL-03 | Suma de montos 8 a 19 igual a 0: avisar y no calcular | C11 p.13 | Must | Sin error interno |
| CAL-04 | Suma de factores 8 a 19 ≤ 1, sin tolerancia que permita superarlo | C11 p.7, p.13, p.16 | Must | 1,00000001 no se graba |
| CAL-05 | Una sola función para ingreso, edición y carga, separada de la vista | C11 p.13, p.18; C12 p.6, p.12 | Must | Sin lógica duplicada |
| CAL-06 | Prueba automática del ejemplo del HDU | C11 p.15 | Must | La prueba pasa |
| VAL-01 | Validaciones siempre en servidor | C11 p.16 | Must | Formulario manipulado no graba |
| VAL-02 | Ayudas en formulario: obligatorios, formato, aviso de suma > 1 | C11 p.16 | Should | Aviso antes de grabar |
| VAL-03 | Duplicado rechazado con aviso | C11 p.17 | Must | Segundo ingreso no graba |

## Modificar y eliminar

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| MOD-01 | Modificar con el ingreso de 3 pasos precargado | C12 p.6, p.9 | Must | Muestra datos actuales |
| MOD-02 | Mismo cálculo y validaciones | C12 p.6 | Must | Reutiliza CAL-05 |
| MOD-03 | Registrar hora de modificación | C12 p.6, p.15 | Must | Fecha actualizada |
| MOD-04 | Las de la Bolsa no se modifican; se trabaja sobre una propia | C12 p.6 | Must | Regla aplicada según rol |
| MOD-05 | Servidor verifica dueño y permiso aunque cambie el ID | C12 p.6, p.15 | Must | Acceso denegado, sin cambios |
| MOD-06 | Campos no modificables del paso 1 | C12 p.6 | Should | Definidos |
| ELI-01 | Confirmación que indica qué se elimina | C12 p.7 | Must | Cancelar no cambia nada |
| ELI-02 | Eliminación unitaria | C12 p.7 | Must | Una por operación |
| ELI-03 | Eliminación lógica (recomendada) y consultas solo de activas | C12 p.7 | Should | Registro conservado e invisible |
| ELI-04 | Eliminar solo por POST | C12 p.7, p.9 | Must | GET no elimina |
| ELI-05 | Tras eliminar la propia, vuelve a verse la de la Bolsa | C12 p.7 | Must | Grilla la muestra |

## Auditoría

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| AUD-01 | Registrar crear, modificar, eliminar y cargar | C11 p.16; C12 p.2, p.8; EQ | Must | Un registro por operación |
| AUD-02 | Usuario, corredora, fecha y hora, acción, calificación, valores anteriores y nuevos, origen manual/archivo | C12 p.8; EQ | Must | Todos los campos presentes |
| AUD-03 | Referencia al archivo cuando corresponda | EQ | Must | Enlace a la carga |
| AUD-04 | Función `registrar()` única | C12 p.9 | Must | Todas las operaciones la usan |
| AUD-05 | Cambio y log en la misma transacción | C12 p.8; EQ | Must | Si falla el log, no hay cambio |
| AUD-06 | Solo inserción: nadie modifica ni borra, ni el administrador | C12 p.8; EQ | Must | UPDATE/DELETE bloqueados en app y base |
| AUD-07 | Sin contraseñas ni tokens | C12 p.8 | Must | Revisión de contenido |
| AUD-08 | Administrador consulta la auditoría | EQ | Must | Vista de solo lectura |

## Carga masiva CSV

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| CSV-01 | Subir CSV eligiendo tipo: factores o montos | C12 p.10 | Must | Ambos tipos funcionan |
| CSV-02 | Validar encabezados (obligatorios y en orden), separador y UTF-8 | C12 p.10, p.11 | Must | Estructura incorrecta rechaza el archivo |
| CSV-03 | Decimales con coma o punto convertidos a decimal antes de validar | C12 p.11 | Must | Regla documentada |
| CSV-04 | Validar filas con las mismas reglas del ingreso | C12 p.10, p.12 | Must | Una sola función |
| CSV-05 | Vista previa: válidas y errores con número de fila y motivo | C12 p.2, p.10, p.12 | Must | Fila 1 es encabezado |
| CSV-06 | Política ante filas con error, visible en la vista previa y explicada en la propuesta | C12 p.10 | Must | Política única aplicada |
| CSV-07 | Crear o actualizar por llave única, sin duplicar | C12 p.10, p.13 | Must | Recargar no duplica |
| CSV-08 | Grabación transaccional | C12 p.13 (ejemplo); EQ | Must | Sin cargas a medias |
| CSV-09 | Fuente «archivo» visible en la grilla | C12 p.13, p.15 | Must | Se distingue de manual |
| CSV-10 | Guardar CSV original con fecha, usuario y huella; registrar la carga | C12 p.10, p.13 | Must | Archivo recuperable, SHA-256 |
| CSV-11 | Archivo de ejemplo descargable en la ventana de carga | C12 p.11, p.16 | Should | Descarga y carga sin errores |
| CSV-12 | CSV de prueba guardado en el repositorio | C12 p.15 | Must | Con filas válidas y erróneas |

## Seguridad

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| SEG-01 | Validar contenido real del CSV, no solo la extensión | C12 p.14 | Must | Excel renombrado se rechaza |
| SEG-02 | Límite de tamaño y de filas | C12 p.14 | Must | Exceso rechazado |
| SEG-03 | Neutralizar textos que empiezan con `=`, `+`, `-`, `@` | C12 p.14 | Must | No quedan como fórmula |
| SEG-04 | Errores sin detalles técnicos | C12 p.14 | Must | Sin trazas al usuario |
| SEG-05 | Código seguro (OWASP Top 10:2025: A01, A05, A10) | C10 p.2; C12 p.14 | Must | Casos de seguridad aprobados |

## Evaluación y entregables (EVA 3, 30%)

| ID | Requisito | Fuente | Prio. | Criterio de aceptación |
|---|---|---|---|---|
| EVA-01 | CE 3.1.1 Programar las pantallas diseñadas en U2 | C10 p.2 | Must | Coinciden con el prototipo |
| EVA-02 | CE 3.1.2 Base de datos en la nube | C10 p.2; C11 p.6 | Must | BD-01 a BD-08 |
| EVA-03 | CE 3.1.3 Estándares de código seguro | C10 p.2 | Must | SEG-01 a SEG-05 |
| EVA-04 | CE 3.1.4 Aplicación instalada y funcionando | C10 p.2; C12 p.17 | Must | ENT-09, ENT-10 |
| EVA-05 | CE 3.1.5 Ejecutar los casos del plan de pruebas | C10 p.2; C11 p.17 | Must | Casos ejecutados |
| EVA-06 | CE 3.1.6 Comparar resultado esperado y obtenido | C10 p.2; C11 p.17 | Must | Matriz completa |
| EVA-07 | Solo casos de uso críticos del HDU; sin funciones extra | C10 p.7 | Must | Alcance controlado |
| EVA-08 | Demostración en vivo y código en GitHub | C10 p.6 | Must | 2/12 (A) o 3/12 (B) |
| EVA-09 | `Grupo XX_Sección XX.rar` en el AAI antes de las 23:00, con propuesta y enlace | C10 p.6 | Must | Entregado |
| PRO-01 | Portada, equipo líder, objetivos y beneficios | C10 p.8, p.19 | Must | Redactado |
| PRO-02 | Enunciado del desafío y justificación | C11 p.19 | Must | Redactado |
| PRO-03 | Enfoque técnico: requerimientos, interfaces (incluye pruebas con usuarios), base de datos, desarrollo, instalación, pruebas | C12 p.18 | Must | Redactado |
| PRO-04 | Gestión del proyecto, resultados, anexos e índice | C10 p.8 | Must | Redactado |
| GES-01 | Plan de sprints, tablero, responsables y daily; revisar retroalimentación EVA 2 | C10 p.9; C11 p.5, p.7; C12 p.5 | Should | Evidencia disponible |
