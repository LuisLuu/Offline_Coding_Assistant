Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "D:\ai-office\engine\start-router.ps1"
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "D:\ai-office\backend\start-api.ps1"
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "D:\ai-office\frontend\start-frontend.ps1"
Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:5173"