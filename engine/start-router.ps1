$Root = Split-Path -Parent $PSScriptRoot
$LlamaServer = Join-Path $Root "engine\llama-cpp\llama-server.exe"
$ModelsIni = Join-Path $Root "config\models.ini"

if (-not (Test-Path $LlamaServer)) {
    Write-Error "llama-server.exe not found at '$LlamaServer'. Run setup.bat first."
    exit 1
}

Set-Location $Root
& $LlamaServer `
  --host 127.0.0.1 --port 8081 `
  --models-preset $ModelsIni `
  --models-max 1