<#
  Uso: .\dev.ps1 [-ActualizarPlantillas]   (la opción restaura el texto de las plantillas iniciales)

  Arranca backend (puerto 8000) y frontend (puerto 5173) en modo DESARROLLO SIN LOGIN:
  todas las peticiones desde esta computadora entran como "administrador".
  Es temporal; el login real se activa quitando AUTH_DISABLED. Nunca usar en producción.
#>
param([switch]$ActualizarPlantillas)
$raiz = $PSScriptRoot
$env:DJANGO_DEBUG = "1"
$env:AUTH_DISABLED = "1"

# Llaves de firma: se crean solo si no existen (ver README).
$python = "$raiz\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "Falta el entorno virtual. Sigue 'Puesta en marcha' del README."
    exit 1
}
$llaves = if ($env:KEYS_DIR) { $env:KEYS_DIR } else { "$raiz\backend\keys" }
if (-not (Test-Path "$llaves\private.pem")) {
    & $python "$raiz\backend\manage.py" generar_llaves
}
& $python "$raiz\backend\manage.py" migrate -v 0
if ($ActualizarPlantillas) {
    & $python "$raiz\backend\manage.py" cargar_inicial --actualizar
} else {
    & $python "$raiz\backend\manage.py" cargar_inicial
}

Start-Process powershell -ArgumentList "-NoExit", "-Command",
    "Set-Location '$raiz\backend'; & '$python' manage.py runserver 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command",
    "Set-Location '$raiz\frontend'; npm run dev"

Write-Host "Abre http://localhost:5173  (panel de plantillas: http://localhost:5173/admin/)"
