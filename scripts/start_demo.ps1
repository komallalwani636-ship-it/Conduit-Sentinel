# One-command local demo launcher for Windows PowerShell (zero API keys required).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (Test-Path ".\.venv\Scripts\python.exe") {
    $Py = ".\.venv\Scripts\python.exe"
} else {
    $Py = "python"
}

Write-Host "Starting Conduit Sentinel API on http://127.0.0.1:8000 (demo/offline mode)..." -ForegroundColor Cyan
$ApiProc = Start-Process -FilePath $Py -ArgumentList "-m", "uvicorn", "src.api.main:app", "--host", "127.0.0.1", "--port", "8000" -PassThru -NoNewWindow

try {
    Set-Location (Join-Path $Root "web")
    if (-not (Test-Path "node_modules")) {
        Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
        npm install
    }
    Write-Host "Starting dashboard on http://localhost:5173/?demo=1 ..." -ForegroundColor Green
    npm run dev
} finally {
    if ($ApiProc -and -not $ApiProc.HasExited) {
        Stop-Process -Id $ApiProc.Id -Force
    }
}
