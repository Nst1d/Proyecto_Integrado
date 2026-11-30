<#
Instalación inicial de NUAM en un equipo con Windows 11. Solo trabaja en local:
crea el entorno virtual, el usuario y la base «nuam_grupal» en el PostgreSQL de
este equipo, el archivo .env con claves nuevas, las migraciones y los datos
ficticios. Se puede volver a ejecutar: si ya existe .env, no lo cambia.

Uso, desde la carpeta del proyecto:
    powershell -ExecutionPolicy Bypass -File .\instalar.ps1
#>
param([int]$Puerto = 5432)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

function Test-Resultado([string]$Paso) {
    if ($LASTEXITCODE -ne 0) { throw "Falló: $Paso. Revise el mensaje anterior." }
}

function New-Secreto([int]$Bytes) {
    $datos = New-Object byte[] $Bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($datos)
    return -join ($datos | ForEach-Object { $_.ToString('x2') })
}

$python = '.\venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Write-Host '== Creando el entorno virtual'
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3.12 -m venv venv }
    else { python -m venv venv }
    Test-Resultado 'crear el entorno virtual (instale Python 3.12)'
}
$version = & $python -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ($version -ne '3.12') { throw "Se necesita Python 3.12 y el entorno usa $version. Borre la carpeta venv e instale 3.12." }

Write-Host '== Instalando dependencias'
& $python -m pip install --disable-pip-version-check -q -r requirements.txt
Test-Resultado 'instalar dependencias'

if (Test-Path .env) {
    Write-Host '== Ya existe .env: no se cambia ni se toca el usuario de la base'
} else {
    $psql = (Get-Command psql -ErrorAction SilentlyContinue).Source
    if (-not $psql) {
        $psql = Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin\psql.exe' -ErrorAction SilentlyContinue |
            Sort-Object { [int]$_.Directory.Parent.Name } -Descending |
            Select-Object -First 1 -ExpandProperty FullName
    }
    if (-not $psql) { throw 'No se encontró PostgreSQL. Instálelo (ver README) y vuelva a ejecutar.' }

    $clave = New-Secreto 24
    $sql = @"
SELECT 'CREATE ROLE nuam_grupal LOGIN' WHERE NOT EXISTS
  (SELECT 1 FROM pg_roles WHERE rolname = 'nuam_grupal') \gexec
ALTER ROLE nuam_grupal WITH LOGIN CREATEDB NOSUPERUSER NOCREATEROLE PASSWORD '$clave';
SELECT 'CREATE DATABASE nuam_grupal OWNER nuam_grupal ENCODING ''UTF8'' TEMPLATE template0'
  WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'nuam_grupal') \gexec
"@
    Write-Host '== Creando el usuario y la base local'
    $opciones = @('-h', '127.0.0.1', '-p', "$Puerto", '-U', 'postgres', '-d', 'postgres', '-q', '-v', 'ON_ERROR_STOP=1')
    # Con PGPASSWORD definida (instalación sin preguntas) no se pide por teclado.
    if (-not $env:PGPASSWORD) {
        Write-Host '   Escriba la contraseña de «postgres» que eligió al instalar PostgreSQL.'
        $opciones += '-W'
    }
    $sql | & $psql @opciones -f -
    Test-Resultado 'crear la base (contraseña, puerto o servicio de PostgreSQL)'

    $secreta = & $python -c "import secrets; print(secrets.token_urlsafe(50))"
    $contenido = @(
        "DJANGO_SECRET_KEY='$secreta'"
        'DJANGO_DEBUG=True'
        'DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1'
        'DB_HOST=127.0.0.1'
        "DB_PORT=$Puerto"
        'DB_NAME=nuam_grupal'
        'DB_USER=nuam_grupal'
        "DB_PASSWORD='$clave'"
    ) -join "`n"
    [System.IO.File]::WriteAllText((Join-Path $PSScriptRoot '.env'), "$contenido`n",
        (New-Object System.Text.UTF8Encoding $false))
    Write-Host '== .env creado con claves nuevas (no lo comparta)'
}

Write-Host '== Comprobando la conexión y aplicando migraciones'
& $python manage.py check --database default
Test-Resultado 'conectar con la base'
& $python manage.py migrate
Test-Resultado 'aplicar migraciones'

Write-Host '== Datos y usuarios ficticios (elija una contraseña para los usuarios de prueba)'
& $python manage.py cargar_demo --confirmar
Test-Resultado 'cargar los datos de demostración'

Write-Host ''
Write-Host 'Listo. Para iniciar:  .\venv\Scripts\python.exe manage.py runserver'
Write-Host 'y abra http://127.0.0.1:8000  (usuarios: demo_admin, demo_corredor_a, demo_corredor_b)'
