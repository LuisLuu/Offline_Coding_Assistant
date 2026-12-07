$FrontendDir = $PSScriptRoot
Set-Location $FrontendDir

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Error "node_modules not found in '$FrontendDir'. Run setup.bat or 'npm install' first."
    exit 1
}

npm run dev