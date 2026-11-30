# NUAM – Proyecto Integrado TIHV43

**EVA 3 / Unidad 3 — Implementación de la solución.**

Proyecto académico separado del otro desarrollo NUAM. Cuenta de acceso prevista: **un único administrador autorizado**. Las corredoras son registros de negocio, no usuarios con acceso.

## Alcance de esta primera entrega de código
- Estructura Django y configuración de PostgreSQL 17 mediante variables `.env`.
- Inicio de sesión seguro y panel inicial protegido.
- Modelos de diseño para corredoras, instrumentos, eventos, calificaciones, detalles y auditoría.
- Pruebas automatizadas iniciales de acceso (se deben ejecutar en el equipo).
- Interfaz responsive inicial basada en el estilo azul del prototipo Figma.

**NO está terminado:** consultas tributarias, creación/edición controlada, cálculos, importación CSV, auditoría automática, pruebas de rendimiento y despliegue. La simple presencia de modelos o pruebas no acredita su funcionamiento.

## Preparación en Windows 11 / VS Code (PowerShell)

1. Abrir carpeta `NUAM – Proyecto Integrado TIHV43` en VS Code.
2. Crear entorno y activarlo:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

3. Copiar `.env.example` como `.env` y configurar **una clave secreta aleatoria** y contraseña local de PostgreSQL. No subir `.env` a GitHub.
4. Crear en pgAdmin/PostgreSQL la base de datos `nuam_tihv43` (UTF-8) y comprobar que el usuario elegido tiene privilegios adecuados.
5. Ejecutar:

```powershell
python manage.py check
python manage.py makemigrations gestion
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

6. Abrir `http://127.0.0.1:8000/acceso/`, iniciar sesión y entrar al panel.
7. Ejecutar las pruebas y conservar captura de la salida:

```powershell
python manage.py test gestion
```

**IMPORTANTE:** `createsuperuser` es una acción de configuración. Crear una única cuenta y proteger sus credenciales. No existe función de registro público.

## Evidencias de EVA 3

E01: creación del entorno y dependencias instaladas.
E02: conexión PostgreSQL y migraciones.
E03: inicio de sesión correcto e incorrecto.
E04: acceso denegado a `/panel/` sin sesión.
E05: vista móvil y escritorio.
E06: salida real de tests.
E07: historial de commits y pull requests del grupo.

## Seguridad y límites
No usar datos tributarios reales. `DEBUG=True` solo para desarrollo local. Antes de desplegar: HTTPS, `DEBUG=False`, cabeceras, cookies seguras, bloqueo/rate limiting frente a intentos repetidos, recuperación de respaldo y revisión de permisos.

## Documentación
Consultar `PLAN_EVA3.md` y `REGISTRO_PRUEBAS.md`.
