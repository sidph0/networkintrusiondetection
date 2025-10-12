@echo off
SETLOCAL ENABLEDELAYEDEXPANSION
set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%\.."
IF EXIST ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

python -m pip install --upgrade pip
pip -q install -r requirements.txt
python scripts\download_data.py cicids2017 --prefer hf --to data\raw\cicids2017 || (
    echo [WARN] HF Primary failed, trying UNB fallback...
    python scripts\download_data.py cicids2017 --prefer fallback --to data\raw\cicids2017
)