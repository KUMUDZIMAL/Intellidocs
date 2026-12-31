# IntelliDocs local bootstrap (Windows PowerShell)
# Creates .env from the template if missing, starts the stack, migrates, seeds.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path -LiteralPath ".env")) {
    Copy-Item -LiteralPath ".env.example" -Destination ".env"
    Write-Host "Created .env from .env.example"
}

Write-Host "Starting docker compose stack..."
docker compose up -d --build

Write-Host "Applying database migrations (owner role)..."
docker compose run --rm api alembic upgrade head

Write-Host "Seeding demo organization..."
docker compose run --rm api python -m scripts.seed

Write-Host ""
Write-Host "Web:        http://localhost"
Write-Host "Health:     http://localhost/health"
Write-Host "API docs:   http://localhost/docs"
Write-Host "MinIO:      http://localhost:9001"
Write-Host "Postgres:   localhost:55432"
