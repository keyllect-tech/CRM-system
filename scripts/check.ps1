$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Push-Location (Join-Path $root "frontend")
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
    npm run lint
    if ($LASTEXITCODE -ne 0) { throw "Frontend lint failed." }
    npm run test:e2e
    if ($LASTEXITCODE -ne 0) { throw "Frontend Playwright tests failed." }
}
finally {
    Pop-Location
}

Push-Location (Join-Path $root "backend")
try {
    if (-not $env:DJANGO_DEBUG) { $env:DJANGO_DEBUG = "true" }
    $python = Join-Path $root "backend\.venv\Scripts\python.exe"
    if (-not (Test-Path $python)) { $python = (Get-Command py).Source }

    if ($python -like "*\py.exe") {
        & $python -3.12 manage.py check
        if ($LASTEXITCODE -ne 0) { throw "Django check failed." }
        & $python -3.12 -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw "Backend tests failed." }
        & $python -3.12 manage.py makemigrations --check --dry-run
    }
    else {
        & $python manage.py check
        if ($LASTEXITCODE -ne 0) { throw "Django check failed." }
        & $python -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw "Backend tests failed." }
        & $python manage.py makemigrations --check --dry-run
    }
    if ($LASTEXITCODE -ne 0) { throw "Migration check failed." }
}
finally {
    Pop-Location
}
