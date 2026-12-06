# Pornește ClipRo pe http://127.0.0.1:7777
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$port = if ($env:CLIPRO_PORT) { [int]$env:CLIPRO_PORT } else { 7777 }
$url = "http://127.0.0.1:$port"

if (-not (Test-Path $python)) {
    Write-Host "Nu găsesc .venv. Rulează întâi:" -ForegroundColor Yellow
    Write-Host "  py -3.11 -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}

if (-not (Test-Path (Join-Path $PSScriptRoot "frontend\dist\index.html"))) {
    Write-Host "Frontend-ul nu este construit. Rulează:" -ForegroundColor Yellow
    Write-Host "  cd frontend; npm.cmd install; npm.cmd run build"
    exit 1
}

# Dacă serverul rulează deja, doar deschide browserul.
try {
    $health = Invoke-RestMethod -Uri "$url/api/health" -TimeoutSec 1
    if ($health.ok) {
        Write-Host "ClipRo rulează deja la $url" -ForegroundColor Green
        Start-Process $url
        exit 0
    }
} catch { }

Write-Host "Pornesc ClipRo la $url …" -ForegroundColor Cyan
Start-Process $url
& $python -m uvicorn backend.main:app --host 127.0.0.1 --port $port
