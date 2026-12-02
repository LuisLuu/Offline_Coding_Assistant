$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# Ensure common Node.js install locations are on PATH
$extraPaths = @(
  "C:\Program Files\nodejs",
  "$env:LOCALAPPDATA\Programs\nodejs",
  "$env:APPDATA\npm",
  "$env:USERPROFILE\.volta\bin",
  "$env:USERPROFILE\.fnm"
) | Where-Object { Test-Path $_ }
if ($extraPaths) { $env:PATH = ($extraPaths -join ";") + ";" + $env:PATH }

$npmCmd = (Get-Command npm.cmd, npm -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $npmCmd) {
  Write-Host "ERROR: npm not found on PATH. Install Node.js LTS from https://nodejs.org and reopen." -ForegroundColor Red
  exit 1
}

Write-Host "=== Local Coding Office - First-Time Setup ===" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path `
  "$Root\engine\llama-cpp", "$Root\engine\tools", "$Root\models-active",
  "$Root\config", "$Root\data", "$Root\workspaces",
  "$Root\tmp\pip-cache", "$Root\tmp\npm-cache", "$Root\tmp\trivy-cache", "$Root\logs" | Out-Null

Write-Host "[1/3] Setting up Python backend venv..." -ForegroundColor Yellow
$env:PIP_CACHE_DIR = "$Root\tmp\pip-cache"
$pyExe = "$Root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $pyExe)) { python -m venv "$Root\backend\.venv" }
& $pyExe -m pip install --upgrade pip
& $pyExe -m pip install -r "$Root\backend\requirements.txt" pypdf

Write-Host "[2/3] Installing React frontend dependencies..." -ForegroundColor Yellow
$env:npm_config_cache = "$Root\tmp\npm-cache"
Set-Location "$Root\frontend"
& $npmCmd install
Set-Location $Root

Write-Host "[3/3] Launching Local Coding Office..." -ForegroundColor Green
& "$Root\engine\launcher.ps1" -Action start