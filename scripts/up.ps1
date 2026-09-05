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
Write-Host "Waiting for core health..."
Start-Sleep -Seconds 8
docker compose ps
Write-Host @"

Nginx local:  https://localhost:8090/local/   (devops / devops1405)
Nginx net:    https://localhost:8008/net
AKHQ:         http://localhost:8080
Kibana:       http://localhost:5601           (elastic / DevOps_ES_1405)
Ops portal:   http://localhost:8888
FTP:          ftp://localhost  user=ftpuser pass=ftp1405
Grafana:      http://localhost:3000           (admin / devops1405)  [profile monitoring]

"@
