# ClipRo setup for Windows
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "Instalează Python 3.11 și activează launcher-ul py." }
& py -3.11 --version
if ($LASTEXITCODE -ne 0) { throw "Este necesar Python 3.11." }
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "Instalează Node.js LTS și deschide un PowerShell nou." }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) { throw "Instalează FFmpeg și adaugă folderul bin în PATH." }

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { & py -3.11 -m venv (Join-Path $PSScriptRoot ".venv") }
if ($LASTEXITCODE -ne 0) { throw "Nu am putut crea mediul Python." }
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Actualizarea pip a eșuat." }
& $venvPython -m pip install -r (Join-Path $PSScriptRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Instalarea pachetelor Python a eșuat." }

Push-Location (Join-Path $PSScriptRoot "frontend")
try {
    & npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw "Instalarea dependențelor interfeței a eșuat." }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw "Construirea interfeței a eșuat." }
} finally { Pop-Location }

Write-Host "Instalarea s-a încheiat. Pornește ClipRo cu .\start-clipro.ps1" -ForegroundColor Green
