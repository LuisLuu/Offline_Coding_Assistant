$Root = Split-Path -Parent $PSScriptRoot
$BackendDir = $PSScriptRoot

$Python = @(
    (Join-Path $Root ".venv\Scripts\python.exe"),
    (Join-Path $BackendDir ".venv\Scripts\python.exe")
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $Python) {
    Write-Error "Virtual environment not found in '$Root\.venv' or '$BackendDir\.venv'. Run setup.bat first."
    exit 1
}

Set-Location $BackendDir
& $Python -m uvicorn app.main:app --host 127.0.0.1 --port 8000