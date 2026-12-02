param([ValidateSet("start","stop")] [string]$Action)

$Root   = Split-Path -Parent $PSScriptRoot
$ports  = @(8081, 8000, 5173)
$logDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$extraPaths = @("C:\Program Files\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm", "$env:USERPROFILE\.volta\bin") | Where-Object { Test-Path $_ }
if ($extraPaths) { $env:PATH = ($extraPaths -join ";") + ";" + $env:PATH }

function Stop-Office {
  foreach ($port in $ports) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
      if ($c.OwningProcess -gt 4) { & taskkill /PID $c.OwningProcess /T /F 2>$null | Out-Null }
    }
  }
  Get-Process -Name "llama-server" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

if ($Action -eq "stop") { Stop-Office; exit 0 }

Stop-Office
Start-Sleep -Milliseconds 500

$llamaExe  = Join-Path $Root "engine\llama-cpp\llama-server.exe"
$modelsIni = Join-Path $Root "config\models.ini"
if ((Test-Path $llamaExe) -and (Test-Path $modelsIni)) {
  Start-Process -FilePath $llamaExe -WindowStyle Hidden `
    -WorkingDirectory (Join-Path $Root "engine\llama-cpp") `
    -ArgumentList "--host", "127.0.0.1", "--port", "8081", "--models-preset", $modelsIni, "--models-max", "1" `
    -RedirectStandardOutput "$logDir\router.log" -RedirectStandardError "$logDir\router.err.log"
}

$pyExe = Join-Path $Root "backend\.venv\Scripts\python.exe"
Start-Process -FilePath $pyExe -WindowStyle Hidden `
  -WorkingDirectory (Join-Path $Root "backend") `
  -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
  -RedirectStandardOutput "$logDir\backend.log" -RedirectStandardError "$logDir\backend.err.log"

$npmCmd = (Get-Command npm.cmd, npm -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if ($npmCmd) {
  Start-Process -FilePath $npmCmd -WindowStyle Hidden `
    -WorkingDirectory (Join-Path $Root "frontend") `
    -ArgumentList "run", "dev" `
    -RedirectStandardOutput "$logDir\frontend.log" -RedirectStandardError "$logDir\frontend.err.log"
}

for ($i = 0; $i -lt 24; $i++) {
  if (Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue) { break }
  Start-Sleep -Milliseconds 500
}
Start-Process "http://127.0.0.1:5173/"