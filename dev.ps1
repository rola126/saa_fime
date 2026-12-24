<#
  Uso: .\dev.ps1 [-ActualizarPlantillas]   (la opción restaura el texto de las plantillas iniciales)

  Arranca backend (puerto 8000) y frontend (puerto 5173) en modo DESARROLLO.
  El sistema siempre pide usuario y contraseña. Si todavía no hay un administrador que pueda
  entrar, antes de arrancar te pide crear el primero (usuario y contraseña de 10+ caracteres).
  Los demás usuarios los crea ese administrador en Administración > Usuarios.
#>
param([switch]$ActualizarPlantillas)
$raiz = $PSScriptRoot
$env:DJANGO_DEBUG = "1"

$python = "$raiz\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "Falta el entorno virtual. Sigue 'Puesta en marcha' del README."
    exit 1
}
# La base es Postgres: el servicio «db» de Docker (o el de DATABASE_URL, si ya la definiste).
if (-not $env:DATABASE_URL) {
    docker compose -f "$raiz\docker-compose.local.yml" up -d --wait db
    if ($LASTEXITCODE -ne 0) { Write-Error "No arrancó Postgres. ¿Está abierto Docker Desktop?"; exit 1 }
}
& $python "$raiz\backend\manage.py" migrate -v 0
if ($ActualizarPlantillas) {
    & $python "$raiz\backend\manage.py" cargar_inicial --actualizar
} else {
    & $python "$raiz\backend\manage.py" cargar_inicial
}

# Sin un administrador con contraseña nadie puede entrar: se crea el primero.
$hayAdmin = & $python "$raiz\backend\manage.py" shell -v 0 -c "from django.contrib.auth.models import User; print(any(u.has_usable_password() for u in User.objects.filter(is_active=True, is_staff=True)))"
if ("$hayAdmin" -notmatch "True") {
    Write-Host ""
    Write-Host "Aún no hay un administrador que pueda entrar. Crea el primero:"
    Write-Host "(Si ya existía el usuario 'administrador' de las pruebas anteriores, cancela con Ctrl+C y ponle"
    Write-Host " contraseña con:  backend\.venv\Scripts\python.exe backend\manage.py changepassword administrador)"
    & $python "$raiz\backend\manage.py" createsuperuser
}

Start-Process powershell -ArgumentList "-NoExit", "-Command",
    "Set-Location '$raiz\backend'; & '$python' manage.py runserver 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command",
    "Set-Location '$raiz\frontend'; npm run dev"

Write-Host "Abre http://localhost:5173  (panel de plantillas: http://localhost:5173/admin/)"
