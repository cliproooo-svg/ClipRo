# Oprește stack-ul Postiz fără să ștergi datele.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Docker nu este instalat." -ForegroundColor Yellow
    exit 1
}

docker compose down
Write-Host "Postiz a fost oprit. Volumele cu date au rămas intacte." -ForegroundColor Green
