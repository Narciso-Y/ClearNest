$ErrorActionPreference = "Stop"
$venv = Join-Path $PSScriptRoot ".venv-build"
if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) {
    python -m venv $venv
}
$python = Join-Path $venv "Scripts\python.exe"
& $python -m pip install -r requirements-build.txt
& $python -m PyInstaller --noconfirm --clean --onefile --windowed --name ClearNest run_clearnest.py
Write-Host "Build complete: dist/ClearNest.exe"
