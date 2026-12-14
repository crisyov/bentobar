$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "1. Generating app icon..."
& "$Root\.venv\Scripts\python.exe" "$Root\scripts\generate_icon.py"

Write-Host "2. Building standalone BentoBar.exe..."
& "$Root\.venv\Scripts\pyinstaller.exe" --noconfirm --clean "$Root\bentobar.spec"

$ExePath = "$Root\dist\BentoBar.exe"
if (-not (Test-Path $ExePath)) {
    throw "Build failed: $ExePath not found."
}
$SizeMB = [math]::Round((Get-Item $ExePath).Length / 1MB, 1)
Write-Host "Built $ExePath ($SizeMB MB)"

$IsccCandidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Iscc) {
    Write-Host "3. Building Windows Installer with Inno Setup..."
    & $Iscc "$Root\installer\BentoBar.iss"
}
