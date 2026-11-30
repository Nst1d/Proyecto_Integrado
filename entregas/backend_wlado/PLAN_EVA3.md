# Plan de implementación — NUAM – Proyecto Integrado TIHV43

**Fecha objetivo:** 02-12-2026 (confirmar en AAI). **Punto de control final:** 01-12-2026.

| Fecha | Entregable verificable | Responsable propuesto | Dependencia | Evidencia |
|---|---|---|---|---|
| 17 nov | Carpeta, venv, GitHub, README | Wladimir | EVA2 | captura terminal y commit |
| 18 nov | PostgreSQL, settings, migraciones | Jaime | entorno | captura pgAdmin y migrate |
| 19 nov | Login/logout y rutas protegidas | Wladimir | base de datos | capturas y test acceso |
| 20-21 nov | Modelos, índices y datos ficticios | Jaime | migraciones | DER y tablas reales |
| 22-23 nov | Consulta de calificaciones y filtros | Esteban | modelos | pantalla y resultado |
| 24-25 nov | Registro, edición y auditoría | Wladimir | consulta | CRUD validado |
| 26 nov | Cálculo de factores y validaciones | Jaime | registro | casos borde |
| 27 nov | Importación CSV (si alcanza; secundaria) | Esteban | validaciones | vista previa y errores |
| 28 nov | Revisión interfaz móvil, accesibilidad y seguridad | Esteban | pantallas | comparativa y checklist |
| 29 nov | Pruebas unitarias, integración y carga mínima | Equipo | módulos | logs reales |
| 30 nov | Correcciones y comparación esperado/obtenido | Equipo | pruebas | defectos y cambios |
| 1 dic | Informe final, evidencias, ZIP y ensayo | Equipo | correcciones | documento y paquete |
| 2 dic | Entrega y defensa según AAI | Equipo | paquete | comprobante de envío |

**Estas asignaciones son una propuesta para coordinar, no una constancia de trabajos realizados.** Confirmar reparto con Esteban y Jaime.

## Prioridad P0 (mínimo demostrable)
1. Inicio de sesión del único administrador.
2. Corredoras, instrumentos, eventos y calificaciones relacionados.
3. Búsqueda por corredor/mercado/ejercicio.
4. Registro de calificación, cálculo y validación de factores.
5. Trazabilidad de modificaciones.
6. Pruebas ejecutadas, resultados y comparación.

## Prioridad P1
1. Importación CSV con vista previa y control de duplicados.
2. Optimización de consultas e índices, pruebas de rendimiento.
3. Interfaz móvil completa y revisión de usabilidad.

## Prioridad P2 si hay tiempo
1. Reportes adicionales.
2. Despliegue externo. La guía permite simulación local/de prueba sujeto al criterio del docente.

## Evidencias alineadas con rúbrica
- 3.1.1.1–2: capturas de módulos funcionales y responsive, comparación con Figma.
- 3.1.2.3–4: migraciones, relaciones, índices, explicación de normalización, consulta EXPLAIN si aplica.
- 3.1.3.5–6: autenticación, validaciones, repositorio, historial de cambios, reparto real.
- 3.1.4.7–8: README con pasos reproducibles, variables de entorno, capturas y errores resueltos.
- 3.1.5.9–11: matriz de casos, ejecución, resultados reales y mejoras.
- 3.1.6.12–13: resultados esperados vs obtenidos, fallas, causas y recomendaciones.
- 3.1.6.14: defensa individual en clase (no incluir preguntas/respuestas en informe).
- 3.1.6.15: informe final formato de guía, con índice, figuras, tablas, roles, objetivos, desafío, justificación, enfoque técnico, cronograma, resultados y anexos.
