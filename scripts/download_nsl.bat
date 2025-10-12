@echo off
SETLOCAL ENABLEDELAYEDEXPANSION
set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%\.."
IF EXIST ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

python -m pip install --upgrade pip
pip -q install -r requirements.txt
python scripts\download_data.py nsl_kdd --prefer zenodo --to data\raw\nsl_kdd || (
    echo [WARN] Zenodo failed, trying Github fallback...
    python scripts\download_data.py nsl_kdd --prefer fallback --to data\raw\nsl_kdd
)