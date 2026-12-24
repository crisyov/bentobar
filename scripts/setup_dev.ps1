param(
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"

Write-Host "=== BentoBar Sakura Edition — Setup de entorno ==="

if (-not (Test-Path $VenvPy)) {
    $SysPy = Get-Command python -ErrorAction SilentlyContinue
    if (-not $SysPy) {
        throw "Python no encontrado en PATH. Instala Python 3.13+ con: winget install Python.Python.3.13"
    }
    Write-Host "1. Creando entorno virtual .venv..."
    & $SysPy.Source -m venv (Join-Path $Root ".venv")
} else {
    Write-Host "1. Entorno virtual .venv existente detectado."
}

if (-not $SkipInstall) {
    Write-Host "2. Instalando dependencias desde requirements-dev.txt..."
    & $VenvPy -m pip install --upgrade pip
    & $VenvPy -m pip install -r (Join-Path $Root "requirements-dev.txt")
} else {
    Write-Host "2. Omitiendo instalacion de dependencias (-SkipInstall)."
}

Write-Host "3. Verificando herramientas opcionales..."

$Adb = Get-Command adb -ErrorAction SilentlyContinue
$AdbPath = if ($Adb) { $Adb.Source } else { "" }
if (-not $AdbPath -and $env:LOCALAPPDATA) {
    $WingetDir = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $WingetDir) {
        $Match = Get-ChildItem -Path $WingetDir -Filter "adb.exe" -Recurse -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -like "*Google.PlatformTools*platform-tools*" } |
            Select-Object -First 1
        if ($Match) { $AdbPath = $Match.FullName }
    }
}
if ($AdbPath) {
    Write-Host "  [OK] ADB: $AdbPath"
} else {
    Write-Host "  [FALTA] ADB (para audio/controles USB-C). Instala con: winget install Google.PlatformTools"
}

$IsccCandidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Iscc) {
    Write-Host "  [OK] Inno Setup: $Iscc"
} else {
    Write-Host "  [OPCIONAL] Inno Setup (para compilar instalador). Instala con: winget install JRSoftware.InnoSetup"
}

$Gh = Get-Command gh -ErrorAction SilentlyContinue
if ($Gh) {
    Write-Host "  [OK] GitHub CLI: $($Gh.Source)"
} else {
    Write-Host "  [OPCIONAL] GitHub CLI (para publicar releases). Instala con: winget install GitHub.cli"
}

Write-Host "4. Ejecutando self-check..."
& $VenvPy -m src.main --self-check
if ($LASTEXITCODE -ne 0) {
    Write-Host "Self-check termino con codigo $LASTEXITCODE (revisa las herramientas faltantes arriba)."
    exit $LASTEXITCODE
}
Write-Host "=== Entorno listo. Ejecuta: .\.venv\Scripts\python.exe -m src.main ==="
