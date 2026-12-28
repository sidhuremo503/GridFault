# Starts GridFault FastAPI backend (port 8000) and Vite React dashboard (port 5173)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPy)) {
    Write-Error "Virtual environment not found at $VenvPy. Create it with Python 3.13 first."
}

Start-Process -FilePath $VenvPy -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory (Join-Path $Root "backend")
Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory (Join-Path $Root "frontend")

Write-Host "GridFault starting:" -ForegroundColor Cyan
Write-Host "  Backend API : http://127.0.0.1:8000/docs"
Write-Host "  Dashboard   : http://localhost:5173"
