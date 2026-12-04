param(
  [ValidateSet("start", "stop")]
  [string]$Action = "start"
)

$Root = Split-Path -Parent $PSScriptRoot
$LogsDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null

function Stop-ByPort([int[]]$Ports) {
  foreach ($p in $Ports) {
    $conns = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
      if ($c.OwningProcess -gt 0) {
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
      }
    }
  }
}

if ($Action -eq "stop") {
  Stop-ByPort @(8081, 8000, 5173)
  exit 0
}

Stop-ByPort @(8081, 8000, 5173)
Start-Sleep -Milliseconds 500

# 1. Start llama-server router if binary + models.ini exist (supports nested zip folders)
$llamaDir = Join-Path $Root "engine\llama-cpp"
$llamaExe = $null
if (Test-Path (Join-Path $llamaDir "llama-server.exe")) {
  $llamaExe = Join-Path $llamaDir "llama-server.exe"
} elseif (Test-Path $llamaDir) {
  $found = Get-ChildItem $llamaDir -Recurse -Filter "llama-server.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($found) { $llamaExe = $found.FullName }
}
$modelsIni = Join-Path $Root "config\models.ini"
if ($llamaExe -and (Test-Path $modelsIni)) {
  $iniText = [System.IO.File]::ReadAllText($modelsIni)
  [System.IO.File]::WriteAllText($modelsIni, $iniText, (New-Object System.Text.UTF8Encoding $false))
  Start-Process -FilePath $llamaExe `
    -ArgumentList "--models-preset `"$modelsIni`" --models-max 1 --host 127.0.0.1 --port 8081" `
    -WorkingDirectory (Split-Path -Parent $llamaExe) `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $LogsDir "router.log") `
    -RedirectStandardError (Join-Path $LogsDir "router.err.log")
}

# 2. Start FastAPI backend
$pyExe = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (Test-Path $pyExe) {
  Start-Process -FilePath $pyExe `
    -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" `
    -WorkingDirectory (Join-Path $Root "backend") `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $LogsDir "backend.log") `
    -RedirectStandardError (Join-Path $LogsDir "backend.err.log")
}

# 3. Start Vite frontend directly via node.exe (avoids hidden npm.cmd wrapper failures)
$feDir = Join-Path $Root "frontend"
$nodeExe = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
$viteJs = Join-Path $feDir "node_modules\vite\bin\vite.js"
if ($nodeExe -and (Test-Path $viteJs)) {
  Start-Process -FilePath $nodeExe `
    -ArgumentList "`"$viteJs`" --host 127.0.0.1 --port 5173" `
    -WorkingDirectory $feDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $LogsDir "frontend.log") `
    -RedirectStandardError (Join-Path $LogsDir "frontend.err.log")
} else {
  Start-Process -FilePath "cmd.exe" `
    -ArgumentList "/c npm run dev -- --host 127.0.0.1 --port 5173" `
    -WorkingDirectory $feDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $LogsDir "frontend.log") `
    -RedirectStandardError (Join-Path $LogsDir "frontend.err.log")
}

Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:5173"