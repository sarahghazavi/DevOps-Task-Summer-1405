param(
  [switch]$NoBuild
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not $NoBuild) {
  docker compose up -d --build --pull never
} else {
  docker compose up -d
}
if ($LASTEXITCODE -ne 0) { throw "Compose startup failed" }
Write-Host "Waiting for core health..."
Start-Sleep -Seconds 8
docker compose ps
Write-Host @"

Nginx local:  https://localhost:8090/local/   (devops / devops1405)
Nginx net:    https://localhost:8008/net
AKHQ:         http://localhost:8080
Kibana:       http://localhost:5601           (elastic / DevOps_ES_1405)
FTP:          ftp://localhost  credentials configured in .env

"@
