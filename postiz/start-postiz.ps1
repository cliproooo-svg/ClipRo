# Pornește stack-ul Postiz (Docker Desktop trebuie instalat și pornit).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host ""
    Write-Host "Docker nu este instalat." -ForegroundColor Yellow
    Write-Host "Instalează Docker Desktop: https://www.docker.com/products/docker-desktop/"
    Write-Host "Sau folosește Postiz Cloud (https://platform.postiz.com) și pune cheia API în ClipRo."
    Write-Host ""
    exit 1
}

try {
    docker info | Out-Null
} catch {
    Write-Host "Docker Desktop nu rulează. Pornește-l și încearcă din nou." -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host ""
    Write-Host "Am creat postiz/.env." -ForegroundColor Green
    Write-Host "Editează JWT_SECRET (și credențialele TikTok dacă le ai), apoi rulează din nou scriptul."
    Write-Host ""
    exit 0
}

Write-Host "Pornesc Postiz (prima rulare descarcă imaginile, poate dura câteva minute)…" -ForegroundColor Cyan
docker compose up -d

Write-Host ""
Write-Host "Postiz pornește la http://localhost:4007" -ForegroundColor Green
Write-Host "Prima vizită: creează contul de admin."
Write-Host "Apoi: Settings -> Developers -> API, copiază cheia în ClipRo."
Write-Host ""
Start-Sleep -Seconds 6
Start-Process "http://localhost:4007"
