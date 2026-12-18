param(
    [switch]$SkipE2E
)

$ErrorActionPreference = "Stop"
$TestDbUrl = "mysql+pymysql://apiguard_test:apiguard_test@127.0.0.1:3307/apiguard_test"

Write-Host "Starting dedicated MySQL 8 test container on port 3307..." -ForegroundColor Cyan
docker compose -f docker-compose.test.yml up -d --wait

try {
    Write-Host "Running pytest suite against MySQL 8..." -ForegroundColor Cyan
    $env:TEST_DATABASE_URL = $TestDbUrl
    python -m pytest -v
    if ($LASTEXITCODE -ne 0) { throw "pytest failed against MySQL 8" }

    if (-not $SkipE2E) {
        Write-Host "Running Playwright E2E suite against MySQL 8..." -ForegroundColor Cyan
        $env:E2E_DATABASE_URL = $TestDbUrl
        Push-Location frontend
        try {
            npm run test:e2e
            if ($LASTEXITCODE -ne 0) { throw "Playwright E2E failed against MySQL 8" }
        }
        finally {
            Pop-Location
        }
    }
}
finally {
    Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:E2E_DATABASE_URL -ErrorAction SilentlyContinue
    Write-Host "Tearing down MySQL 8 test container..." -ForegroundColor Cyan
    docker compose -f docker-compose.test.yml down -v
}
