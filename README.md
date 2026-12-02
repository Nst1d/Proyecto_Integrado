# NUAM - Mantenedor Tributario

Proyecto académico de Ingeniería en Informática (INACAP). **Todo se ejecuta en su propio equipo**, con su propia base PostgreSQL. No hay despliegue ni servicios externos, y solo se usan datos ficticios.

Python 3.12 · Django 5.2 LTS · PostgreSQL 17 local · HTML, CSS y JavaScript. Versiones exactas en `requirements.txt`.

**No necesita credenciales de nadie.** La instalación genera claves nuevas y usted elige sus propias contraseñas. Nunca comparta ni suba su archivo `.env`.

Los comandos son para **PowerShell** en Windows 11, uno por vez.

| Paso | Sección |
|---|---|
| 1 a 3 | [Programas](#1-instalar-los-programas-una-sola-vez), [descarga](#2-descargar-el-proyecto) e [instalación](#3-instalación-automática-recomendada) |
| 4 a 6 | [Instalación manual](#4-instalación-manual-solo-si-no-usa-el-script), [usuarios](#5-datos-ficticios-y-usuarios-de-prueba) y [uso](#6-iniciar-el-sistema) |
| 7 a 9 | [Git](#7-trabajo-en-equipo-con-git), [pruebas](#8-pruebas-automatizadas) y [errores](#9-errores-frecuentes) |

## 1. Instalar los programas (una sola vez)

| Programa | Versión | Para qué |
|---|---|---|
| Git | Reciente | Descargar y compartir el código |
| Python | **3.12** (no 3.13 ni otra) | Ejecutar la aplicación |
| PostgreSQL | 17 | Base de datos de su equipo |

Necesita además conexión a internet y permiso de administrador para instalar.

```powershell
winget install -e --id Git.Git
```

```powershell
winget install -e --id Python.Python.3.12
```

```powershell
winget install -e --id PostgreSQL.PostgreSQL.17 --interactive
```

En el instalador de PostgreSQL:

- Elija una **contraseña para el usuario `postgres`** y guárdela: la pedirá el paso 3. Es solo suya.
- Deje el puerto `5432`.
- No necesita Stack Builder.

Al terminar, **cierre y vuelva a abrir PowerShell**. Compruebe los tres:

```powershell
git --version
```

```powershell
py -3.12 --version
```

```powershell
Get-Service postgresql*
```

El último debe mostrar `postgresql-x64-17` con estado `Running`.

## 2. Descargar el proyecto

Ubíquese en la carpeta donde quiera guardarlo (por ejemplo, Documentos) y ejecute:

```powershell
git clone https://github.com/Nst1d/Proyecto_Integrado.git
```

```powershell
cd Proyecto_Integrado
```

Todos los comandos siguientes se ejecutan dentro de esa carpeta.

Para subir cambios necesita ser colaborador del repositorio y haber aceptado la invitación (llega por correo o aparece en https://github.com/notifications). La primera vez, Git abrirá el navegador para iniciar sesión **con su propia cuenta**.

Configure su nombre y correo, que quedan visibles en sus commits. Si no quiere mostrar su correo, use la dirección `noreply` que GitHub indica en **Settings → Emails**.

```powershell
git config --global user.name "Su Nombre"
```

```powershell
git config --global user.email "su-correo@ejemplo.com"
```

## 3. Instalación automática (recomendada)

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

El script:

1. crea el entorno virtual `venv` e instala las dependencias;
2. pide la contraseña de `postgres` y crea el usuario y la base `nuam_grupal`;
3. crea `.env` con una `SECRET_KEY` y una contraseña de base **nuevas**, generadas al azar;
4. aplica las migraciones;
5. crea los datos ficticios y pide **dos veces** una contraseña para los usuarios de prueba.

Al escribir contraseñas **no se ve nada en pantalla**: es normal. La de los usuarios de prueba debe tener 8 caracteres o más, no ser común ni ser solo números.

Termina con el mensaje «Listo». Si se detiene antes, corrija lo que indique y ejecútelo de nuevo: puede repetirse, y si `.env` ya existe no lo cambia.

- `-ExecutionPolicy Bypass` vale solo para esa ejecución: no cambia la configuración de Windows.
- Si PostgreSQL usa otro puerto, agregue al final `-Puerto 5433` (con su número).
- Use **una sola copia del proyecto por equipo**: una segunda instalación cambia la contraseña del usuario `nuam_grupal` y la primera copia deja de conectarse.

## 4. Instalación manual (solo si no usa el script)

```powershell
py -3.12 -m venv venv
```

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Abra `psql` como `postgres`:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -h 127.0.0.1 -U postgres
```

Dentro de `psql` (la contraseña nueva se escribe cuando la pida `\password`):

```sql
CREATE ROLE nuam_grupal LOGIN CREATEDB;
\password nuam_grupal
CREATE DATABASE nuam_grupal OWNER nuam_grupal ENCODING 'UTF8' TEMPLATE template0;
\q
```

`CREATEDB` permite que las pruebas creen su base temporal.

### Archivo `.env`

Copie la plantilla (si ya tiene un `.env`, no la copie encima):

```powershell
Copy-Item .env.example .env
```

Genere una clave:

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

Abra `.env`:

```powershell
notepad .env
```

| Variable | Valor |
|---|---|
| `DJANGO_SECRET_KEY` | La clave generada, entre comillas simples |
| `DB_PASSWORD` | La contraseña de `nuam_grupal`, entre comillas simples |
| `DB_HOST` | `127.0.0.1` (solo se admite el equipo local) |
| `DB_PORT` | `5432`, o su puerto |
| `DB_NAME`, `DB_USER` | `nuam_grupal` |
| `DJANGO_DEBUG` | `True` |

Git ignora `.env`. Nunca lo suba ni lo envíe.

### Base y datos

```powershell
.\venv\Scripts\python.exe manage.py check --database default
```

```powershell
.\venv\Scripts\python.exe manage.py migrate
```

```powershell
.\venv\Scripts\python.exe manage.py cargar_demo --confirmar
```

## 5. Datos ficticios y usuarios de prueba

`cargar_demo --confirmar` (lo ejecuta también el script) crea dos corredoras, el instrumento `DEMO-01` (mercado ACN), cuatro calificaciones del ejercicio 2025 y estos usuarios:

| Usuario | Rol | Puede |
|---|---|---|
| `demo_admin` | Administrador | Todas las calificaciones, auditoría, usuarios y `/admin` |
| `demo_corredor_a` | Corredor | Corredora Demo A y Bolsa; escribe solo en A |
| `demo_corredor_b` | Corredor | Corredora Demo B y Bolsa; escribe solo en B |

Para crear otros usuarios, entre como `demo_admin` y use el menú **Usuarios** (rol y corredora), o `/admin`. Para revisar las cuentas existentes (solo lectura):

```powershell
.\venv\Scripts\python.exe manage.py revisar_cuentas
```

**No existe una contraseña predeterminada.** Los tres reciben la que usted escriba al instalar. Para darle una distinta a cada uno:

```powershell
.\venv\Scripts\python.exe manage.py changepassword demo_admin
```

```powershell
.\venv\Scripts\python.exe manage.py changepassword demo_corredor_a
```

```powershell
.\venv\Scripts\python.exe manage.py changepassword demo_corredor_b
```

Se puede repetir `cargar_demo`: no duplica registros ni cambia contraseñas.

## 6. Iniciar el sistema

```powershell
.\venv\Scripts\python.exe manage.py runserver
```

Abra http://127.0.0.1:8000 e ingrese con un usuario de prueba. Deje esa ventana abierta mientras usa el sistema; `Ctrl+C` detiene el servidor. No hace falta activar el entorno virtual.

- **Consultar:** elija mercado ACN, ejercicio 2025, origen consolidado o «Todos» y **Buscar**. La grilla muestra los factores 8 a 37.
- **Ingresar:** el Administrador elige la corredora; el Corredor solo usa la suya. En los montos no use separador de miles (`192770` o `192,7700`).
- **Modificar y eliminar:** el Administrador, o el Corredor sobre las de su corredora. La eliminación es lógica y deja auditoría. Las de la Bolsa están protegidas.
- **Carga masiva:** CSV en UTF-8 con `;`, máximo 2 MB y 200 filas. Ejemplos en `cargas/ejemplos/` (instrumento `DEMO-01`). No hay antivirus.
- **Auditoría:** solo Administrador, de solo lectura. Sus registros no se pueden borrar.
- **Usuarios:** solo Administrador. Las corredoras se administran en `/admin`.

### Recuperar la contraseña sin enviar correos reales

Esta versión **no envía correo a internet**: `NUAM_CORREO=consola` (valor de `.env.example`) imprime el mensaje en la ventana donde corre `runserver`. Para probarlo:

1. Entre como `demo_admin`, abra **Usuarios**, edite `demo_corredor_a` y escriba un correo cualquiera (por ejemplo `a@ejemplo.invalid`). Solo se usa para identificar la cuenta.
2. Cierre sesión y, en el ingreso, presione **¿Olvidó su contraseña?**. Escriba ese correo.
3. La pantalla siempre responde lo mismo, exista o no el correo. Mire la ventana del servidor: aparece el mensaje con un enlace `http://127.0.0.1:8000/cuentas/restablecer/...`.
4. Ábralo y escriba la contraseña nueva. El enlace sirve una sola vez y vence a los 30 minutos.

Alternativa `NUAM_CORREO=archivo`: guarda cada mensaje en la carpeta `correos/` (ignorada por Git). Reinicie `runserver` tras cambiar `.env`. Con el valor vacío, la función no aparece. Hay límites de 3 solicitudes por correo y 5 por IP cada hora. El envío se hace en segundo plano; si no ve el mensaje, espere un segundo.

## 7. Trabajo en equipo con Git

| Rama | Para qué |
|---|---|
| `main` | Versión estable. Solo cambia con un Pull Request desde `dev` |
| `dev` | Integración del trabajo del grupo |
| `feature/HU-xx-descripcion` | Su trabajo; una rama por tarea, creada desde `dev` |

No haga `push` directo a `main` ni a `dev`.

Empezar una tarea:

```powershell
git switch dev
```

```powershell
git pull
```

```powershell
git switch -c feature/HU-02-filtro-instrumento
```

Guardar y publicar cambios. Revise con `git status` antes de agregar archivos:

```powershell
git status
```

```powershell
git add calificaciones/views.py
```

```powershell
git commit -m "HU-02: ordena los instrumentos del filtro"
```

```powershell
git push -u origin feature/HU-02-filtro-instrumento
```

**Pull Request a `dev`:** en GitHub, presione **Compare & pull request**, elija **base: `dev`** (GitHub propone `main`: cámbielo), describa el cambio y las pruebas, y pida revisión a otra persona. Quien revisa aprueba y fusiona.

**De `dev` a `main`:** cuando `dev` esté probado con la suite completa, abra un Pull Request con **base: `main`** y **compare: `dev`**, también revisado.

Traer a su rama lo nuevo de `dev` (con sus cambios ya guardados en un commit):

```powershell
git pull origin dev
```

Después de que se fusione su Pull Request:

```powershell
git switch dev
```

```powershell
git pull
```

Si `requirements.txt` o las migraciones cambiaron:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
.\venv\Scripts\python.exe manage.py migrate
```

Si dos ramas crean migraciones en la misma aplicación, Django avisará; resuélvalo en su rama con `.\venv\Scripts\python.exe manage.py makemigrations --merge` y pruebe antes de pedir revisión.

## 8. Pruebas automatizadas

No usan ni modifican sus datos: crean la base temporal `test_nuam_grupal` y la borran al terminar. PostgreSQL debe estar iniciado. No ejecute dos a la vez.

Rápidas, sin base de datos:

```powershell
.\venv\Scripts\python.exe manage.py test --tag sin_bd
```

Una aplicación (`cuentas`, `calificaciones`, `cargas`, `auditoria` o `config`):

```powershell
.\venv\Scripts\python.exe manage.py test cargas
```

Todas (unas 450 pruebas, algunos minutos; deben terminar en `OK`):

```powershell
.\venv\Scripts\python.exe manage.py test
```

Si una ejecución se interrumpió y avisa que la base de pruebas ya existe, escriba `yes` para recrearla: el nombre empieza por `test_` y no contiene sus datos.

Probar a mano sin ensuciar su base (crea `test_manual`, pide una contraseña y abre el puerto 8001):

```powershell
.\venv\Scripts\python.exe manage.py entorno_manual
```

Al terminar, `Ctrl+C` y elimine la base temporal:

```powershell
.\venv\Scripts\python.exe manage.py entorno_manual --eliminar
```

## 9. Errores frecuentes

| Mensaje o síntoma | Solución |
|---|---|
| `winget` «no se reconoce» | Instale o actualice «Instalador de aplicación» desde Microsoft Store |
| `git`, `py` o `psql` «no se reconoce» | Cierre y abra PowerShell. Para `psql`, use la ruta completa de `C:\Program Files\PostgreSQL\17\bin` |
| `python` abre Microsoft Store | Instale Python 3.12 con el comando del paso 1 y reabra PowerShell |
| «No suitable Python runtime» o falla al crear el entorno | Falta Python 3.12 |
| «Se necesita Python 3.12 y el entorno usa…» | Elimine la carpeta `venv` del proyecto y ejecute el script otra vez |
| «la ejecución de scripts está deshabilitada» | Use el comando del paso 3, con `-ExecutionPolicy Bypass` |
| «No se encuentra el archivo .\instalar.ps1» | No está en la carpeta del proyecto: `cd Proyecto_Integrado` |
| Falla «instalar dependencias» | Revise la conexión a internet y vuelva a ejecutar |
| «No se encontró PostgreSQL» | Instálelo (paso 1) |
| `connection refused` o `connection timeout` | El servicio está detenido: abra «Servicios» e inicie `postgresql-x64-17`. Revise el puerto |
| `password authentication failed for user "postgres"` | La contraseña de `postgres` escrita no es la que eligió al instalar |
| `password authentication failed for user "nuam_grupal"` | `DB_PASSWORD` no coincide. Cambie el nombre de `.env` (por ejemplo, `.env.anterior`) y ejecute el script: genera otra |
| `fe_sendauth: no password supplied` | `DB_PASSWORD` está vacío en `.env` |
| `database "nuam_grupal" does not exist` | La base no se creó: cambie el nombre de `.env` y ejecute el script |
| «Las contraseñas no coinciden» o «contraseña demasiado común» | Ejecute el script otra vez y elija otra |
| `DB_HOST debe ser localhost o 127.0.0.1` | Esta versión no admite bases remotas: corrija `.env` |
| `KeyError: 'DJANGO_SECRET_KEY'` | Falta `.env` o está en otra carpeta |
| `ModuleNotFoundError: No module named 'django'` | Use `.\venv\Scripts\python.exe`, no `python` |
| `permission denied to create database` | Como `postgres`: `ALTER ROLE nuam_grupal CREATEDB;` |
| `That port is already in use` | `.\venv\Scripts\python.exe manage.py runserver 8002` y abra ese puerto |
| Aviso de migraciones sin aplicar o tabla inexistente | `.\venv\Scripts\python.exe manage.py migrate` |
| Cuenta bloqueada tras 5 fallos | Espere 15 minutos o `.\venv\Scripts\python.exe manage.py axes_reset_username demo_admin` |
| Olvidó la contraseña de un usuario de prueba | `changepassword` (paso 5) |
| `manage.py flush` falla | Es intencional: la auditoría no se borra. Para empezar de cero, elimine la base como `postgres`, cambie el nombre de `.env` y ejecute el script |
| `git push` rechazado con `403` | No es colaborador o no aceptó la invitación |
| `git push` rechazado con `non-fast-forward` | `git pull` en su rama, resuelva los conflictos y vuelva a subir |

Al pedir ayuda, copie el mensaje de error, **nunca** su `.env` ni contraseñas.

## Alcance de esta copia

Es una copia para desarrollo local y datos ficticios: no incluye despliegue, servicios externos ni credenciales de nadie. `docs/sql/nuam_app.sql` describe el rol de mínimo privilegio que comprueban las pruebas. Los documentos del curso y el informe no se publican.
