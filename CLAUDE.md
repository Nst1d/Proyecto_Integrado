# NUAM · Mantenedor de calificaciones tributarias

Proyecto académico (INACAP). Responder en español y de forma concisa. Explicar paso a paso lo que requiera intervención de la persona.

## Fuente de requisitos

- Referencia principal del trabajo grupal: el informe EVA 2 de `docs/` (análisis en `docs/07_informe_eva2.md`), complementado con los PDF de las Clases 10, 11 y 12, que siguen siendo base obligatoria. Índice en `docs/README.md`.
- Si las fuentes se contradicen, informarlo al usuario antes de decidir. Resueltas: C-01 (dos roles, no la cuenta única del informe), C-02 (eliminación lógica) y C-03 (carga CSV obligatoria); quedan otras abiertas.
- No inventar reglas tributarias ni de negocio. Si falta algo, registrarlo en `docs/02_dudas_y_decisiones.md`.
- Alcance: solo casos de uso críticos del HDU; sin pantallas ni reportes extra.
- Al implementar, actualizar el estado en `docs/01_matriz_trazabilidad.md`.

## Autorizaciones

- No programar modelos, migraciones ni funcionalidades hasta que el usuario apruebe la fase.
- Sin commit, push ni merge sin autorización expresa.
- No publicar los PDF ni el informe. No eliminar archivos sin autorización.
- No cambiar la política de ejecución de PowerShell ni actualizar herramientas que funcionan.
- La base es local y propia de cada integrante. Nunca configurar una base remota.
- Nunca mostrar `.env`, credenciales ni datos reales.

## Tecnología

Python 3.12, Django 5.2 LTS, PostgreSQL local (base `nuam_grupal`, solo 127.0.0.1), Django Auth, HTML/CSS/JavaScript, Git/GitHub. Sin MongoDB; auditoría con `JSONField`. SQLite no se usa.

Usar el entorno sin activarlo:

```powershell
.\venv\Scripts\python.exe manage.py check --database default
.\venv\Scripts\python.exe manage.py test
.\venv\Scripts\python.exe manage.py runserver
```

## Metodología de pruebas

- Probar de forma autónoma con las pruebas de Django y el navegador integrado de Claude, desde la interfaz real cuando se pueda. No pedir al usuario pruebas manuales que se puedan ejecutar así.
- Solo pedir su intervención para decisiones funcionales o académicas, autorizaciones críticas o pruebas que realmente no se puedan hacer.
- No instalar Playwright, Selenium ni otras herramientas de automatización.
- Siempre en bases temporales `test_*`, nunca en la principal. Lo exigen `config/test_runner.py` y `entorno_manual`; no debilitar esas guardias ni ningún control para que una prueba pase.
- Navegador: levantar `manage.py entorno_manual --nombre test_revision --puerto 8002` con `NUAM_DEMO_PASSWORD` generada al azar y guardada solo en el directorio temporal de la sesión (nunca en el repositorio ni en la respuesta). Al terminar, `--eliminar` la base. Comprobar el aviso «BASE DE PRUEBAS TEMPORAL».
- Pruebas enfocadas durante el desarrollo; suite completa al cerrar cada bloque funcional. Nunca dos suites a la vez (comparten `test_nuam_grupal`).
- Informar solo resultados observados, y decir qué no se probó.

## Reglas invariables

- Roles: **Administrador** (consulta, crea, modifica, elimina, carga CSV, consulta auditoría) y **Corredor** (solo sesión, búsqueda y consulta de su corredora y de la Bolsa). El corredor de solo lectura es decisión del equipo y contradice C11/C12: pendiente de validar (D-01).
- Permisos y filtros verificados en el backend, además de la interfaz.
- `factor(n) = monto(n) / suma(montos 8..19)`, n = 8..37; `Decimal` desde texto, 8 decimales; suma de factores 8..19 ≤ 1; divisor 0 no calcula.
- Una sola implementación de cálculo y validación para ingreso, edición y carga.
- Toda creación, modificación, eliminación y carga genera auditoría: usuario, corredora, fecha y hora, acción, calificación, valores anteriores y nuevos, fuente manual/archivo y referencia al archivo.
- Operación y auditoría en la misma transacción. Nadie modifica ni elimina la auditoría. Sin contraseñas ni tokens en logs.
- Eliminación unitaria, con confirmación, por POST y lógica.
- La corredora no se acepta desde datos manipulables por un usuario sin permiso.

## Git

`main` estable, `dev` integración, `feature/HU-xx` por historia, pull request revisado. Mensajes como «HU-03: valida suma de factores».

## Versión grupal

Sin despliegue ni servicios externos. No agregar bases remotas, ni debilitar la guardia de `config/settings.py`.
